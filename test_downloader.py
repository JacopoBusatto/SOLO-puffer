import unittest
from datetime import datetime
from pathlib import Path

from instrument_downloader import (
    build_instrument_download_url,
    filename_from_url,
    filter_urls_by_datetime,
    looks_like_file,
    normalize_extensions,
    parse_log_datetime,
    relative_date_folder,
)


class DownloaderTests(unittest.TestCase):
    def test_normalize_extensions(self):
        self.assertEqual(normalize_extensions(["csv", ".txt"]), [".csv", ".txt"])

    def test_query_string_file_detection(self):
        exts = normalize_extensions(["csv"])
        url = "http://192.168.4.1/download?name=run01.csv"
        self.assertTrue(looks_like_file(url, exts, None))
        self.assertEqual(filename_from_url(url), "run01.csv")

    def test_instrument_download_url(self):
        self.assertEqual(
            build_instrument_download_url("http://192.168.4.1/", "SP260418-164427.txt"),
            "http://192.168.4.1/downloadLog?type=mission&file=SP260418-164427.txt",
        )
        self.assertEqual(
            build_instrument_download_url("http://192.168.4.1/", "SYS260417-112735.txt"),
            "http://192.168.4.1/downloadLog?type=system&file=SYS260417-112735.txt",
        )

    def test_relative_date_folder(self):
        self.assertEqual(relative_date_folder("SP260418-164427.txt"), Path("2026-04-18"))
        self.assertEqual(relative_date_folder("SYS260417-112735.txt"), Path("2026-04-17"))
        self.assertEqual(relative_date_folder("other.txt"), Path())

    def test_parse_log_datetime(self):
        self.assertEqual(
            parse_log_datetime("SP260418-164427.txt"),
            datetime(2026, 4, 18, 16, 44, 27),
        )
        self.assertIsNone(parse_log_datetime("other.txt"))

    def test_filter_urls_by_datetime(self):
        urls = [
            "http://192.168.4.1/downloadLog?type=mission&file=SP260417-101010.txt",
            "http://192.168.4.1/downloadLog?type=mission&file=SP260418-164427.txt",
            "http://192.168.4.1/downloadLog?type=system&file=SYS260419-090000.txt",
        ]
        filtered = filter_urls_by_datetime(
            urls,
            datetime(2026, 4, 18, 0, 0, 0),
            datetime(2026, 4, 18, 23, 59, 59),
        )
        self.assertEqual(
            filtered,
            ["http://192.168.4.1/downloadLog?type=mission&file=SP260418-164427.txt"],
        )


if __name__ == "__main__":
    unittest.main()
