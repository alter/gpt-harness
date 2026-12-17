# db.py
import os

from sqlalchemy import create_engine

engine = create_engine(
    os.environ["DATABASE_URL"],
    pool_size=20,
    max_overflow=0,
    pool_timeout=10,
)
