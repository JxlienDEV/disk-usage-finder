import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from disk_usage import format_report, format_size, long_path, main, parse_size, scan

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "disk_usage.py")


def write_file(folder, name, size):
    """Create a file with the given size, including its parent folders."""
    path = os.path.join(folder, *name.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as file:
        file.write(b"x" * size)


class ParseSizeTest(unittest.TestCase):
    def test_units(self):
        self.assertEqual(parse_size("0"), 0)
        self.assertEqual(parse_size("512"), 512)
        self.assertEqual(parse_size("512B"), 512)
        self.assertEqual(parse_size("1KB"), 1024)
        self.assertEqual(parse_size("100MB"), 100 * 1024**2)
        self.assertEqual(parse_size("1TB"), 1024**4)

    def test_decimals_spaces_and_lower_case(self):
        self.assertEqual(parse_size(" 1.5 gb "), 1536 * 1024**2)

    def test_invalid_sizes(self):
        for text in ["", "big", "MB", "-5MB", "1.2.3MB", "10XB", "9" * 400]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_size(text)


class FormatSizeTest(unittest.TestCase):
    def test_units(self):
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(1023), "1023 B")
        self.assertEqual(format_size(1024), "1.0 KB")
        self.assertEqual(format_size(1536 * 1024), "1.5 MB")

    def test_rounds_up_to_the_next_unit(self):
        self.assertEqual(format_size(1024**2 - 1), "1.0 MB")

    def test_stops_at_terabytes(self):
        self.assertEqual(format_size(5000 * 1024**4), "5000.0 TB")


class ScanTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name

    def test_adds_up_everything_below_a_folder(self):
        write_file(self.root, "music/a.mp3", 100)
        write_file(self.root, "music/live/2020/b.mp3", 200)
        write_file(self.root, "docs/c.txt", 50)
        write_file(self.root, "top.txt", 10)
        result = scan(self.root)
        self.assertEqual(result["total_size"], 360)
        self.assertEqual(result["file_count"], 4)
        self.assertEqual(
            result["folders"],
            [{"name": "music", "size": 300}, {"name": "docs", "size": 50}],
        )
        self.assertEqual(
            result["files"][0],
            {"name": os.path.join("music", "live", "2020", "b.mp3"), "size": 200},
        )

    def test_empty_folder(self):
        result = scan(self.root)
        self.assertEqual(result["total_size"], 0)
        self.assertEqual(result["folders"], [])
        self.assertEqual(result["files"], [])

    def test_top_and_min_size(self):
        for size in range(1, 6):
            write_file(self.root, f"folder{size}/file.bin", size)
        result = scan(self.root, top=2)
        self.assertEqual([folder["size"] for folder in result["folders"]], [5, 4])
        self.assertEqual([file["size"] for file in result["files"]], [5, 4])
        result = scan(self.root, min_size=4)
        self.assertEqual([folder["size"] for folder in result["folders"]], [5, 4])
        self.assertEqual([file["size"] for file in result["files"]], [5, 4])
        self.assertEqual(result["total_size"], 15)

    def test_counts_unreadable_folders(self):
        write_file(self.root, "open/a.txt", 5)
        write_file(self.root, "locked/b.txt", 5)
        real_scandir = os.scandir

        # Real permissions work differently on each system, so the error is simulated.
        def fake_scandir(path):
            if os.path.basename(path) == "locked":
                raise PermissionError
            return real_scandir(path)

        with mock.patch("os.scandir", fake_scandir):
            result = scan(self.root)
        self.assertEqual(result["skipped_folders"], 1)
        self.assertEqual(result["total_size"], 5)

    def test_does_not_follow_symlinks(self):
        write_file(self.root, "real/a.txt", 5)
        try:
            os.symlink(
                os.path.join(self.root, "real"),
                os.path.join(self.root, "link"),
                target_is_directory=True,
            )
        except OSError:
            self.skipTest("Windows needs extra rights to create symlinks")
        result = scan(self.root)
        self.assertEqual(result["total_size"], 5)
        self.assertEqual(result["folders"], [{"name": "real", "size": 5}])

    @unittest.skipUnless(os.name == "nt", "junctions only exist on Windows")
    def test_does_not_follow_junctions(self):
        write_file(self.root, "real/a.txt", 5)
        link = os.path.join(self.root, "link")
        target = os.path.join(self.root, "real")
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", link, target], check=True, capture_output=True
        )
        result = scan(self.root)
        self.assertEqual(result["total_size"], 5)
        self.assertEqual(result["folders"], [{"name": "real", "size": 5}])

    def test_very_deep_folders(self):
        # Deeper than Python's recursion limit and longer than 260 characters.
        # Built and removed in loops, because os.makedirs and rmtree use recursion.
        folder = long_path(self.root)
        created = []
        for _ in range(sys.getrecursionlimit() + 50):
            folder = os.path.join(folder, "d")
            os.mkdir(folder)
            created.append(folder)
        file = os.path.join(folder, "deep.txt")
        with open(file, "wb") as handle:
            handle.write(b"x" * 7)
        try:
            result = scan(self.root)
        finally:
            os.remove(file)
            for folder in reversed(created):
                os.rmdir(folder)
        self.assertEqual(result["folders"], [{"name": "d", "size": 7}])
        self.assertEqual(result["skipped_folders"], 0)


class FormatReportTest(unittest.TestCase):
    def test_bars_and_skipped_folders(self):
        report = format_report(
            {
                "total_size": 3072,
                "file_count": 2,
                "skipped_folders": 1,
                "skipped_files": 0,
                "folders": [{"name": "a", "size": 2048}, {"name": "b", "size": 1024}],
                "files": [],
            }
        )
        self.assertIn("Total: 3.0 KB in 2 files", report)
        self.assertIn("2.0 KB  " + "#" * 20 + "  a", report)
        self.assertIn("1.0 KB  " + "#" * 10 + " " * 10 + "  b", report)
        self.assertIn("(none)", report)
        self.assertIn("1 folders, 0 files", report)


class CommandLineTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name

    def run_script(self, *args):
        # ASCII is the strictest console, so every special character is a test case.
        return subprocess.run(
            [sys.executable, SCRIPT, *args],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONIOENCODING": "ascii"},
        )

    def test_name_the_console_cannot_print(self):
        write_file(self.root, "\u65e5\u672c.txt", 5)
        result = self.run_script(self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("\\u65e5\\u672c.txt", result.stdout)

    @unittest.skipIf(os.name == "nt", "Windows does not allow these file names")
    def test_line_break_in_a_name(self):
        write_file(self.root, "a\nb.txt", 5)
        self.assertIn("a\\nb.txt", self.run_script(self.root).stdout)

    def test_json(self):
        write_file(self.root, "docs/a.txt", 5)
        result = json.loads(self.run_script(self.root, "--json").stdout)
        self.assertEqual(result["folders"], [{"name": "docs", "size": 5}])

    def test_wrong_input_ends_with_code_2(self):
        for args, message in [
            ([os.path.join(self.root, "missing")], "not an existing folder"),
            ([SCRIPT], "not an existing folder"),
            ([""], "not an existing folder"),
            ([self.root, "--min-size", "big"], "not a valid size"),
            ([self.root, "--top", "0"], "at least 1"),
        ]:
            with self.subTest(args=args):
                result = self.run_script(*args)
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_unreadable_path_ends_with_code_2(self):
        # Simulated like in test_counts_unreadable_folders, so main runs in this process.
        errors = io.StringIO()
        with (
            mock.patch("sys.argv", ["disk_usage.py", self.root]),
            mock.patch("os.scandir", side_effect=PermissionError(13, "Access denied")),
            contextlib.redirect_stderr(errors),
            self.assertRaises(SystemExit) as caught,
        ):
            main()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("cannot read PATH: Access denied", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
