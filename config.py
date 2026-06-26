"""
环境监控系统 - 服务器端配置
"""
import os

# ==================== MQTT 配置 ====================
MQTT_BROKER_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_BROKER_PORT = int(os.getenv("MQTT_PORT", 1883))
MQTT_USERNAME = os.getenv("MQTT_USERNAME", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")
MQTT_CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "env_monitor_server")
MQTT_SUBSCRIBE_TOPIC = os.getenv("MQTT_SUBSCRIBE_TOPIC", "env_monitor/+/data")
MQTT_QOS = int(os.getenv("MQTT_QOS", 1))

# ==================== 数据库配置 ====================
DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "data", "sensor.db"))

# ==================== Flask API 配置 ====================
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", 5000))
API_DEBUG = os.getenv("API_DEBUG", "false").lower() == "true"

# ==================== 设备配置 ====================
DEFAULT_DEVICE_ID = os.getenv("DEFAULT_DEVICE_ID", "env_monitor_01")
