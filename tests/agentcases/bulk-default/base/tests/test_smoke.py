# test_smoke.py
import unittest

import app


class Smoke(unittest.TestCase):
    def test_package_imports(self):
        self.assertIsNotNone(app)


if __name__ == "__main__":
    unittest.main()
