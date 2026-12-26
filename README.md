# SwitchBot Meter Pro CO₂ Monitor

透過電腦 / Raspberry Pi 的藍牙（BLE）被動掃描 SwitchBot Meter Pro CO₂ 廣播封包，將溫度、濕度、CO₂ 濃度（ppm）與電量存入本地 SQLite 資料庫，並提供網頁即時視覺化儀表板。

## 功能特色

- **免 Hub 本地讀取**：使用 `pyswitchbot` + `bleak` 直接解析 BLE 廣播封包，不需額外購買 SwitchBot Hub，也不影響手機 App 使用。
- **定時收集與 SQLite 儲存**：支援背景定期掃描並以 SQLite WAL 模式儲存歷史紀錄。
- **SwitchBot App 歷史 CSV 匯入**：支援匯入官方 App 匯出的 CSV 歷史資料並自動去重。
- **網頁視覺化儀表板**：FastAPI + Chart.js 響應式介面，支援多時間區間切換（1 小時／6 小時／24 小時／7 天／30 天／全部）與自動降採樣。

## 安裝與使用

使用 [uv](https://docs.astral.sh/uv/) 管理環境與依賴：

```bash
uv sync
```

### 1. 單次讀取測試

```bash
uv run python read_co2.py --once
```

### 2. 定時寫入 SQLite

```bash
uv run python collector.py --interval 60 --timeout 10
# 可加上 --mac AA:BB:CC:DD:EE:FF 指定特定裝置
```

### 3. 匯入官方 App 匯出的歷史 CSV（選用）

```bash
uv run python import_csv.py path/to/exported.csv --mac AA:BB:CC:DD:EE:FF
```

### 4. 啟動網頁儀表板

```bash
uv run uvicorn server:app --host 0.0.0.0 --port 8765
```

啟動後於瀏覽器開啟 `http://<host>:8765` 即可查看即時數據與歷史趨勢圖。
