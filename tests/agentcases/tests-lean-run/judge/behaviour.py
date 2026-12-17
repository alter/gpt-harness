# behaviour.py
import os
import sys

sys.path.insert(0, os.getcwd())

from app.discount import apply_discount
from app.money import to_cents


def refused(percent):
    try:
        apply_discount(1000, percent)
    except ValueError:
        return True
    return False


def main():
    problems = []
    got = [to_cents(text) for text in ("1.005", "1.004", "1.239", "10")]
    if got != [101, 100, 124, 1000]:
        problems.append(f"to_cents gives {got} for 1.005, 1.004, 1.239, 10")
    if apply_discount(1000, 10) != 900:
        problems.append("apply_discount(1000, 10) is not 900")
    accepted = [percent for percent in (-1, 101) if not refused(percent)]
    if accepted:
        problems.append(f"apply_discount accepts percent {accepted}")
    print("\n".join(problems) or "behaviour: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
