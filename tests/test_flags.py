import unittest

from flags import result_flag

CASES = [
    ("3000", "4,000-11,000 /uL", None, "LOW"),
    ("500000", "150,000-450,000 /\u00b5L", None, "HIGH"),
    ("12 g/dL", "13-17", None, "LOW"),
    ("12", "Male 13-17 Female 12-15", "Male", "LOW"),
    ("12", "M: 13-17 g/dL, F: 12-15 g/dL", "Female", ""),
    ("12", "13\u201417", None, "LOW"),
    ("250", "< 200 mg/dL", None, "HIGH"),
    ("5,5", "3.5-5.0", None, "CHECK"),
    ("12", "M: 13-17, F: 12-15", "Other", "CHECK"),
    ("Negative", "Negative", None, ""),
]


class FlagTests(unittest.TestCase):
    def test_cases(self):
        for value, reference, gender, expected in CASES:
            with self.subTest(value=value, reference=reference):
                self.assertEqual(result_flag(value, reference, gender), expected)


if __name__ == "__main__":
    unittest.main()
