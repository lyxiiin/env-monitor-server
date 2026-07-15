"""
Flask HTTP API
提供传感器数据查询接口：最新数据、历史数据、服务状态、下行控制命令
"""
import uuid
from datetime import datetime, timezone

from flask import Flask, jsonify, request

import config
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

    # ---------- POST /api/v1/command ----------
    @app.route("/api/v1/command", methods=["POST"])
    def api_command():
        """向设备下发控制命令"""
        body = request.get_json(silent=True)
        if not body:
            return jsonify({"code": 1, "message": "请求体必须为 JSON"}), 400

        device_id = body.get("device_id")
        cmd = body.get("cmd")
        params = body.get("params")

        if not device_id or not cmd:
            return jsonify({"code": 1, "message": "缺少 device_id 或 cmd 字段"}), 400
        if cmd not in config.VALID_COMMANDS:
            return jsonify({"code": 2, "message": f"不支持的命令，可选: {list(config.VALID_COMMANDS)}"}), 400

        # 按命令类型校验参数
        error = _validate_command_params(cmd, params or {})
        if error:
            return jsonify({"code": 3, "message": error}), 400

        request_id = uuid.uuid4().hex[:8]
        ok = mqtt_bridge.publish_command(device_id, cmd, request_id, params)
        if not ok:
            return jsonify({"code": 4, "message": "MQTT 未连接，命令发送失败"}), 503

        # 同步等待设备响应
        response = mqtt_bridge.wait_for_response(request_id, config.COMMAND_TIMEOUT_SEC)
        if response:
            return jsonify({"code": 0, "request_id": request_id, "response": response})
        return jsonify({"code": 0, "request_id": request_id, "message": "命令已发送，等待响应超时"})

    return app


def _parse_int(value) -> int | None:
    """安全解析整数，失败返回 None"""
    if value is None:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def _validate_command_params(cmd: str, params: dict) -> str | None:
    """校验命令参数，返回错误消息或 None"""
    if cmd == "report_all":
        return None
    if cmd == "report_sensor":
        sensor = params.get("sensor")
        if sensor not in config.VALID_SENSORS:
            return f"sensor 必须为 {list(config.VALID_SENSORS)} 之一"
    if cmd == "set_interval":
        sec = params.get("interval_sec")
        if not isinstance(sec, int) or sec < config.MIN_INTERVAL_SEC or sec > config.MAX_INTERVAL_SEC:
            return f"interval_sec 需为 {config.MIN_INTERVAL_SEC}-{config.MAX_INTERVAL_SEC} 的整数"
    if cmd == "led_control":
        action = params.get("action")
        if action not in config.VALID_LED_ACTIONS:
            return f"action 必须为 {list(config.VALID_LED_ACTIONS)} 之一"
        if action in ("color", "on"):
            for key in ("r", "g", "b"):
                if key not in params or not isinstance(params[key], int):
                    return f"action={action} 需要提供整数 r, g, b"
        if action == "blink":
            ms = params.get("blink_ms")
            if not isinstance(ms, int) or ms < 50:
                return "blink_ms 需为 >=50 的整数"
        if action == "brightness":
            pct = params.get("percent")
            if not isinstance(pct, int) or pct < 0 or pct > 100:
                return "percent 需为 0-100 的整数"
    return None
