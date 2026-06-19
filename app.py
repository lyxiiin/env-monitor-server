"""
环境监控系统 - 服务器端主入口
启动 MQTT 桥接（后台线程）+ Flask HTTP API（主线程）
"""
import logging
import signal
import sys

import config
import database
import mqtt_bridge
from api import create_app

# ==================== 日志配置 ====================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("app")


def _shutdown(signum, frame):
    """优雅退出"""
    logger.info("收到退出信号 (%s)，正在关闭...", signal.Signals(signum).name)
    mqtt_bridge.stop()
    logger.info("服务已停止")
    sys.exit(0)


def main():
    # 注册退出信号
    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    # 1. 初始化数据库
    logger.info("初始化数据库: %s", config.DB_PATH)
    database.init_db()

    # 2. 启动 MQTT 桥接（后台线程，非阻塞）
    logger.info("启动 MQTT 桥接...")
    mqtt_bridge.start()

    # 3. 启动 Flask API（主线程）
    app = create_app()
    logger.info("启动 HTTP API: http://%s:%d", config.API_HOST, config.API_PORT)
    app.run(host=config.API_HOST, port=config.API_PORT, debug=config.API_DEBUG, use_reloader=False)


if __name__ == "__main__":
    main()
