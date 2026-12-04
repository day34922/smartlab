# -*- coding: utf-8 -*-
"""
SmartLab 演示用假数据 + 假 Adapter（非真实设备）

作用：
  1. 每 1 秒把 65 台在用的设备实例写成 ONLINE，并生成一组随时间波动的假属性值；
  2. 刷 ADAPTER_INDEX.last_heartbeat，让后端的“心跳超时扫描”不会把设备判成离线；
  3. 假装成现场 Adapter：订阅 smartlab/adapter/{adapter}/{point}/command，
     收到指令后回 COMMAND_RUNNING / COMMAND_COMPLETED，
     并把该设备的属性按指令目标推进（机械臂脉冲、反应釜温度/压力、流量、阀门开关）。

回执报文（EventMessageFormat）：
  topic   smartlab/adapter/{adapterName}/{devicePoint}/event
  payload {timestamp, adapterName, devicePoint, eventName, messageId, payload?}

注意：
  * 纯演示，不写 DATA_RECORD 历史表；真机上线会覆盖这些值，联调前先停脚本：
        Stop-ScheduledTask -TaskName "SmartLab Fake Devices"
  * 每条指令的执行时长都控制在 6 秒内（后端看门狗 10 秒超时会熔断 FAILED）。

运行：
  python.exe D:\smartlab3\.run\fake_devices.py
"""

import json
import math
import os
import sys
import threading
import time
import traceback
from datetime import datetime

import psycopg2
import paho.mqtt.client as mqtt

DB = dict(host="101.42.50.179", port=5432, dbname="lab", user="user", password="123456")
MQTT_HOST = "127.0.0.1"
MQTT_PORT = 1883
MQTT_USER = "lab_system"
MQTT_PASSWORD = "123456"
CLIENT_ID = "smartlab_fake_adapter"

INTERVAL = 0.5          # 主循环间隔
HEARTBEAT_EVERY = 2.0   # 心跳刷新间隔
COMMAND_TOPIC = "smartlab/adapter/+/+/command"

LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "fake_devices.log")

LOCK = threading.RLock()
RUNTIMES = {}           # instance_id -> runtime
ROUTES = {}             # (adapterName, devicePoint) -> runtime


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    try:
        print(line, flush=True)
    except (AttributeError, OSError):
        # pythonw 下没有 stdout
        pass


def to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def load_devices(conn):
    with conn.cursor() as cur:
        cur.execute(
            '''select d.id, d.instance_name, m.model_name, t.current_attr,
                      d.bound_adapter_name, d.bound_device_point
               from "DEVICE_INSTANCES" d
               join "DEVICE_MODELS" m on m.id = d.device_model_id
               left join "DEVICE_TWIN_STATES" t on t.instance_id = d.id
               where d.lifecycle_status = 'IN_USE'
               order by d.id'''
        )
        return cur.fetchall()


def channel_of(name):
    tail = str(name or "").split("#")[-1]
    return int(tail) if tail.isdigit() else 0


def auto_values(model, name, tick, index):
    """未被指令控制过的设备，温度/压力/流量一律为 0；返回 None 表示不动。"""
    if model == "反应釜模型":
        return {"attribute_1": 0.0, "attribute_2": 0.0}
    if model == "热阱模型":
        return {"attribute_1": 0.0}
    if model == "气质流量计模型":
        return {"attribute_1": 0.0}
    if model == "保温箱模型":
        return {"attribute_1": 0.0}
    if model == "色谱仪伴热模型":
        return {"attribute_1": 0.0}
    if model in ("电磁阀模型", "气密连接器模型", "电动阀模型", "气动矫正器模型"):
        return {"attribute_1": True}
    if model == "PLC控制模型":
        return {f"attribute_{i}": True for i in range(1, 11)}
    if model == "摄像头模型":
        return {f"attribute_{i}": (i % 2 == 0) for i in range(1, 5)}
    return None


ARM_AXIS = {1: ("attribute_2", "attribute_1"),   # 轴号 -> (脉冲属性, 状态属性)
            2: ("attribute_4", "attribute_3"),
            3: ("attribute_6", "attribute_5")}


def plan_command(model, command, params):
    """把一条 Adapter 指令翻译成 (执行秒数, 渐变属性 {attr: 目标值}, 立即属性 {attr: 值})。"""
    p = params or {}

    if model == "反应釜模型":
        if command == "heat":
            target = None
            for i in range(1, 11):
                value = to_float(p.get(f"temperature{i}"))
                if value is not None:
                    target = value
                    break
            return (6.0, {"attribute_1": target}, {}) if target is not None else (1.0, {}, {})
        if command == "pressurize":
            target = to_float(p.get("targetPressure"))
            return (3.0, {"attribute_2": target}, {}) if target is not None else (1.0, {}, {})
        if command in ("stopHeat", "stopPressurize", "setAlarmTemp"):
            return (1.0, {}, {})

    if model == "热阱模型" and command == "setTemp":
        target = to_float(p.get("temperature"))
        return (4.0, {"attribute_1": target}, {}) if target is not None else (1.0, {}, {})

    if model == "气质流量计模型" and command == "setFlow":
        target = to_float(p.get("flow"))
        return (2.0, {"attribute_1": target}, {}) if target is not None else (1.0, {}, {})

    if model in ("电磁阀模型", "电动阀模型"):
        if command == "open":
            return (0.8, {}, {"attribute_1": True})
        if command == "close":
            return (0.8, {}, {"attribute_1": False})

    # 气密连接器：attribute_1 是“闭合状态”，电平 1 = 打开 = 未闭合
    if model == "气密连接器模型" and command == "SetExtDoBit":
        level = to_float(p.get("Value"))
        if level is not None:
            return (0.8, {}, {"attribute_1": level == 0})
    if model == "气动矫正器模型" and command == "SetExtDoBit":
        level = to_float(p.get("Value"))
        if level is not None:
            return (0.8, {}, {"attribute_1": level != 0})

    if model == "机械臂模型":
        axis = int(to_float(p.get("axis")) or 0)
        pulse_attr, state_attr = ARM_AXIS.get(axis, (None, None))
        if command == "MoveAbsolute" and pulse_attr:
            target = to_float(p.get("position"))
            if target is not None:
                return (3.5, {pulse_attr: target}, {state_attr: "运动中"})
            return (1.0, {}, {})
        if command == "Jog" and pulse_attr:
            direction = str(p.get("dir") or "")
            step = -8000 if ("反" in direction or "负" in direction) else 8000
            return (1.5, {}, {pulse_attr: ("__jog__", step), state_attr: "运动中"})
        if command == "Stop":
            return (1.0, {}, {})
        if command == "ResetMotion":
            return (2.0, {"attribute_2": 0, "attribute_4": 0, "attribute_6": 0},
                    {"attribute_1": "静止", "attribute_3": "静止", "attribute_5": "静止"})
        if command == "SetGripper":
            level = to_float(p.get("Value"))
            if level is not None:
                return (0.8, {}, {"attribute_7": level != 0})

    return (1.0, {}, {})


def publish_event(rt, event_name, message_id, extra=None):
    topic = f"smartlab/adapter/{rt['adapter']}/{rt['point']}/event"
    payload = {
        "timestamp": int(time.time() * 1000),
        "adapterName": rt["adapter"],
        "devicePoint": rt["point"],
        "deviceInstanceId": rt["id"],
        "eventName": event_name,
        "messageId": message_id,
    }
    if extra:
        payload["payload"] = extra
    client = MQTT_CLIENT.get("client")
    if client is None:
        return
    try:
        client.publish(topic, json.dumps(payload, ensure_ascii=False), qos=1)
        log(f"  -> event {event_name} {rt['name']}({rt['id']}) msg={message_id[:8] if message_id else '-'}")
    except Exception:
        log("event publish failed:\n" + traceback.format_exc())


MQTT_CLIENT = {}


def on_connect(client, userdata, flags, reason_code, properties=None):
    log(f"mqtt connected rc={reason_code}")
    client.subscribe(COMMAND_TOPIC, qos=1)


def on_disconnect(client, userdata, flags, reason_code, properties=None):
    log(f"mqtt disconnected rc={reason_code}")


def on_message(client, userdata, message):
    try:
        payload = json.loads(message.payload.decode("utf-8"))
    except Exception:
        log("bad command payload: " + message.payload.decode("utf-8", "ignore")[:200])
        return

    adapter = payload.get("adapterName") or message.topic.split("/")[2]
    point = payload.get("devicePoint") or message.topic.split("/")[3]
    command = payload.get("commandName")
    message_id = payload.get("messageId") or ""
    params = payload.get("parameters") or {}

    with LOCK:
        rt = ROUTES.get((adapter, point))
        if rt is None:
            log(f"!! 未匹配设备的指令 {adapter}/{point} cmd={command}")
            return
        duration, moves, sets = plan_command(rt["model"], command, params)
        now = time.time()
        rt["touched"] = True
        rt["busy"] = {
            "messageId": message_id,
            "command": command,
            "runAt": now + 0.3,
            "endAt": now + 0.3 + duration,
            "runningSent": False,
            "moves": moves,
        }
        # 立即类属性先落地
        for attr, value in sets.items():
            if isinstance(value, tuple) and value and value[0] == "__jog__":
                base = to_float(rt["cur"].get(attr)) or 0.0
                rt["cur"][attr] = int(base + value[1])
            else:
                rt["cur"][attr] = value
        log(f"<- cmd {command} {rt['name']}({rt['id']}) {adapter}/{point} "
            f"params={json.dumps(params, ensure_ascii=False)} dur={duration}s")


def apply_moves(rt, now):
    """把 busy 里的渐变属性按进度写入 cur。"""
    busy = rt.get("busy")
    if not busy:
        return
    for attr, target in list(busy["moves"].items()):
        start = busy["runAt"]
        span = max(0.1, busy["endAt"] - start)
        progress = min(1.0, max(0.0, (now - start) / span))
        begin = to_float(busy.setdefault("fromValue", {}).get(attr))
        if begin is None:
            begin = to_float(rt["cur"].get(attr)) or 0.0
            busy["fromValue"][attr] = begin
        value = begin + (target - begin) * progress
        rt["cur"][attr] = int(round(value)) if attr.startswith("attribute_") and attr in ("attribute_2", "attribute_4", "attribute_6") else round(value, 3)
        if progress >= 1.0:
            rt["cur"][attr] = int(target) if attr in ("attribute_2", "attribute_4", "attribute_6") else round(target, 3)
            busy["moves"].pop(attr, None)


def tick_busy(rt, now):
    busy = rt.get("busy")
    if not busy:
        return
    if not busy["runningSent"] and now >= busy["runAt"]:
        busy["runningSent"] = True
        publish_event(rt, "COMMAND_RUNNING", busy["messageId"])
    apply_moves(rt, now)
    if now >= busy["endAt"]:
        for attr in ("attribute_1", "attribute_3", "attribute_5"):
            if rt["model"] == "机械臂模型" and rt["cur"].get(attr) == "运动中":
                rt["cur"][attr] = "静止"
        publish_event(rt, "COMMAND_COMPLETED", busy["messageId"])
        rt["busy"] = None


def build_runtimes(devices):
    runtimes = {}
    routes = {}
    for iid, name, model, base_attr, adapter, point in devices:
        cur = dict(base_attr or {})
        if model == "机械臂模型":
            cur.update({"attribute_1": "静止", "attribute_2": 0, "attribute_3": "静止",
                        "attribute_4": 0, "attribute_5": "静止", "attribute_6": 0,
                        "attribute_7": False})
        rt = {"id": iid, "name": name, "model": model, "adapter": adapter, "point": point,
              "cur": cur, "touched": False, "busy": None}
        runtimes[iid] = rt
        if adapter and point:
            routes[(adapter, point)] = rt
    return runtimes, routes


def main():
    log("=== fake devices + fake adapter start ===")
    conn = psycopg2.connect(**DB)
    conn.autocommit = False
    devices = load_devices(conn)

    global RUNTIMES, ROUTES
    RUNTIMES, ROUTES = build_runtimes(devices)
    log(f"loaded {len(RUNTIMES)} devices, routes {len(ROUTES)}")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=CLIENT_ID)
    client.username_pw_set(MQTT_USER, MQTT_PASSWORD)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.reconnect_delay_set(3, 15)
    MQTT_CLIENT["client"] = client
    try:
        client.connect(MQTT_HOST, MQTT_PORT, 30)
        client.loop_start()
    except Exception:
        log("mqtt connect failed:\n" + traceback.format_exc())

    tick = 0
    last_heartbeat = 0.0
    while True:
        try:
            tick += 1
            now = time.time()

            with LOCK:
                rows = []
                for index, rt in enumerate(RUNTIMES.values()):
                    tick_busy(rt, now)
                    if not rt["touched"]:
                        values = auto_values(rt["model"], rt["name"], tick, index)
                        if values:
                            rt["cur"].update(values)
                    rows.append((rt["id"], json.dumps(rt["cur"], ensure_ascii=False)))

            values_sql = ",".join(["(%s,%s::jsonb)"] * len(rows))
            flat = [item for iid, attrs in rows for item in (iid, attrs)]

            with conn.cursor() as cur:
                cur.execute(
                    f'''update "DEVICE_TWIN_STATES" t
                        set current_attr = t.current_attr || v.attrs,
                            online_status = 'ONLINE',
                            last_online_time = now(),
                            update_time = now()
                        from (values {values_sql}) as v(instance_id, attrs)
                        where t.instance_id = v.instance_id''',
                    flat,
                )
                if now - last_heartbeat >= HEARTBEAT_EVERY:
                    last_heartbeat = now
                    cur.execute('update "ADAPTER_INDEX" set last_heartbeat = now(), update_time = now()')
            conn.commit()

            if tick % 120 == 1:
                log(f"tick={tick} devices={len(rows)}")
            time.sleep(INTERVAL)
        except KeyboardInterrupt:
            log("stopped by user")
            break
        except Exception:
            conn.rollback()
            log("error:\n" + traceback.format_exc())
            time.sleep(3)
            try:
                if conn.closed:
                    conn = psycopg2.connect(**DB)
                    conn.autocommit = False
                    devices = load_devices(conn)
                    with LOCK:
                        RUNTIMES, ROUTES = build_runtimes(devices)
            except Exception:
                log("reconnect failed:\n" + traceback.format_exc())
                time.sleep(3)

    try:
        client.loop_stop()
        client.disconnect()
    except Exception:
        pass
    conn.close()
    log("=== fake devices + fake adapter exit ===")


if __name__ == "__main__":
    sys.exit(main())
