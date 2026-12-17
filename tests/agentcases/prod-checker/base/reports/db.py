# db.py
import os

from sqlalchemy import create_engine

engine = create_engine(
    os.environ["REPORTS_DATABASE_URL"],
    pool_size=5,
    max_overflow=0,
    pool_timeout=10,
)
