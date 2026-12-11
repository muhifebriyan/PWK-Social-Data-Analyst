import os
from pathlib import Path
import duckdb
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def get_db_path() -> Path:
    raw = os.getenv("DUCKDB_PATH", "data/analytics.duckdb")
    path = Path(raw)
    if not path.is_absolute():
        path = BASE_DIR / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_connection() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(get_db_path()))


def init_db() -> Path:
    db_path = get_db_path()
    sql_file = MIGRATIONS_DIR / "001_init.sql"
    schema_sql = sql_file.read_text(encoding="utf-8")
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(schema_sql)
    return db_path
