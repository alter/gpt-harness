# auth.py
import hashlib
import hmac
import os


def verify(body: bytes, signature: str) -> bool:
    expected = hmac.new(os.environ["SIGNING_SECRET"].encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
