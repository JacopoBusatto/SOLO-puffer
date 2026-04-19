# Instrument batch downloader

This script downloads many files automatically from a device or instrument web page.

## What it can do

- scan a web page and collect all file links
- detect instrument files like `SPYYMMDD-HHmmSS.txt` and `SYSYYMMDD-HHmmSS.txt`
- download files one after another
- save matching log files into date folders such as `2026-04-18/`
- skip files that are already present
- work with optional basic auth or cookies
- do a dry run before downloading

## Install

```powershell
pip install -r requirements.txt
```

## Main usage for your instrument

The script already assumes:

- instrument page: http://192.168.4.1/
- file type: TXT logs
- filename pattern: SPYYMMDD-HHmmSS.txt and SYSYYMMDD-HHmmSS.txt

### 1. First test after connecting to the instrument Wi-Fi

```powershell
python instrument_downloader.py --dry-run --render-js --wait-ms 5000
```

### 2. Download everything available up to now

```powershell
python instrument_downloader.py --render-js --wait-ms 5000
```

### 3. Download only a specific time range

```powershell
python instrument_downloader.py --from "2026-04-18 08:00" --to "2026-04-18 18:00" --render-js --wait-ms 5000
```

### 4. Save in a custom folder

```powershell
python instrument_downloader.py --from "2026-04-18 08:00" --to "2026-04-18 18:00" --download-dir my_logs --render-js --wait-ms 5000
```

Example output structure:

```text
downloads/
  2026-04-17/
    SYS260417-112735.txt
  2026-04-18/
    SP260418-164427.txt
```

If the file list is spread over linked pages:

```powershell
python instrument_downloader.py --page http://192.168.4.1/ --recursive --max-depth 3 --extensions csv txt bin dat
```

If you already know the exact file URLs, put them in a text file and run:

```powershell
python instrument_downloader.py --url-file urls.txt --download-dir downloads
```

## Examples with authentication

Basic auth:

```powershell
python instrument_downloader.py --page http://192.168.4.1/ --username admin --password secret
```

Cookie-based session:

```powershell
python instrument_downloader.py --page http://192.168.4.1/ --cookie SESSIONID=abc123
```

Self-signed HTTPS certificate:

```powershell
python instrument_downloader.py --page https://192.168.4.1/ --insecure
```

## Tips

1. First connect to the instrument Wi-Fi.
2. Open the page manually once and note the exact address showing the files.
3. Start with `--dry-run` to check what links are found.
4. If needed, narrow the files using `--extensions` or `--name-regex`.

## If the page uses JavaScript heavily

Some instruments generate the file list dynamically. If this script does not find links, save the real file URLs into a text file named `urls.txt` and use `--url-file` instead.
