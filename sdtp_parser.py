"""
SDTP (Sensor Data Transmission Protocol) 解析器
对应设备端 sensor_protocol.c 的 Python 实现

帧格式：SYNC(0xAA55) + Timestamp(4B BE) + Count(1B) + Flags(1B) + TLV... + CRC8(1B)
"""
import struct
from typing import Optional

# ==================== 传感器类型 ====================
SENSOR_TYPE_SCD41_CO2  = 0x01   # uint16 大端
SENSOR_TYPE_SCD41_TEMP = 0x02   # float32 大端 IEEE754
SENSOR_TYPE_SCD41_HUM  = 0x03   # float32 大端 IEEE754
SENSOR_TYPE_SHT40_TEMP = 0x04   # float32 大端 IEEE754
SENSOR_TYPE_SHT40_HUM  = 0x05   # float32 大端 IEEE754

SYNC_HI = 0xAA
SYNC_LO = 0x55


def _crc8(data: bytes) -> int:
    """CRC-8 校验（多项式 0x07，初始值 0x00），与设备端 crc8() 一致"""
    crc = 0x00
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def _decode_tlv_value(sensor_type: int, value_bytes: bytes) -> Optional[float]:
    """根据传感器类型解码 TLV 值"""
    if sensor_type == SENSOR_TYPE_SCD41_CO2:
        if len(value_bytes) != 2:
            return None
        return struct.unpack(">H", value_bytes)[0]
    elif sensor_type in (SENSOR_TYPE_SCD41_TEMP, SENSOR_TYPE_SCD41_HUM,
                         SENSOR_TYPE_SHT40_TEMP, SENSOR_TYPE_SHT40_HUM):
        if len(value_bytes) != 4:
            return None
        return struct.unpack(">f", value_bytes)[0]
    return None


def _sensor_type_name(sensor_type: int) -> str:
    """传感器类型名称"""
    names = {
        SENSOR_TYPE_SCD41_CO2:  "co2",
        SENSOR_TYPE_SCD41_TEMP: "temperature",
        SENSOR_TYPE_SCD41_HUM:  "humidity",
        SENSOR_TYPE_SHT40_TEMP: "sht40_temperature",
        SENSOR_TYPE_SHT40_HUM:  "sht40_humidity",
    }
    return names.get(sensor_type, f"unknown_0x{sensor_type:02X}")


def parse_hex(hex_str: str) -> Optional[dict]:
    """
    解析十六进制编码的 SDTP 帧

    Args:
        hex_str: hex 字符串（如 "AA5500000001..."）

    Returns:
        解析后的字典，失败返回 None
        {
            "timestamp": int,        # Unix 时间戳
            "flags": int,            # 帧标志位
            "readings": {            # 传感器读数（按名称索引）
                "co2": 650,
                "temperature": 25.3,
                "humidity": 55.2
            }
        }
    """
    hex_str = hex_str.strip()
    if len(hex_str) < 2:
        return None

    try:
        data = bytes.fromhex(hex_str)
    except ValueError:
        return None

    return parse_bytes(data)


def parse_bytes(data: bytes) -> Optional[dict]:
    """
    解析原始字节的 SDTP 帧

    Args:
        data: 原始二进制帧数据

    Returns:
        解析后的字典，失败返回 None
    """
    # 最小帧长度：SYNC(2) + Timestamp(4) + Count(1) + Flags(1) + CRC(1) = 9
    if len(data) < 9:
        return None

    # 校验同步头
    if data[0] != SYNC_HI or data[1] != SYNC_LO:
        return None

    # CRC 校验（SYNC 之后、CRC 之前的所有字节）
    payload = data[2:-1]  # 去掉 SYNC(2B) 和 CRC(1B)
    expected_crc = _crc8(payload)
    if expected_crc != data[-1]:
        return None

    # 解析时间戳（4 字节大端 uint32）
    timestamp = struct.unpack(">I", data[2:6])[0]

    # TLV 数量
    tlv_count = data[6]

    # Flags
    flags = data[7]

    # 解析 TLV 记录
    readings = {}
    offset = 8  # 从 Flags 之后开始
    for _ in range(tlv_count):
        if offset + 2 > len(data) - 1:  # -1 是 CRC
            break
        tlv_type = data[offset]
        tlv_len = data[offset + 1]
        offset += 2

        if offset + tlv_len > len(data) - 1:
            break
        tlv_value = data[offset:offset + tlv_len]
        offset += tlv_len

        decoded = _decode_tlv_value(tlv_type, tlv_value)
        if decoded is not None:
            name = _sensor_type_name(tlv_type)
            readings[name] = decoded

    return {
        "timestamp": timestamp,
        "flags": flags,
        "readings": readings,
    }
