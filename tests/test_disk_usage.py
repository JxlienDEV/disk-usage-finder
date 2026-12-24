import unittest

from disk_usage import format_size, parse_size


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
        for text in ["", "big", "MB", "-5MB", "1.2.3MB", "10XB"]:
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


if __name__ == "__main__":
    unittest.main()
