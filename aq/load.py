from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from aq.config import CSV_PATH, DB_PATH, log

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS measurements (
    city VARCHAR, country VARCHAR, location_id BIGINT, location_name VARCHAR,
    sensor_id BIGINT, latitude DOUBLE, longitude DOUBLE, parameter VARCHAR,
    units VARCHAR, value DOUBLE, ts_utc TIMESTAMP, hour_local TINYINT,
    PRIMARY KEY (sensor_id, ts_utc)
)
"""


def last_timestamps(db_path: str = DB_PATH) -> dict[int, datetime]:
    """Newest stored hour for each sensor."""
    if not Path(db_path).exists():
        return {}
    try:
        con = duckdb.connect(db_path, read_only=True)
        try:
            rows = con.execute(
                "SELECT sensor_id, max(ts_utc) FROM measurements GROUP BY sensor_id"
            ).fetchall()
        finally:
            con.close()
    except duckdb.Error:
        return {}
    return {sid: ts.replace(tzinfo=timezone.utc) for sid, ts in rows if ts is not None}


def load(df: pd.DataFrame, db_path: str = DB_PATH) -> int:
    """Insert rows (existing sensor + hour rows are replaced). Returns number of new rows."""
    if df.empty:
        log.warning("Nothing to load.")
        return 0
    con = duckdb.connect(db_path)
    try:
        con.execute(SCHEMA_SQL)
        con.register("incoming", df)
        before = con.execute("SELECT count(*) FROM measurements").fetchone()[0]
        con.execute("INSERT OR REPLACE INTO measurements BY NAME SELECT * FROM incoming")
        after = con.execute("SELECT count(*) FROM measurements").fetchone()[0]
        log.info("Loaded %d new rows (table now has %d)", after - before, after)
        return after - before
    finally:
        con.close()


def export_csv(db_path: str = DB_PATH, csv_path: Path = CSV_PATH) -> int:
    """Write the whole table to a CSV file. Returns the number of rows.

    The file is written again on every run (not appended), and the table has one row
    per sensor and hour, so running the pipeline twice adds no duplicate rows.
    """
    if not Path(db_path).exists():
        log.warning("No database yet, CSV not written.")
        return 0
    con = duckdb.connect(db_path, read_only=True)
    try:
        df = con.execute("SELECT * FROM measurements ORDER BY city, sensor_id, ts_utc").df()
    finally:
        con.close()
    Path(csv_path).parent.mkdir(exist_ok=True)
    df.to_csv(csv_path, index=False, encoding="utf-8")
    log.info("Saved %d rows to %s", len(df), Path(csv_path).name)
    return len(df)
