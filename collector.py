"""Periodic BLE collector that logs SwitchBot Meter Pro CO2 data to SQLite."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any

from switchbot import GetSwitchbotDevices, SwitchbotModel

from db import DEFAULT_DB_PATH, init_db, insert_readings


def extract_meter_pro_co2(devices: dict[str, Any], target_mac: str | None) -> list[dict[str, Any]]:
    """Filter discovered SwitchBot devices for Meter Pro CO2 readings."""
    results: list[dict[str, Any]] = []
    normalized_target = target_mac.upper() if target_mac else None
    now = datetime.now().astimezone()
    ts_iso = now.isoformat(timespec="seconds")
    ts_epoch = int(now.timestamp())

    for mac, dev in devices.items():
        if normalized_target and mac.upper() != normalized_target:
            continue

        adv = dev.data
        if adv.get("modelName") != SwitchbotModel.METER_PRO_CO2:
            continue

        sensor_data = adv.get("data", {})
        results.append(
            {
                "timestamp": ts_iso,
                "ts_epoch": ts_epoch,
                "mac": mac,
                "model": adv.get("modelFriendlyName", "Meter Pro CO2"),
                "temperature_c": sensor_data.get("temperature"),
                "humidity_pct": sensor_data.get("humidity"),
                "co2_ppm": sensor_data.get("co2"),
                "battery_pct": sensor_data.get("battery"),
            }
        )

    return results


async def collect_once(scan_timeout: int, target_mac: str | None, db_path: Path) -> list[dict[str, Any]]:
    """Scan BLE advertisements once and store matching readings in SQLite."""
    devices = await GetSwitchbotDevices().discover(scan_timeout=scan_timeout)
    rows = extract_meter_pro_co2(devices, target_mac)
    if rows:
        insert_readings(rows, db_path=db_path)
    return rows


async def run_collector(args: argparse.Namespace) -> int:
    """Run single-shot or periodic BLE collection."""
    db_path = Path(args.db)
    init_db(db_path)

    while True:
        try:
            rows = await collect_once(args.timeout, args.mac, db_path)
            if not rows:
                now = datetime.now().astimezone().isoformat(timespec="seconds")
                print(f"[{now}] 未偵測到 SwitchBot Meter Pro CO2 廣播封包", flush=True)
                if args.once:
                    return 1
            else:
                for row in rows:
                    print(
                        f"[{row['timestamp']}] {row['mac']} | "
                        f"CO2: {row['co2_ppm']} ppm | "
                        f"溫度: {row['temperature_c']} °C | "
                        f"濕度: {row['humidity_pct']} % | "
                        f"電量: {row['battery_pct']} %",
                        flush=True,
                    )
                if args.once:
                    return 0
        except Exception as exc:
            now = datetime.now().astimezone().isoformat(timespec="seconds")
            print(f"[{now}] 掃描發生錯誤: {exc}", flush=True)
            if args.once:
                return 1

        await asyncio.sleep(args.interval)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="定時收集 SwitchBot Meter Pro CO2 藍牙數據並寫入 SQLite")
    parser.add_argument("--mac", help="指定裝置 MAC 位址（預設自動搜尋所有 Meter Pro CO2）")
    parser.add_argument("--timeout", type=int, default=10, help="每次藍牙掃描秒數（預設 10）")
    parser.add_argument("--interval", type=int, default=60, help="收集間隔秒數（預設 60）")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite 資料庫路徑")
    parser.add_argument("--once", action="store_true", help="只收集一次就結束")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(run_collector(parse_args())))
    except KeyboardInterrupt:
        print("\n已停止收集。")
