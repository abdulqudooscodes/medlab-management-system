import unittest

from names import clean_name, is_english_name


class NameTests(unittest.TestCase):
    def test_english_names_are_accepted(self):
        for name in ("Ali Raza", "Dr. Sana (Lab)", "M. Ali S/O Ahmed", "D\u2019Souza", "Patient 1"):
            self.assertTrue(is_english_name(clean_name(name)), name)

    def test_other_text_is_rejected(self):
        for name in ("\u0639\u0644\u06cc", "Ali \u0639", "123", "", "Ali\x00"):
            self.assertFalse(is_english_name(clean_name(name)), repr(name))


if __name__ == "__main__":
    unittest.main()
