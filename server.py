"""Web dashboard API and static file server for SwitchBot Meter Pro CO2."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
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


def _parse_date_bounds(start: str | None, end: str | None) -> tuple[int | None, int | None]:
    """Convert YYYY-MM-DD (or ISO) start/end strings to local epoch bounds."""
    start_epoch: int | None = None
    end_epoch: int | None = None
    try:
        if start:
            dt = datetime.fromisoformat(start)
            if len(start) == 10:
                dt = dt.replace(hour=0, minute=0, second=0)
            start_epoch = int(dt.astimezone().timestamp())
        if end:
            dt = datetime.fromisoformat(end)
            if len(end) == 10:
                dt = dt.replace(hour=23, minute=59, second=59)
            end_epoch = int(dt.astimezone().timestamp())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {exc}") from exc
    return start_epoch, end_epoch


@app.get("/api/readings")
def api_readings(
    hours: float = Query(24.0, ge=0.0, le=8760.0),
    max_points: int = Query(300, ge=50, le=5000),
    start: str | None = Query(None, description="Start date YYYY-MM-DD or ISO"),
    end: str | None = Query(None, description="End date YYYY-MM-DD or ISO"),
) -> dict:
    """Return time-series readings for the requested lookback hours or custom date range."""
    lookback = None if hours == 0 else hours
    start_epoch, end_epoch = _parse_date_bounds(start, end)
    rows = query_readings(
        hours=lookback,
        max_points=max_points,
        start_epoch=start_epoch,
        end_epoch=end_epoch,
    )
    return {"count": len(rows), "readings": rows}


@app.get("/api/summary")
def api_summary(
    hours: float = Query(24.0, ge=0.0, le=8760.0),
    start: str | None = Query(None, description="Start date YYYY-MM-DD or ISO"),
    end: str | None = Query(None, description="End date YYYY-MM-DD or ISO"),
) -> dict:
    """Return min/avg/max summary, CO2 quality breakdown, and hourly averages."""
    lookback = None if hours == 0 else hours
    start_epoch, end_epoch = _parse_date_bounds(start, end)
    return query_summary(hours=lookback, start_epoch=start_epoch, end_epoch=end_epoch)
