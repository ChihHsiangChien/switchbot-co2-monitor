"""Web dashboard API and static file server for SwitchBot Meter Pro CO2."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse

from db import get_latest_reading, init_db, query_readings, query_summary

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="SwitchBot CO2 Monitor")


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/")
def index() -> FileResponse:
    """Serve the visualization dashboard."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/latest")
def api_latest() -> dict:
    """Return the most recent reading."""
    latest = get_latest_reading()
    return {"latest": latest}


@app.get("/api/readings")
def api_readings(
    hours: float = Query(24.0, ge=0.0, le=8760.0),
    max_points: int = Query(300, ge=50, le=5000),
) -> dict:
    """Return time-series readings for the requested lookback hours (0 = all)."""
    lookback = None if hours == 0 else hours
    rows = query_readings(hours=lookback, max_points=max_points)
    return {"count": len(rows), "readings": rows}


@app.get("/api/summary")
def api_summary(hours: float = Query(24.0, ge=0.0, le=8760.0)) -> dict:
    """Return min/avg/max summary, CO2 quality breakdown, and hourly averages."""
    lookback = None if hours == 0 else hours
    return query_summary(hours=lookback)
