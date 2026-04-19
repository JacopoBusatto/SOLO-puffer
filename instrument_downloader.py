from __future__ import annotations

import argparse
import re
import sys
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Iterable
from urllib.parse import quote, unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup


DEFAULT_BASE_PAGE = "http://192.168.4.1/"
DEFAULT_EXTENSIONS = ["txt"]
LOG_FILE_PATTERN = re.compile(r"\b((?:SP|SYS)\d{6}-\d{6}\.txt)\b", re.IGNORECASE)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download instrument log files sequentially from the built-in web page."
    )
    source = parser.add_mutually_exclusive_group(required=False)
    source.add_argument(
        "--page",
        default=None,
        help="Instrument page to scan. Default: http://192.168.4.1/",
    )
    source.add_argument(
        "--url-file",
        help="Text file containing one file URL per line.",
    )

    parser.add_argument(
        "--download-dir",
        default="downloads",
        help="Folder where files will be saved. Default: downloads",
    )
    parser.add_argument(
        "--extensions",
        nargs="*",
        default=DEFAULT_EXTENSIONS,
        help="File extensions to keep. Example: --extensions csv bin txt",
    )
    parser.add_argument(
        "--from",
        dest="start_time",
        default=None,
        help="Start date/time, for example 2026-04-18 08:00 or 260418-080000",
    )
    parser.add_argument(
        "--to",
        dest="end_time",
        default=None,
        help="End date/time. Default: now",
    )
    parser.add_argument(
        "--name-regex",
        default=None,
        help="Optional regex for filtering file names.",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="Also visit linked pages on the same host to discover more files.",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=2,
        help="Maximum crawl depth when using --recursive. Default: 2",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.3,
        help="Pause in seconds between downloads. Default: 0.3",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=20,
        help="HTTP timeout in seconds. Default: 20",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing files.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only list the files that would be downloaded.",
    )
    parser.add_argument(
        "--username",
        default=None,
        help="Username for HTTP basic authentication, if needed.",
    )
    parser.add_argument(
        "--password",
        default=None,
        help="Password for HTTP basic authentication, if needed.",
    )
    parser.add_argument(
        "--cookie",
        action="append",
        default=[],
        help="Optional cookie in the form NAME=VALUE. Can be used more than once.",
    )
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Disable TLS certificate verification for self-signed instrument pages.",
    )
    parser.add_argument(
        "--render-js",
        action="store_true",
        help="Use a headless browser to render JavaScript before scanning the page.",
    )
    parser.add_argument(
        "--wait-ms",
        type=int,
        default=2500,
        help="Extra wait time in milliseconds when using --render-js. Default: 2500",
    )
    return parser.parse_args()


def normalize_extensions(extensions: Iterable[str]) -> list[str]:
    normalized = []
    for ext in extensions:
        ext = ext.strip().lower()
        if not ext:
            continue
        if not ext.startswith("."):
            ext = f".{ext}"
        normalized.append(ext)
    return normalized


def build_session(args: argparse.Namespace) -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "instrument-batch-downloader/1.0",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
    )
    if args.username:
        session.auth = (args.username, args.password or "")

    for raw_cookie in args.cookie:
        if "=" not in raw_cookie:
            raise ValueError(f"Invalid cookie format: {raw_cookie}. Use NAME=VALUE")
        name, value = raw_cookie.split("=", 1)
        session.cookies.set(name.strip(), value.strip())

    return session


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', '_', name).strip()
    return cleaned or "downloaded_file"


def filename_from_url(url: str) -> str:
    parsed = urlparse(url)
    combined = f"{unquote(parsed.path)}?{unquote(parsed.query)}"
    match = re.search(r"([^/?&=#]+\.[A-Za-z0-9]{1,10})", combined)
    if match:
        return sanitize_filename(match.group(1))

    candidate = Path(unquote(parsed.path)).name
    if not candidate:
        candidate = "downloaded_file"
    return sanitize_filename(candidate)


def instrument_log_type(file_name: str) -> str | None:
    upper_name = file_name.upper()
    if upper_name.startswith("SP"):
        return "mission"
    if upper_name.startswith("SYS"):
        return "system"
    return None


def build_instrument_download_url(base_page: str, file_name: str) -> str:
    log_type = instrument_log_type(file_name)
    if not log_type:
        return urljoin(base_page, file_name)
    return urljoin(base_page, f"downloadLog?type={log_type}&file={quote(file_name)}")


def parse_log_datetime(file_name: str) -> datetime | None:
    match = re.match(
        r"^(?:SP|SYS)(\d{2})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})\.txt$",
        file_name,
        flags=re.IGNORECASE,
    )
    if not match:
        return None

    year, month, day, hour, minute, second = map(int, match.groups())
    return datetime(2000 + year, month, day, hour, minute, second)


def parse_user_datetime(value: str | None) -> datetime | None:
    if value is None:
        return None

    raw = value.strip()
    if not raw:
        return None

    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%y%m%d-%H%M%S"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue

    raise ValueError(
        "Invalid date/time format. Use YYYY-MM-DD, YYYY-MM-DD HH:MM, YYYY-MM-DD HH:MM:SS, or YYMMDD-HHmmSS."
    )


def relative_date_folder(file_name: str) -> Path:
    file_dt = parse_log_datetime(file_name)
    if not file_dt:
        return Path()
    return Path(file_dt.strftime("%Y-%m-%d"))


def filter_urls_by_datetime(
    urls: list[str],
    start_time: datetime | None,
    end_time: datetime | None,
) -> list[str]:
    if start_time is None and end_time is None:
        return sorted(urls, key=lambda item: (parse_log_datetime(filename_from_url(item)) or datetime.max, item))

    filtered: list[str] = []
    for url in urls:
        file_dt = parse_log_datetime(filename_from_url(url))
        if file_dt is None:
            continue
        if start_time is not None and file_dt < start_time:
            continue
        if end_time is not None and file_dt > end_time:
            continue
        filtered.append(url)

    return sorted(filtered, key=lambda item: (parse_log_datetime(filename_from_url(item)) or datetime.max, item))


def is_same_host(url_a: str, url_b: str) -> bool:
    return urlparse(url_a).netloc == urlparse(url_b).netloc


def looks_like_file(url: str, extensions: list[str], name_regex: str | None) -> bool:
    parsed = urlparse(url)
    combined = f"{unquote(parsed.path)}?{unquote(parsed.query)}".lower()
    file_name = filename_from_url(url).lower()

    if name_regex and re.search(name_regex, file_name, flags=re.IGNORECASE):
        return True

    if LOG_FILE_PATTERN.search(combined):
        return True

    return any(file_name.endswith(ext) or ext in combined for ext in extensions)


def looks_like_page(url: str) -> bool:
    parsed = urlparse(url)
    path = parsed.path.lower()
    return path.endswith("/") or path.endswith(".html") or path.endswith(".htm") or "." not in Path(path).name


def fetch_page_html(
    session: requests.Session,
    page_url: str,
    timeout: int,
    verify: bool,
    render_js: bool,
    wait_ms: int,
) -> str:
    if not render_js:
        response = session.get(page_url, timeout=timeout, verify=verify)
        response.raise_for_status()
        return response.text

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is required for --render-js. Install it with 'pip install playwright' and then run 'python -m playwright install chromium'."
        ) from exc

    http_credentials = None
    if session.auth:
        username, password = session.auth
        http_credentials = {"username": username, "password": password}

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            ignore_https_errors=not verify,
            user_agent=session.headers.get("User-Agent"),
            http_credentials=http_credentials,
        )
        cookies = []
        for cookie in session.cookies:
            cookies.append(
                {
                    "name": cookie.name,
                    "value": cookie.value,
                    "url": page_url,
                }
            )
        if cookies:
            context.add_cookies(cookies)

        page = context.new_page()
        page.goto(page_url, wait_until="domcontentloaded", timeout=timeout * 1000)
        page.wait_for_timeout(wait_ms)
        try:
            page.wait_for_load_state("networkidle", timeout=min(timeout * 1000, 5000))
        except Exception:
            pass
        html = page.content()
        browser.close()
        return html


def collect_file_links(
    session: requests.Session,
    start_page: str,
    extensions: list[str],
    name_regex: str | None,
    recursive: bool,
    max_depth: int,
    timeout: int,
    verify: bool,
    render_js: bool = False,
    wait_ms: int = 2500,
) -> list[str]:
    found_files: dict[str, None] = {}
    visited_pages: set[str] = set()
    queue: deque[tuple[str, int]] = deque([(start_page, 0)])

    while queue:
        page_url, depth = queue.popleft()
        if page_url in visited_pages:
            continue
        visited_pages.add(page_url)

        html = fetch_page_html(
            session=session,
            page_url=page_url,
            timeout=timeout,
            verify=verify,
            render_js=render_js,
            wait_ms=wait_ms,
        )
        soup = BeautifulSoup(html, "html.parser")

        for tag in soup.find_all("a", href=True):
            href = tag.get("href", "").strip()
            if not href or href.startswith(("#", "javascript:", "mailto:")):
                continue

            full_url = urljoin(page_url, href)
            if looks_like_file(full_url, extensions, name_regex):
                found_files.setdefault(full_url, None)
            elif recursive and depth < max_depth and is_same_host(full_url, start_page) and looks_like_page(full_url):
                queue.append((full_url, depth + 1))

        discovered_names = list(dict.fromkeys(LOG_FILE_PATTERN.findall(html)))
        for option in soup.find_all("option"):
            for candidate in (option.get("value", ""), option.get_text(" ", strip=True)):
                match = LOG_FILE_PATTERN.search(candidate)
                if match:
                    discovered_names.append(match.group(1))

        for file_name in dict.fromkeys(discovered_names):
            lower_name = file_name.lower()
            if name_regex and not re.search(name_regex, file_name, flags=re.IGNORECASE):
                continue
            if any(lower_name.endswith(ext) for ext in extensions):
                found_files.setdefault(build_instrument_download_url(page_url, file_name), None)

    return sorted(found_files.keys())


def load_urls_from_file(path: str, extensions: list[str], name_regex: str | None) -> list[str]:
    urls: list[str] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if looks_like_file(line, extensions, name_regex):
            urls.append(line)
    return urls


def download_one(
    session: requests.Session,
    url: str,
    destination: Path,
    overwrite: bool,
    timeout: int,
    verify: bool,
) -> tuple[str, str]:
    file_name = filename_from_url(url)
    dated_destination = destination / relative_date_folder(file_name)
    dated_destination.mkdir(parents=True, exist_ok=True)
    target = dated_destination / file_name

    if target.exists() and not overwrite:
        return ("skipped", file_name)

    with session.get(url, stream=True, timeout=timeout, verify=verify) as response:
        response.raise_for_status()
        temp_target = target.with_suffix(target.suffix + ".part")
        with temp_target.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 64):
                if chunk:
                    handle.write(chunk)
        temp_target.replace(target)

    return ("downloaded", file_name)


def main() -> int:
    args = parse_args()
    args.extensions = normalize_extensions(args.extensions)
    verify = not args.insecure

    try:
        session = build_session(args)
        start_page = args.page or DEFAULT_BASE_PAGE
        start_time = parse_user_datetime(args.start_time)
        end_time = parse_user_datetime(args.end_time) or datetime.now()
        if start_time and start_time > end_time:
            raise ValueError("The start date/time must be earlier than the end date/time.")

        if args.url_file:
            urls = load_urls_from_file(args.url_file, args.extensions, args.name_regex)
        else:
            urls = collect_file_links(
                session=session,
                start_page=start_page,
                extensions=args.extensions,
                name_regex=args.name_regex,
                recursive=args.recursive,
                max_depth=args.max_depth,
                timeout=args.timeout,
                verify=verify,
                render_js=args.render_js,
                wait_ms=args.wait_ms,
            )

        urls = filter_urls_by_datetime(urls, start_time, end_time)

        if not urls:
            print("No matching files found in the selected time range.")
            return 1

        print(f"Found {len(urls)} file(s).")
        for item in urls:
            print(f" - {item}")

        if args.dry_run:
            return 0

        destination = Path(args.download_dir)
        destination.mkdir(parents=True, exist_ok=True)

        downloaded = 0
        skipped = 0

        for url in urls:
            status, file_name = download_one(
                session=session,
                url=url,
                destination=destination,
                overwrite=args.overwrite,
                timeout=args.timeout,
                verify=verify,
            )
            if status == "downloaded":
                downloaded += 1
                print(f"Downloaded: {file_name}")
            else:
                skipped += 1
                print(f"Skipped: {file_name}")
            time.sleep(args.delay)

        print(f"Done. Downloaded: {downloaded}, skipped: {skipped}")
        return 0
    except requests.HTTPError as exc:
        print(f"HTTP error: {exc}", file=sys.stderr)
        return 2
    except requests.RequestException as exc:
        print(f"Connection error: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
