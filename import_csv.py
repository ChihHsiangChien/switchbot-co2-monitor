"""Import historical data exported from the SwitchBot mobile app CSV into SQLite."""

from __future__ import annotations

import argparse
import csv
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from db import DEFAULT_DB_PATH, get_connection, init_db, insert_readings

CHINESE_DT_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})\s+(上午|下午)\s+(\d{1,2}):(\d{2})(?::(\d{2}))?$"
)


def parse_switchbot_date(raw: str) -> datetime:
    """Parse SwitchBot App CSV timestamp (e.g. '2026-10-18 上午 10:28') into local datetime."""
    text = raw.strip()
    match = CHINESE_DT_RE.match(text)
    if match:
        date_part, period, hour_str, minute_str, sec_str = match.groups()
        hour = int(hour_str)
        minute = int(minute_str)
        second = int(sec_str) if sec_str else 0
        if period == "上午":
            if hour == 12:
                hour = 0
        else:
            if hour != 12:
                hour += 12
        dt = datetime.strptime(date_part, "%Y-%m-%d").replace(
            hour=hour, minute=minute, second=second
        )
        return dt.astimezone()

    return datetime.fromisoformat(text).astimezone()


def import_csv_file(
    csv_path: Path,
    mac: str = "SWITCHBOT_IMPORT",
    model: str = "Meter Pro CO2",
    db_path: Path = DEFAULT_DB_PATH,
) -> tuple[int, int]:
    """Import rows from SwitchBot CSV, skipping minutes already present in SQLite."""
    init_db(db_path)

    with get_connection(db_path) as conn:
        existing_minutes = {
            row[0] // 60
            for row in conn.execute("SELECT ts_epoch FROM readings WHERE mac = ?", (mac,))
        }

    to_insert: list[dict[str, Any]] = []
    skipped = 0

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_date = row.get("Date", "").strip()
            if not raw_date:
                continue

            dt = parse_switchbot_date(raw_date)
            ts_epoch = int(dt.timestamp())
            minute_key = ts_epoch // 60
            if minute_key in existing_minutes:
                skipped += 1
                continue
            existing_minutes.add(minute_key)

            temp_str = (row.get("Temperature_Celsius(℃)") or "").strip()
            hum_str = (row.get("Relative_Humidity(%)") or "").strip()
            co2_str = (row.get("Co2") or "").strip()

            to_insert.append(
                {
                    "timestamp": dt.isoformat(timespec="seconds"),
                    "ts_epoch": ts_epoch,
                    "mac": mac,
                    "model": model,
                    "temperature_c": float(temp_str) if temp_str else None,
                    "humidity_pct": int(round(float(hum_str))) if hum_str else None,
                    "co2_ppm": int(round(float(co2_str))) if co2_str else None,
                    "battery_pct": None,
                }
            )

    inserted = insert_readings(to_insert, db_path=db_path)
    return inserted, skipped


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="匯入 SwitchBot App 匯出的歷史 CSV 到 SQLite")
    parser.add_argument("csv_path", help="CSV 檔案路徑")
    parser.add_argument("--mac", default="SWITCHBOT_IMPORT", help="裝置 MAC 位址（選填）")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite 資料庫路徑")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    inserted_count, skipped_count = import_csv_file(
        Path(args.csv_path),
        mac=args.mac,
        db_path=Path(args.db),
    )
    print(f"匯入完成：新增 {inserted_count} 筆，略過重複 {skipped_count} 筆")
