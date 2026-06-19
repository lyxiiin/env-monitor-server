"""
MQTT 桥接服务
订阅 Mosquitto 上的设备发布主题，解析 SDTP 帧并写入 SQLite
"""
import logging
import threading
from typing import Optional

import paho.mqtt.client as mqtt

import config
import database
import sdtp_parser

logger = logging.getLogger(__name__)

_client: Optional[mqtt.Client] = None
_connected = False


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
    """收到 MQTT 消息：解析 SDTP hex -> 写入数据库"""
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
