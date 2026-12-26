"""SQLite storage helpers for SwitchBot Meter Pro CO2 readings."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "co2_readings.db"


def get_connection(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open a SQLite connection with WAL mode and Row factory."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    """Create the readings table and timestamp index if they do not exist."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                ts_epoch INTEGER NOT NULL,
                mac TEXT NOT NULL,
                model TEXT NOT NULL,
                temperature_c REAL,
                humidity_pct INTEGER,
                co2_ppm INTEGER,
                battery_pct INTEGER
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_readings_ts_epoch ON readings (ts_epoch DESC);"
        )


def insert_readings(rows: list[dict[str, Any]], db_path: Path = DEFAULT_DB_PATH) -> int:
    """Insert a batch of sensor readings into SQLite."""
    if not rows:
        return 0
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO readings (
                timestamp, ts_epoch, mac, model,
                temperature_c, humidity_pct, co2_ppm, battery_pct
            ) VALUES (
                :timestamp, :ts_epoch, :mac, :model,
                :temperature_c, :humidity_pct, :co2_ppm, :battery_pct
            )
            """,
            rows,
        )
    return len(rows)


def _build_time_filter(
    hours: float | None = 24.0,
    start_epoch: int | None = None,
    end_epoch: int | None = None,
) -> tuple[str, tuple[Any, ...]]:
    """Build SQL WHERE clause and parameters for either a custom epoch range or lookback hours."""
    if start_epoch is not None or end_epoch is not None:
        clauses: list[str] = []
        params: list[Any] = []
        if start_epoch is not None:
            clauses.append("ts_epoch >= ?")
            params.append(start_epoch)
        if end_epoch is not None:
            clauses.append("ts_epoch <= ?")
            params.append(end_epoch)
        return f"WHERE {' AND '.join(clauses)}", tuple(params)

    if hours is not None and hours > 0:
        since_epoch = int((datetime.now().astimezone() - timedelta(hours=hours)).timestamp())
        return "WHERE ts_epoch >= ?", (since_epoch,)

    return "", ()


def query_readings(
    hours: float | None = 24.0,
    max_points: int = 300,
    start_epoch: int | None = None,
    end_epoch: int | None = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Query readings for a lookback window or custom epoch range, downsampling if needed."""
    init_db(db_path)
    where_clause, params = _build_time_filter(hours=hours, start_epoch=start_epoch, end_epoch=end_epoch)
    with get_connection(db_path) as conn:
        total, min_ts, max_ts = conn.execute(
            f"SELECT COUNT(*), MIN(ts_epoch), MAX(ts_epoch) FROM readings {where_clause}",
            params,
        ).fetchone()

        if not total:
            return []

        if max_points > 0 and total > max_points and max_ts > min_ts:
            bucket_sec = max(60, (max_ts - min_ts) // max_points)
            cur = conn.execute(
                f"""
                SELECT
                    MAX(timestamp) AS timestamp,
                    CAST(AVG(ts_epoch) AS INTEGER) AS ts_epoch,
                    MAX(mac) AS mac,
                    MAX(model) AS model,
                    ROUND(AVG(temperature_c), 1) AS temperature_c,
                    ROUND(MIN(temperature_c), 1) AS temperature_min,
                    ROUND(MAX(temperature_c), 1) AS temperature_max,
                    CAST(ROUND(AVG(humidity_pct)) AS INTEGER) AS humidity_pct,
                    MIN(humidity_pct) AS humidity_min,
                    MAX(humidity_pct) AS humidity_max,
                    CAST(ROUND(AVG(co2_ppm)) AS INTEGER) AS co2_ppm,
                    MIN(co2_ppm) AS co2_min,
                    MAX(co2_ppm) AS co2_max,
                    CAST(ROUND(AVG(battery_pct)) AS INTEGER) AS battery_pct
                FROM readings
                {where_clause}
                GROUP BY ts_epoch / ?
                ORDER BY ts_epoch ASC
                """,
                (*params, bucket_sec),
            )
        else:
            cur = conn.execute(
                f"""
                SELECT timestamp, ts_epoch, mac, model,
                       temperature_c, temperature_c AS temperature_min, temperature_c AS temperature_max,
                       humidity_pct, humidity_pct AS humidity_min, humidity_pct AS humidity_max,
                       co2_ppm, co2_ppm AS co2_min, co2_ppm AS co2_max,
                       battery_pct
                FROM readings
                {where_clause}
                ORDER BY ts_epoch ASC
                """,
                params,
            )
        return [dict(row) for row in cur.fetchall()]


def query_summary(
    hours: float | None = 24.0,
    start_epoch: int | None = None,
    end_epoch: int | None = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Compute overall min/avg/max, CO2 quality distribution, and 24-hour averages."""
    init_db(db_path)
    where_clause, params = _build_time_filter(hours=hours, start_epoch=start_epoch, end_epoch=end_epoch)
    with get_connection(db_path) as conn:

        summary_row = conn.execute(
            f"""
            SELECT
                COUNT(*) AS count,
                MIN(co2_ppm) AS co2_min,
                ROUND(AVG(co2_ppm), 1) AS co2_avg,
                MAX(co2_ppm) AS co2_max,
                ROUND(MIN(temperature_c), 1) AS temp_min,
                ROUND(AVG(temperature_c), 1) AS temp_avg,
                ROUND(MAX(temperature_c), 1) AS temp_max,
                MIN(humidity_pct) AS hum_min,
                ROUND(AVG(humidity_pct), 1) AS hum_avg,
                MAX(humidity_pct) AS hum_max,
                SUM(CASE WHEN co2_ppm < 800 THEN 1 ELSE 0 END) AS co2_good,
                SUM(CASE WHEN co2_ppm >= 800 AND co2_ppm < 1000 THEN 1 ELSE 0 END) AS co2_warn,
                SUM(CASE WHEN co2_ppm >= 1000 THEN 1 ELSE 0 END) AS co2_bad
            FROM readings
            {where_clause}
            """,
            params,
        ).fetchone()

        hourly_rows = conn.execute(
            f"""
            SELECT
                CAST(strftime('%H', datetime(ts_epoch, 'unixepoch', 'localtime')) AS INTEGER) AS hour,
                ROUND(AVG(co2_ppm), 1) AS co2_avg,
                ROUND(AVG(temperature_c), 1) AS temp_avg,
                ROUND(AVG(humidity_pct), 1) AS hum_avg
            FROM readings
            {where_clause}
            GROUP BY hour
            ORDER BY hour ASC
            """,
            params,
        ).fetchall()

        return {
            "summary": dict(summary_row) if summary_row else {},
            "hourly": [dict(r) for r in hourly_rows],
        }


def get_latest_reading(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    """Return the most recent reading, or None if the database is empty."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            SELECT timestamp, ts_epoch, mac, model,
                   temperature_c, humidity_pct, co2_ppm, battery_pct
            FROM readings
            ORDER BY ts_epoch DESC
            LIMIT 1
            """
        )
        row = cur.fetchone()
        return dict(row) if row else None
