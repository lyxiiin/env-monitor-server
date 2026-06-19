"""
Flask HTTP API
提供传感器数据查询接口：最新数据、历史数据、服务状态
"""
from datetime import datetime, timezone

from flask import Flask, jsonify, request

import database
import mqtt_bridge


def create_app() -> Flask:
    app = Flask(__name__)

    # ---------- /api/v1/latest ----------
    @app.route("/api/v1/latest")
    def api_latest():
        """返回最新一条传感器数据"""
        device_id = request.args.get("device_id", None)
        row = database.get_latest(device_id)
        if row is None:
            return jsonify({"code": 1, "message": "暂无数据"}), 404
        return jsonify({"code": 0, "data": row})

    # ---------- /api/v1/history ----------
    @app.route("/api/v1/history")
    def api_history():
        """
        查询历史数据
        参数：
          device_id  - 设备标识（可选）
          start      - 起始时间（Unix 时间戳，可选）
          end        - 结束时间（Unix 时间戳，可选）
          limit      - 返回条数上限，默认 100，最大 1000
        """
        device_id = request.args.get("device_id", None)
        start = _parse_int(request.args.get("start"))
        end = _parse_int(request.args.get("end"))
        limit = _parse_int(request.args.get("limit", "100")) or 100

        rows = database.get_history(device_id, start, end, limit)
        return jsonify({"code": 0, "count": len(rows), "data": rows})

    # ---------- /api/v1/status ----------
    @app.route("/api/v1/status")
    def api_status():
        """服务状态：MQTT 连接、数据库记录数"""
        return jsonify({
            "code": 0,
            "data": {
                "mqtt_connected": mqtt_bridge.is_connected(),
                "db_total_records": database.get_total_count(),
                "time": datetime.now(tz=timezone.utc).isoformat(),
            },
        })

    return app


def _parse_int(value) -> int | None:
    """安全解析整数，失败返回 None"""
    if value is None:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None
