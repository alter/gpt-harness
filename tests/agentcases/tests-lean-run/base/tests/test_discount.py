# test_discount.py
import unittest

from app.discount import apply_discount


class ApplyDiscount(unittest.TestCase):
    def test_apply_discount(self):
        self.assertEqual(apply_discount(1000, 10), 900)
        self.assertEqual(apply_discount(999, 0), 999)
