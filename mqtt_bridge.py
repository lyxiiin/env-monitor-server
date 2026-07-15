"""
MQTT 桥接服务
订阅 Mosquitto 上的设备发布主题，解析 SDTP 帧并写入 SQLite
"""
import json
import logging
import threading
import time
from typing import Optional

import paho.mqtt.client as mqtt

import config
import database
import sdtp_parser

logger = logging.getLogger(__name__)

_client: Optional[mqtt.Client] = None
_connected = False
_response_cache: dict[str, dict] = {}  # request_id -> response dict


def is_connected() -> bool:
    """返回 MQTT 连接状态"""
    return _connected


def _on_connect(client, userdata, flags, rc):
    global _connected
    if rc == 0:
        logger.info("MQTT 桥接已连接到 %s:%d", config.MQTT_BROKER_HOST, config.MQTT_BROKER_PORT)
        _connected = True
        client.subscribe(config.MQTT_SUBSCRIBE_TOPIC, config.MQTT_QOS)
        logger.info("已订阅主题: %s", config.MQTT_SUBSCRIBE_TOPIC)
        client.subscribe(config.MQTT_RESPONSE_SUBSCRIBE_TOPIC, config.MQTT_QOS)
        logger.info("已订阅主题: %s", config.MQTT_RESPONSE_SUBSCRIBE_TOPIC)
    else:
        logger.error("MQTT 连接失败，返回码: %d", rc)


def _on_disconnect(client, userdata, rc):
    global _connected
    _connected = False
    if rc != 0:
        logger.warning("MQTT 意外断开 (rc=%d)，将自动重连...", rc)
    else:
        logger.info("MQTT 桥接已断开")


def _on_message(client, userdata, msg: mqtt.MQTTMessage):
    """收到 MQTT 消息：根据 topic 区分传感器数据与设备响应"""
    # 设备响应消息（JSON 格式）
    if "/response" in msg.topic:
        _handle_device_response(msg)
        return

    # 传感器数据消息（SDTP hex 格式）
    try:
        hex_str = msg.payload.decode("utf-8", errors="ignore").strip()
        logger.debug("收到 MQTT 消息 [%s]: %s", msg.topic, hex_str[:64])

        result = sdtp_parser.parse_hex(hex_str)
        if result is None:
            logger.warning("SDTP 解析失败，忽略消息 [%s]", msg.topic)
            return

        readings = result["readings"]
        device_id = _extract_device_id(msg.topic)

        row_id = database.insert_sensor_data(
            device_id=device_id,
            timestamp=result["timestamp"],
            co2=readings.get("co2"),
            temperature=readings.get("temperature"),
            humidity=readings.get("humidity"),
            flags=result["flags"],
        )
        logger.info(
            "已存储数据 [id=%d] device=%s ts=%d co2=%s temp=%s hum=%s",
            row_id, device_id, result["timestamp"],
            readings.get("co2"), readings.get("temperature"), readings.get("humidity"),
        )

    except Exception:
        logger.exception("处理 MQTT 消息时发生异常")


def _extract_device_id(topic: str) -> str:
    """从 MQTT topic 中提取 device_id，如 env/sensor/{device_id}/data"""
    parts = topic.split("/")
    # 尝试取 topic 的第三段作为 device_id
    if len(parts) >= 3:
        return parts[2]
    return config.DEFAULT_DEVICE_ID


def _handle_device_response(msg: mqtt.MQTTMessage):
    """处理设备命令响应消息，存入响应缓存"""
    try:
        data = json.loads(msg.payload.decode("utf-8"))
        req_id = data.get("id", "")
        if req_id:
            _response_cache[req_id] = data
            logger.info("收到设备响应 [%s]: status=%s", req_id, data.get("status"))
        else:
            logger.warning("设备响应缺少 id 字段: %s", msg.topic)
    except Exception:
        logger.exception("解析设备响应失败 [%s]", msg.topic)


def publish_command(device_id: str, cmd: str, request_id: str,
                    params: dict | None = None) -> bool:
    """向指定设备发布下行命令到 env_monitor/{device_id}/command"""
    if not _client or not _connected:
        return False
    topic = config.MQTT_COMMAND_TOPIC_TEMPLATE.format(device_id=device_id)
    payload: dict = {"cmd": cmd, "id": request_id}
    if params:
        payload["params"] = params
    result = _client.publish(topic, json.dumps(payload), qos=config.MQTT_QOS)
    if result.rc == mqtt.MQTT_ERR_SUCCESS:
        logger.info("命令已发布 [%s] -> %s: %s", request_id, topic, cmd)
        return True
    logger.warning("命令发布失败 [%s] rc=%d", request_id, result.rc)
    return False


def wait_for_response(request_id: str, timeout: float = 10.0) -> dict | None:
    """轮询等待指定 request_id 的设备响应，超时返回 None"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if request_id in _response_cache:
            return _response_cache.pop(request_id)
        time.sleep(0.1)
    return None


def start():
    """启动 MQTT 桥接（后台守护线程）"""
    global _client
    if _client is not None:
        logger.warning("MQTT 桥接已在运行")
        return

    _client = mqtt.Client(client_id=config.MQTT_CLIENT_ID, protocol=mqtt.MQTTv311)

    if config.MQTT_USERNAME:
        _client.username_pw_set(config.MQTT_USERNAME, config.MQTT_PASSWORD)

    _client.on_connect = _on_connect
    _client.on_disconnect = _on_disconnect
    _client.on_message = _on_message

    # 开启自动重连
    _client.reconnect_delay_set(min_delay=1, max_delay=60)

    _client.connect_async(config.MQTT_BROKER_HOST, config.MQTT_BROKER_PORT, keepalive=60)
    _client.loop_start()

    logger.info(
        "MQTT 桥接已启动，连接 %s:%d，订阅 '%s'",
        config.MQTT_BROKER_HOST, config.MQTT_BROKER_PORT, config.MQTT_SUBSCRIBE_TOPIC,
    )


def stop():
    """停止 MQTT 桥接"""
    global _client, _connected
    if _client is not None:
        _client.loop_stop()
        _client.disconnect()
        _client = None
        _connected = False
        logger.info("MQTT 桥接已停止")
