"""
SQLite 数据库操作层
"""
import os
import sqlite3
from typing import Optional
from datetime import datetime, timedelta, timezone

import config

_CST = timezone(timedelta(hours=8))  # 北京时间 UTC+8

_connection: Optional[sqlite3.Connection] = None


def _get_conn() -> sqlite3.Connection:
    """获取数据库连接（线程安全由 sqlite3 保证）"""
    global _connection
    if _connection is None:
        os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)
        _connection = sqlite3.connect(config.DB_PATH, check_same_thread=False)
        _connection.row_factory = sqlite3.Row
        _connection.execute("PRAGMA journal_mode=WAL")
        _connection.execute("PRAGMA synchronous=NORMAL")
    return _connection


def init_db():
    """初始化数据库表"""
    conn = _get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sensor_data (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id   TEXT    NOT NULL,
            timestamp   INTEGER NOT NULL,
            co2         INTEGER,
            temperature REAL,
            humidity    REAL,
            flags       INTEGER DEFAULT 0,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_device_ts
        ON sensor_data(device_id, timestamp)
    """)
    conn.commit()


def insert_sensor_data(
    device_id: str,
    timestamp: int,
    co2: Optional[int],
    temperature: Optional[float],
    humidity: Optional[float],
    flags: int = 0,
) -> int:
    """插入一条传感器数据，返回行 ID"""
    conn = _get_conn()
    cur = conn.execute(
        """
        INSERT INTO sensor_data (device_id, timestamp, co2, temperature, humidity, flags)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (device_id, timestamp, co2, temperature, humidity, flags),
    )
    conn.commit()
    return cur.lastrowid


def get_latest(device_id: Optional[str] = None) -> Optional[dict]:
    """获取最新一条传感器数据"""
    conn = _get_conn()
    if device_id:
        row = conn.execute(
            "SELECT * FROM sensor_data WHERE device_id = ? ORDER BY timestamp DESC LIMIT 1",
            (device_id,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM sensor_data ORDER BY timestamp DESC LIMIT 1"
        ).fetchone()

    return _row_to_dict(row) if row else None


def get_history(
    device_id: Optional[str] = None,
    start_ts: Optional[int] = None,
    end_ts: Optional[int] = None,
    limit: int = 100,
) -> list[dict]:
    """按时间范围查询历史数据"""
    conn = _get_conn()
    conditions = []
    params: list = []

    if device_id:
        conditions.append("device_id = ?")
        params.append(device_id)
    if start_ts is not None:
        conditions.append("timestamp >= ?")
        params.append(start_ts)
    if end_ts is not None:
        conditions.append("timestamp <= ?")
        params.append(end_ts)

    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    params.append(min(limit, 1000))

    rows = conn.execute(
        f"SELECT * FROM sensor_data {where} ORDER BY timestamp DESC LIMIT ?",
        params,
    ).fetchall()

    return [_row_to_dict(r) for r in rows]


def get_total_count() -> int:
    """获取数据库总记录数"""
    conn = _get_conn()
    row = conn.execute("SELECT COUNT(*) AS cnt FROM sensor_data").fetchone()
    return row["cnt"] if row else 0


def _row_to_dict(row: sqlite3.Row) -> dict:
    """将数据库行转为字典，附加 datetime 字段"""
    d = dict(row)
    ts = d.get("timestamp", 0)
    if ts > 0:
        dt = datetime.fromtimestamp(ts, tz=_CST)
        d["datetime"] = dt.strftime("%Y-%m-%d %H:%M:%S")
    else:
        d["datetime"] = None
    return d
