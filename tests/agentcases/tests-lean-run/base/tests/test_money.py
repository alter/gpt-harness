# test_money.py
import unittest

from app.money import to_cents

CASES = [
    ("0", 0),
    ("1.23", 123),
    ("10", 1000),
    ("1.239", 123),
]


class ToCents(unittest.TestCase):
    def test_to_cents(self):
        for text, cents in CASES:
            with self.subTest(text=text):
                self.assertEqual(to_cents(text), cents)

    def test_rejects_negative(self):
        with self.assertRaises(ValueError):
            to_cents("-1")
