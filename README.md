# ESP 环境监控系统 - 服务器端

基于 MQTT + Flask + SQLite 的物联网环境监控服务器，接收 ESP 设备通过 MQTT 上报的传感器数据（CO₂、温度、湿度），并提供 HTTP API 进行数据查询。

## 系统架构

```
ESP 设备 --MQTT--> Mosquitto Broker --MQTT--> 本服务器 --存储--> SQLite
                                                  |
                                            Flask HTTP API
                                                  |
                                            前端 / 客户端查询
```

## 项目结构

```
env-monitor-server/
├── app.py            # 主入口，启动 MQTT 桥接和 Flask API
├── config.py         # 配置项（MQTT、数据库、API），支持环境变量覆盖
├── mqtt_bridge.py    # MQTT 桥接服务，订阅主题、解析 SDTP 帧、写入数据库
├── sdtp_parser.py    # SDTP 协议解析器（与设备端 sensor_protocol.c 对应）
├── database.py       # SQLite 数据库操作层
├── api.py            # Flask HTTP API 接口
├── verify_e2e.py     # 端到端验证脚本
├── requirements.txt  # Python 依赖
└── data/
    └── sensor.db     # SQLite 数据库文件（运行后自动生成）
```

## 环境要求

- Python 3.10+
- Mosquitto（或其他 MQTT Broker）

## 安装

### 1. 克隆项目并安装依赖

```bash
cd env-monitor-server
pip install -r requirements.txt
```

依赖列表：
- `paho-mqtt` >= 1.6.0（MQTT 客户端）
- `flask` >= 3.0.0（HTTP API 框架）

### 2. 确保 MQTT Broker 已运行

需要在本机或远程主机上运行一个 MQTT Broker（如 Mosquitto），默认监听 `localhost:1883`。

## 配置

所有配置项均可通过 **环境变量** 覆盖，默认值如下：

| 配置项            | 环境变量               | 默认值                 | 说明                            |
|-------------------|------------------------|------------------------|---------------------------------|
| MQTT Broker 地址  | `MQTT_HOST`            | `localhost`            | MQTT Broker 主机地址            |
| MQTT Broker 端口  | `MQTT_PORT`            | `1883`                 | MQTT Broker 端口                |
| MQTT 用户名       | `MQTT_USERNAME`        | （空）                 | MQTT 认证用户名                 |
| MQTT 密码         | `MQTT_PASSWORD`        | （空）                 | MQTT 认证密码                   |
| MQTT Client ID    | `MQTT_CLIENT_ID`       | `env_monitor_server`   | MQTT 客户端标识                 |
| 订阅主题          | `MQTT_SUBSCRIBE_TOPIC` | `env/sensor/#`         | 订阅的 MQTT 主题               |
| QoS               | `MQTT_QOS`             | `1`                    | MQTT 消息服务质量等级           |
| 数据库路径        | `DB_PATH`              | `data/sensor.db`       | SQLite 数据库文件路径           |
| API 监听地址      | `API_HOST`             | `0.0.0.0`              | Flask 监听地址                  |
| API 端口          | `API_PORT`             | `5000`                 | Flask 监听端口                  |
| Debug 模式        | `API_DEBUG`            | `false`                | 是否启用 Flask 调试模式         |
| 默认设备 ID       | `DEFAULT_DEVICE_ID`    | `env_monitor_01`       | 无法从 topic 解析时的默认设备标识 |

## 启动

```bash
python app.py
```

启动后服务将：
1. 初始化 SQLite 数据库（自动创建表）
2. 在后台线程启动 MQTT 桥接，连接 Broker 并订阅传感器数据
3. 在主线程启动 Flask HTTP API

如需自定义配置，通过环境变量传入：

```bash
# Linux / macOS
MQTT_HOST=192.168.1.100 MQTT_USERNAME=admin MQTT_PASSWORD=secret API_PORT=8080 python app.py

# Windows PowerShell
$env:MQTT_HOST="192.168.1.100"; $env:MQTT_USERNAME="admin"; $env:MQTT_PASSWORD="secret"; python app.py
```

## HTTP API

服务启动后默认监听 `http://0.0.0.0:5000`，提供以下接口：

### 获取最新数据

```
GET /api/v1/latest?device_id=env_monitor_01
```

响应示例：
```json
{
  "code": 0,
  "data": {
    "id": 1,
    "device_id": "env_monitor_01",
    "timestamp": 1718784000,
    "co2": 650,
    "temperature": 25.3,
    "humidity": 55.2,
    "flags": 0,
    "datetime": "2024-06-19T08:00:00+00:00"
  }
}
```

### 查询历史数据

```
GET /api/v1/history?device_id=env_monitor_01&start=1718700000&end=1718800000&limit=50
```

| 参数        | 必填 | 说明                                     |
|-------------|------|------------------------------------------|
| `device_id` | 否   | 设备标识                                 |
| `start`     | 否   | 起始时间（Unix 时间戳）                  |
| `end`       | 否   | 结束时间（Unix 时间戳）                  |
| `limit`     | 否   | 返回条数上限，默认 100，最大 1000         |

### 服务状态

```
GET /api/v1/status
```

响应示例：
```json
{
  "code": 0,
  "data": {
    "mqtt_connected": true,
    "db_total_records": 1024,
    "time": "2024-06-19T08:00:00+00:00"
  }
}
```

## SDTP 协议

服务器使用自定义的 **SDTP (Sensor Data Transmission Protocol)** 解析设备上报数据，与设备端 `sensor_protocol.c` 对应。

帧格式：
```
SYNC(0xAA55) + Timestamp(4B 大端) + Count(1B) + Flags(1B) + TLV数据... + CRC8(1B)
```

支持的传感器类型：

| 类型码 | 名称         | 数据格式               |
|--------|--------------|------------------------|
| 0x01   | SCD41 CO₂    | uint16 大端 (ppm)      |
| 0x02   | SCD41 温度   | float32 大端 (°C)      |
| 0x03   | SCD41 湿度   | float32 大端 (%)       |
| 0x04   | SHT40 温度   | float32 大端 (°C)      |
| 0x05   | SHT40 湿度   | float32 大端 (%)       |

## MQTT 主题约定

设备发布数据的主题格式：
```
env/sensor/{device_id}/data
```

服务器默认订阅 `env/sensor/#`，自动从主题中提取 `{device_id}` 作为设备标识。

## 验证测试

项目提供端到端验证脚本：

```bash
python verify_e2e.py
```

该脚本会模拟设备发送数据，验证 MQTT 接收、SDTP 解析、数据库写入和 API 查询的完整链路。
