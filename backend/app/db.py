import os
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import URL, create_engine, event

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.getenv("ASF_DATA", ROOT / "data")).resolve()
DATABASE = DATA / "database" / "asf.sqlite"
DATABASE.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(URL.create("sqlite", database=str(DATABASE)))


@event.listens_for(engine, "connect")
def configure(db, _):
    db.execute("PRAGMA busy_timeout=5000")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")


@contextmanager
def transaction(write=False):
    with engine.connect() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")

        def query(sql, *params):
            return conn.exec_driver_sql(sql, params).mappings()

        yield query
        conn.commit()
