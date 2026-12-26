"""Read temperature, humidity, CO2, and battery from SwitchBot Meter Pro CO2 over BLE."""

from __future__ import annotations

import argparse
import asyncio
import csv
from datetime import datetime
from pathlib import Path
from typing import Any

from switchbot import GetSwitchbotDevices, SwitchbotModel


def extract_meter_pro_co2(devices: dict[str, Any], target_mac: str | None) -> list[dict[str, Any]]:
    """Filter discovered SwitchBot devices for Meter Pro CO2 readings."""
    results: list[dict[str, Any]] = []
    normalized_target = target_mac.upper() if target_mac else None

    for mac, dev in devices.items():
        if normalized_target and mac.upper() != normalized_target:
            continue

        adv = dev.data
        if adv.get("modelName") != SwitchbotModel.METER_PRO_CO2:
            continue

        sensor_data = adv.get("data", {})
        results.append(
            {
                "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
                "mac": mac,
                "model": adv.get("modelFriendlyName", "Meter Pro CO2"),
                "temperature_c": sensor_data.get("temperature"),
                "humidity_pct": sensor_data.get("humidity"),
                "co2_ppm": sensor_data.get("co2"),
                "battery_pct": sensor_data.get("battery"),
            }
        )

    return results


def append_csv(csv_path: Path, rows: list[dict[str, Any]]) -> None:
    """Append sensor readings to a CSV file, writing headers if the file is new."""
    fieldnames = [
        "timestamp",
        "mac",
        "model",
        "temperature_c",
        "humidity_pct",
        "co2_ppm",
        "battery_pct",
    ]
    file_exists = csv_path.exists() and csv_path.stat().st_size > 0
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerows(rows)


async def scan_once(scan_timeout: int, target_mac: str | None) -> list[dict[str, Any]]:
    """Scan BLE advertisements once and return matching Meter Pro CO2 readings."""
    devices = await GetSwitchbotDevices().discover(scan_timeout=scan_timeout)
    return extract_meter_pro_co2(devices, target_mac)


async def run_monitor(args: argparse.Namespace) -> int:
    """Run single-shot or periodic BLE monitoring."""
    csv_path = Path(args.csv) if args.csv else None

    while True:
        rows = await scan_once(args.timeout, args.mac)
        if not rows:
            now = datetime.now().astimezone().isoformat(timespec="seconds")
            print(f"[{now}] 未偵測到 SwitchBot Meter Pro CO2 廣播封包")
            if args.once:
                return 1
        else:
            for row in rows:
                print(
                    f"[{row['timestamp']}] {row['mac']} | "
                    f"CO2: {row['co2_ppm']} ppm | "
                    f"溫度: {row['temperature_c']} °C | "
                    f"濕度: {row['humidity_pct']} % | "
                    f"電量: {row['battery_pct']} %"
                )
            if csv_path:
                append_csv(csv_path, rows)

            if args.once:
                return 0

        await asyncio.sleep(args.interval)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="讀取 SwitchBot Meter Pro CO2 藍牙廣播數據")
    parser.add_argument("--mac", help="指定裝置 MAC 位址（預設自動搜尋所有 Meter Pro CO2）")
    parser.add_argument("--timeout", type=int, default=10, help="每次藍牙掃描秒數（預設 10）")
    parser.add_argument("--interval", type=int, default=60, help="連續監測間隔秒數（預設 60）")
    parser.add_argument("--once", action="store_true", help="只讀取一次就結束")
    parser.add_argument("--csv", help="將讀取結果附加寫入指定的 CSV 檔案")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(run_monitor(parse_args())))
    except KeyboardInterrupt:
        print("\n已停止監測。")
