"""
下行控制命令功能 - 验证测试
覆盖：模块导入、参数校验、MQTT 发布/响应、API 端到端
"""
import json
import sys
import time
import threading
from unittest.mock import MagicMock, patch

# ==================== 1. 模块导入测试 ====================

def test_imports():
    """验证所有新增模块和属性都能正确导入"""
    print("=" * 60)
    print("测试 1: 模块导入")
    print("=" * 60)

    import config
    assert hasattr(config, "MQTT_COMMAND_TOPIC_TEMPLATE"), "缺少 MQTT_COMMAND_TOPIC_TEMPLATE"
    assert hasattr(config, "MQTT_RESPONSE_SUBSCRIBE_TOPIC"), "缺少 MQTT_RESPONSE_SUBSCRIBE_TOPIC"
    assert hasattr(config, "COMMAND_TIMEOUT_SEC"), "缺少 COMMAND_TIMEOUT_SEC"
    assert hasattr(config, "VALID_COMMANDS"), "缺少 VALID_COMMANDS"
    assert hasattr(config, "VALID_LED_ACTIONS"), "缺少 VALID_LED_ACTIONS"
    assert hasattr(config, "VALID_SENSORS"), "缺少 VALID_SENSORS"
    assert hasattr(config, "MIN_INTERVAL_SEC"), "缺少 MIN_INTERVAL_SEC"
    assert hasattr(config, "MAX_INTERVAL_SEC"), "缺少 MAX_INTERVAL_SEC"
    print("  [PASS] config.py 所有新增属性存在")

    assert config.MQTT_COMMAND_TOPIC_TEMPLATE == "env_monitor/{device_id}/command"
    assert config.MQTT_RESPONSE_SUBSCRIBE_TOPIC == "env_monitor/+/response"
    assert config.COMMAND_TIMEOUT_SEC == 10
    assert config.VALID_COMMANDS == {"report_all", "report_sensor", "set_interval", "led_control"}
    assert config.VALID_LED_ACTIONS == {"on", "off", "color", "blink", "stop_blink", "brightness"}
    assert config.VALID_SENSORS == {"scd41", "sht40"}
    assert config.MIN_INTERVAL_SEC == 30
    assert config.MAX_INTERVAL_SEC == 3600
    print("  [PASS] config.py 所有配置值正确")

    import mqtt_bridge
    assert hasattr(mqtt_bridge, "publish_command"), "缺少 publish_command"
    assert hasattr(mqtt_bridge, "wait_for_response"), "缺少 wait_for_response"
    assert hasattr(mqtt_bridge, "_handle_device_response"), "缺少 _handle_device_response"
    assert hasattr(mqtt_bridge, "_response_cache"), "缺少 _response_cache"
    print("  [PASS] mqtt_bridge.py 所有新增函数/变量存在")

    from api import create_app, _validate_command_params
    assert callable(_validate_command_params), "_validate_command_params 不可调用"
    print("  [PASS] api.py 所有新增函数存在")

    print("  >>> 模块导入测试全部通过!\n")


# ==================== 2. 参数校验逻辑测试 ====================

def test_validation():
    """测试 _validate_command_params 的所有校验规则"""
    print("=" * 60)
    print("测试 2: 命令参数校验 (_validate_command_params)")
    print("=" * 60)

    from api import _validate_command_params

    # --- report_all ---
    assert _validate_command_params("report_all", {}) is None
    print("  [PASS] report_all: 无参数时通过")

    # --- report_sensor ---
    assert _validate_command_params("report_sensor", {"sensor": "scd41"}) is None
    assert _validate_command_params("report_sensor", {"sensor": "sht40"}) is None
    print("  [PASS] report_sensor: 合法 sensor 值通过")

    err = _validate_command_params("report_sensor", {"sensor": "invalid"})
    assert err is not None and "sensor" in err
    print(f"  [PASS] report_sensor: 非法 sensor 被拒 -> {err}")

    err = _validate_command_params("report_sensor", {})
    assert err is not None
    print(f"  [PASS] report_sensor: 缺少 sensor 被拒 -> {err}")

    # --- set_interval ---
    assert _validate_command_params("set_interval", {"interval_sec": 60}) is None
    assert _validate_command_params("set_interval", {"interval_sec": 30}) is None
    assert _validate_command_params("set_interval", {"interval_sec": 3600}) is None
    print("  [PASS] set_interval: 合法值 (30/60/3600) 通过")

    err = _validate_command_params("set_interval", {"interval_sec": 10})
    assert err is not None
    print(f"  [PASS] set_interval: 过小值 10 被拒 -> {err}")

    err = _validate_command_params("set_interval", {"interval_sec": 5000})
    assert err is not None
    print(f"  [PASS] set_interval: 过大值 5000 被拒 -> {err}")

    err = _validate_command_params("set_interval", {"interval_sec": "abc"})
    assert err is not None
    print(f"  [PASS] set_interval: 非整数值被拒 -> {err}")

    err = _validate_command_params("set_interval", {})
    assert err is not None
    print(f"  [PASS] set_interval: 缺少参数被拒 -> {err}")

    # --- led_control ---
    # action: off
    assert _validate_command_params("led_control", {"action": "off"}) is None
    assert _validate_command_params("led_control", {"action": "stop_blink"}) is None
    print("  [PASS] led_control: off/stop_blink 无需额外参数即通过")

    # action: on / color
    assert _validate_command_params("led_control", {"action": "on", "r": 255, "g": 0, "b": 128}) is None
    assert _validate_command_params("led_control", {"action": "color", "r": 0, "g": 255, "b": 0}) is None
    print("  [PASS] led_control: on/color 带 r/g/b 通过")

    err = _validate_command_params("led_control", {"action": "color", "r": 255})
    assert err is not None and "r, g, b" in err
    print(f"  [PASS] led_control: color 缺少 g/b 被拒 -> {err}")

    err = _validate_command_params("led_control", {"action": "on", "r": 255, "g": "x", "b": 0})
    assert err is not None
    print(f"  [PASS] led_control: on 非整数 g 被拒 -> {err}")

    # action: blink
    assert _validate_command_params("led_control", {"action": "blink", "blink_ms": 500}) is None
    print("  [PASS] led_control: blink 合法 blink_ms 通过")

    err = _validate_command_params("led_control", {"action": "blink", "blink_ms": 10})
    assert err is not None and ">=50" in err
    print(f"  [PASS] led_control: blink_ms 过小被拒 -> {err}")

    # action: brightness
    assert _validate_command_params("led_control", {"action": "brightness", "percent": 50}) is None
    assert _validate_command_params("led_control", {"action": "brightness", "percent": 0}) is None
    assert _validate_command_params("led_control", {"action": "brightness", "percent": 100}) is None
    print("  [PASS] led_control: brightness 合法 percent 通过")

    err = _validate_command_params("led_control", {"action": "brightness", "percent": 150})
    assert err is not None
    print(f"  [PASS] led_control: percent 超范围被拒 -> {err}")

    # 未知 action
    err = _validate_command_params("led_control", {"action": "rainbow"})
    assert err is not None and "action" in err
    print(f"  [PASS] led_control: 未知 action 被拒 -> {err}")

    print("  >>> 参数校验测试全部通过!\n")


# ==================== 3. MQTT Bridge 发布/响应测试 ====================

def test_mqtt_bridge():
    """测试 publish_command 和 wait_for_response 逻辑"""
    print("=" * 60)
    print("测试 3: MQTT Bridge publish_command / wait_for_response")
    print("=" * 60)

    import mqtt_bridge
    import config

    # --- publish_command: MQTT 未连接时返回 False ---
    mqtt_bridge._client = None
    mqtt_bridge._connected = False
    result = mqtt_bridge.publish_command("aabbccddeeff", "report_all", "test001")
    assert result is False
    print("  [PASS] publish_command: MQTT 未连接时返回 False")

    # --- publish_command: MQTT 已连接时正确发布 ---
    mock_client = MagicMock()
    mock_result = MagicMock()
    mock_result.rc = 0  # MQTT_ERR_SUCCESS
    mock_client.publish.return_value = mock_result
    mqtt_bridge._client = mock_client
    mqtt_bridge._connected = True

    result = mqtt_bridge.publish_command("aabbccddeeff", "report_all", "test001")
    assert result is True
    mock_client.publish.assert_called_once()
    call_args = mock_client.publish.call_args
    assert call_args[0][0] == "env_monitor/aabbccddeeff/command"
    payload = json.loads(call_args[0][1])
    assert payload["cmd"] == "report_all"
    assert payload["id"] == "test001"
    assert "params" not in payload
    print("  [PASS] publish_command: 无 params 时正确构建 topic 和 payload")

    # 带 params
    mock_client.reset_mock()
    result = mqtt_bridge.publish_command("aabbccddeeff", "set_interval", "test002",
                                        {"interval_sec": 60})
    assert result is True
    call_args = mock_client.publish.call_args
    payload = json.loads(call_args[0][1])
    assert payload["params"]["interval_sec"] == 60
    print("  [PASS] publish_command: 带 params 时 payload 正确")

    # --- wait_for_response: 缓存命中 ---
    mqtt_bridge._response_cache["test_hit"] = {"cmd": "report_all", "id": "test_hit", "status": "ok"}
    resp = mqtt_bridge.wait_for_response("test_hit", timeout=1.0)
    assert resp is not None
    assert resp["status"] == "ok"
    assert "test_hit" not in mqtt_bridge._response_cache  # 已 pop
    print("  [PASS] wait_for_response: 缓存命中时立即返回并清除")

    # --- wait_for_response: 缓存未命中超时 ---
    start = time.time()
    resp = mqtt_bridge.wait_for_response("nonexistent", timeout=0.5)
    elapsed = time.time() - start
    assert resp is None
    assert elapsed >= 0.4  # 至少等了 0.4 秒
    print(f"  [PASS] wait_for_response: 未命中时超时返回 None ({elapsed:.2f}s)")

    # --- wait_for_response: 异步写入缓存后命中 ---
    def delayed_put():
        time.sleep(0.3)
        mqtt_bridge._response_cache["async_test"] = {
            "cmd": "led_control", "id": "async_test", "status": "ok"
        }

    t = threading.Thread(target=delayed_put)
    t.start()
    start = time.time()
    resp = mqtt_bridge.wait_for_response("async_test", timeout=2.0)
    elapsed = time.time() - start
    t.join()
    assert resp is not None
    assert resp["status"] == "ok"
    assert elapsed < 1.5  # 应在 ~0.3s 内命中
    print(f"  [PASS] wait_for_response: 异步写入后 {elapsed:.2f}s 内命中")

    # --- _handle_device_response: 正常解析 ---
    mqtt_bridge._response_cache.clear()
    mock_msg = MagicMock()
    mock_msg.topic = "env_monitor/aabbccddeeff/response"
    mock_msg.payload = json.dumps({"cmd": "set_interval", "id": "resp001", "status": "ok",
                                    "data": {"interval_sec": 120}}).encode("utf-8")
    mqtt_bridge._handle_device_response(mock_msg)
    assert "resp001" in mqtt_bridge._response_cache
    assert mqtt_bridge._response_cache["resp001"]["data"]["interval_sec"] == 120
    print("  [PASS] _handle_device_response: 正常 JSON 响应已缓存")

    # --- _handle_device_response: 缺少 id ---
    mqtt_bridge._response_cache.clear()
    mock_msg2 = MagicMock()
    mock_msg2.topic = "env_monitor/test/response"
    mock_msg2.payload = json.dumps({"cmd": "test", "status": "ok"}).encode("utf-8")
    mqtt_bridge._handle_device_response(mock_msg2)
    assert len(mqtt_bridge._response_cache) == 0
    print("  [PASS] _handle_device_response: 缺少 id 时不缓存")

    # --- _handle_device_response: 非法 JSON ---
    mock_msg3 = MagicMock()
    mock_msg3.topic = "env_monitor/test/response"
    mock_msg3.payload = b"not json at all"
    mqtt_bridge._handle_device_response(mock_msg3)  # 不应抛异常
    print("  [PASS] _handle_device_response: 非法 JSON 不抛异常")

    # 恢复状态
    mqtt_bridge._client = None
    mqtt_bridge._connected = False
    mqtt_bridge._response_cache.clear()

    print("  >>> MQTT Bridge 测试全部通过!\n")


# ==================== 4. API 端到端测试 ====================

def test_api_endpoints():
    """使用 Flask test client 测试 API 端点"""
    print("=" * 60)
    print("测试 4: API 端到端 (Flask Test Client)")
    print("=" * 60)

    from api import create_app
    import mqtt_bridge

    app = create_app()
    client = app.test_client()

    # --- 4.1 无效 JSON ---
    resp = client.post("/api/v1/command", data="not json", content_type="text/plain")
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["code"] == 1
    print(f"  [PASS] 非 JSON 请求 -> 400: {data['message']}")

    # --- 4.2 缺少必填字段 ---
    resp = client.post("/api/v1/command", json={"cmd": "report_all"})
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["code"] == 1 and "device_id" in data["message"]
    print(f"  [PASS] 缺少 device_id -> 400: {data['message']}")

    resp = client.post("/api/v1/command", json={"device_id": "test123"})
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["code"] == 1 and "cmd" in data["message"]
    print(f"  [PASS] 缺少 cmd -> 400: {data['message']}")

    # --- 4.3 不支持的命令 ---
    resp = client.post("/api/v1/command", json={"device_id": "test123", "cmd": "reboot"})
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["code"] == 2
    print(f"  [PASS] 不支持的命令 -> 400: {data['message']}")

    # --- 4.4 参数校验失败 ---
    resp = client.post("/api/v1/command", json={
        "device_id": "test123", "cmd": "set_interval", "params": {"interval_sec": 5}
    })
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["code"] == 3
    print(f"  [PASS] 参数校验失败 -> 400: {data['message']}")

    resp = client.post("/api/v1/command", json={
        "device_id": "test123", "cmd": "led_control", "params": {"action": "color"}
    })
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["code"] == 3 and "r, g, b" in data["message"]
    print(f"  [PASS] LED 缺少 r/g/b -> 400: {data['message']}")

    # --- 4.5 MQTT 未连接时返回 503 ---
    mqtt_bridge._connected = False
    mqtt_bridge._client = None
    resp = client.post("/api/v1/command", json={
        "device_id": "test123", "cmd": "report_all"
    })
    assert resp.status_code == 503
    data = resp.get_json()
    assert data["code"] == 4
    print(f"  [PASS] MQTT 未连接 -> 503: {data['message']}")

    # --- 4.6 正常命令 + mock MQTT 发布 + 模拟响应 ---
    mock_mqtt_client = MagicMock()
    mock_pub_result = MagicMock()
    mock_pub_result.rc = 0
    mock_mqtt_client.publish.return_value = mock_pub_result
    mqtt_bridge._client = mock_mqtt_client
    mqtt_bridge._connected = True

    # 模拟设备在 0.5s 后返回响应
    captured_request_id = {}

    def mock_publish(topic, payload_str, qos=1):
        payload = json.loads(payload_str)
        captured_request_id["id"] = payload["id"]
        result = MagicMock()
        result.rc = 0

        # 异步模拟设备响应
        def send_response():
            time.sleep(0.5)
            mqtt_bridge._response_cache[payload["id"]] = {
                "cmd": payload["cmd"],
                "id": payload["id"],
                "status": "ok",
                "data": {"co2": 650, "temperature": 25.3, "humidity": 55.2}
            }

        t = threading.Thread(target=send_response)
        t.daemon = True
        t.start()
        return result

    mock_mqtt_client.publish.side_effect = mock_publish

    # 测试 report_all
    import config
    config.COMMAND_TIMEOUT_SEC = 5  # 缩短超时

    resp = client.post("/api/v1/command", json={
        "device_id": "aabbccddeeff", "cmd": "report_all"
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["code"] == 0
    assert "request_id" in data
    assert "response" in data
    assert data["response"]["status"] == "ok"
    assert data["response"]["data"]["co2"] == 650
    print(f"  [PASS] report_all 端到端: 收到响应 co2={data['response']['data']['co2']}")

    # 验证 MQTT 发布的 topic 正确
    call_args = mock_mqtt_client.publish.call_args
    assert call_args[0][0] == "env_monitor/aabbccddeeff/command"
    print(f"  [PASS] MQTT topic: {call_args[0][0]}")

    # 测试 set_interval
    def mock_publish_interval(topic, payload_str, qos=1):
        payload = json.loads(payload_str)
        result = MagicMock()
        result.rc = 0

        def send_response():
            time.sleep(0.3)
            mqtt_bridge._response_cache[payload["id"]] = {
                "cmd": payload["cmd"],
                "id": payload["id"],
                "status": "ok",
                "data": {"interval_sec": payload["params"]["interval_sec"]}
            }

        t = threading.Thread(target=send_response)
        t.daemon = True
        t.start()
        return result

    mock_mqtt_client.publish.side_effect = mock_publish_interval

    resp = client.post("/api/v1/command", json={
        "device_id": "aabbccddeeff",
        "cmd": "set_interval",
        "params": {"interval_sec": 120}
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["code"] == 0
    assert data["response"]["data"]["interval_sec"] == 120
    print(f"  [PASS] set_interval 端到端: 新间隔={data['response']['data']['interval_sec']}s")

    # 测试 led_control
    def mock_publish_led(topic, payload_str, qos=1):
        payload = json.loads(payload_str)
        result = MagicMock()
        result.rc = 0

        def send_response():
            time.sleep(0.2)
            mqtt_bridge._response_cache[payload["id"]] = {
                "cmd": payload["cmd"],
                "id": payload["id"],
                "status": "ok"
            }

        t = threading.Thread(target=send_response)
        t.daemon = True
        t.start()
        return result

    mock_mqtt_client.publish.side_effect = mock_publish_led

    resp = client.post("/api/v1/command", json={
        "device_id": "aabbccddeeff",
        "cmd": "led_control",
        "params": {"action": "color", "r": 255, "g": 0, "b": 128}
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["code"] == 0
    assert data["response"]["status"] == "ok"
    print(f"  [PASS] led_control 端到端: status={data['response']['status']}")

    # 测试 report_sensor
    def mock_publish_sensor(topic, payload_str, qos=1):
        payload = json.loads(payload_str)
        result = MagicMock()
        result.rc = 0

        def send_response():
            time.sleep(0.3)
            mqtt_bridge._response_cache[payload["id"]] = {
                "cmd": payload["cmd"],
                "id": payload["id"],
                "status": "ok",
                "data": {"co2": 420, "temperature": 23.5, "humidity": 60.1}
            }

        t = threading.Thread(target=send_response)
        t.daemon = True
        t.start()
        return result

    mock_mqtt_client.publish.side_effect = mock_publish_sensor

    resp = client.post("/api/v1/command", json={
        "device_id": "aabbccddeeff",
        "cmd": "report_sensor",
        "params": {"sensor": "scd41"}
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["code"] == 0
    assert data["response"]["data"]["co2"] == 420
    print(f"  [PASS] report_sensor 端到端: co2={data['response']['data']['co2']}")

    # 恢复状态
    mqtt_bridge._client = None
    mqtt_bridge._connected = False
    mqtt_bridge._response_cache.clear()
    config.COMMAND_TIMEOUT_SEC = 10

    print("  >>> API 端到端测试全部通过!\n")


# ==================== 5. _on_message 路由测试 ====================

def test_on_message_routing():
    """测试 _on_message 能正确区分 /data 和 /response 消息"""
    print("=" * 60)
    print("测试 5: _on_message 消息路由")
    print("=" * 60)

    import mqtt_bridge

    # /response topic 走 _handle_device_response
    mqtt_bridge._response_cache.clear()
    mock_msg = MagicMock()
    mock_msg.topic = "env_monitor/aabbccddeeff/response"
    mock_msg.payload = json.dumps({"cmd": "test", "id": "route001", "status": "ok"}).encode()

    mqtt_bridge._on_message(None, None, mock_msg)
    assert "route001" in mqtt_bridge._response_cache
    print("  [PASS] /response topic 正确路由到 _handle_device_response")

    # /data topic 走 SDTP 解析（使用无效 hex 数据验证不会误入 response 处理）
    mqtt_bridge._response_cache.clear()
    mock_msg2 = MagicMock()
    mock_msg2.topic = "env_monitor/aabbccddeeff/data"
    mock_msg2.payload = b"invalid_hex_data"
    mqtt_bridge._on_message(None, None, mock_msg2)
    assert len(mqtt_bridge._response_cache) == 0  # 不应写入 response cache
    print("  [PASS] /data topic 不走 response 处理路径")

    mqtt_bridge._response_cache.clear()
    print("  >>> 消息路由测试通过!\n")


# ==================== 主入口 ====================

if __name__ == "__main__":
    passed = 0
    failed = 0

    tests = [
        ("模块导入", test_imports),
        ("参数校验", test_validation),
        ("MQTT Bridge", test_mqtt_bridge),
        ("API 端到端", test_api_endpoints),
        ("消息路由", test_on_message_routing),
    ]

    for name, func in tests:
        try:
            func()
            passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {name}: {e}")
            import traceback
            traceback.print_exc()
            print()

    print("=" * 60)
    print(f"测试结果: {passed} 通过, {failed} 失败 (共 {len(tests)} 组)")
    print("=" * 60)

    sys.exit(1 if failed > 0 else 0)
