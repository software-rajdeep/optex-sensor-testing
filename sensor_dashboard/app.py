#!/usr/bin/env python3
"""OPTEX sensor dashboard (ZA-BL150 and CD2S-50).

Reads IO-Link sensors through an OPTEX UR-ES16DT master (Modbus/TCP, port 502)
and serves a small white / navy-blue web page on http://127.0.0.1:8796/.

  * sensor selector (search + dropdown) at the top: ZA-BL150 / CD2S-50
  * live process data per sensor
  * every parameter from each sensor IODD (read / write via LB000 ISDU)
  * manual reference tab per sensor

The existing za_bl150_dashboard folder is left untouched.
Standard library only. Environment overrides:
  ZA_MASTER_HOST (192.168.1.13)  ZA_MASTER_PORT (502)
  SENSOR_HTTP_HOST (127.0.0.1)   SENSOR_HTTP_PORT (8796)
  ZA_PORT_NO (auto-detect)        CD2S_PORT_NO (auto-detect)
"""
import json
import os
import socket
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
MASTER_HOST = os.environ.get("ZA_MASTER_HOST", "192.168.1.13")
MASTER_PORT = int(os.environ.get("ZA_MASTER_PORT", "502"))
HTTP_HOST = os.environ.get("SENSOR_HTTP_HOST", "127.0.0.1")
HTTP_PORT = int(os.environ.get("SENSOR_HTTP_PORT", "8796"))

ISDU_TARGET = 0x0001          # LB000 (ISDU access library, channel group)
REG_CTL_TARGET = 603
REG_TRIGGER = 611
REG_RESULT = 613              # 2 = read done, 4 = write done / error
REG_ERROR = 614
REG_FLAG = 617
AREA_BASE = 700               # 24 registers: 700..723
AREA_LEN = 24

DEVICE_MODEL_BASE = 7544      # connected-device model name, 32 words/channel
DEVICE_MODEL_WORDS = 32

_tid = 0
_io_lock = threading.RLock()  # serialises every Modbus / ISDU transaction
_state_lock = threading.Lock()

ISDU_ERRORS = {
    0x11: "Index not available",
    0x12: "Subindex not available",
    0x13: "Service temporarily not available",
    0x15: "Access denied",
    0x21: "Parameter value out of range",
    0x22: "Parameter value out of range",
    0x23: "Parameter length overrun",
    0x24: "Parameter length underrun",
    0x30: "Parameter access denied",
    0x31: "Parameter unknown",
    0x32: "Parameter not writable",
    0x33: "Parameter not readable",
    0xFF: "ISDU service not available",
}


class SensorError(Exception):
    pass


# --------------------------------------------------------------------------
# Modbus/TCP (one persistent connection, unit id 1, FC3 / FC16)
# --------------------------------------------------------------------------
_sock = None


def _close_sock():
    global _sock
    try:
        if _sock is not None:
            _sock.close()
    except Exception:
        pass
    _sock = None


def _recv_exact(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise SensorError("master closed the connection")
        buf += chunk
    return buf


def _rpc(pdu, timeout=2.0):
    global _tid, _sock
    with _io_lock:
        last_exc = None
        for attempt in (0, 1):
            try:
                if _sock is None:
                    _sock = socket.create_connection((MASTER_HOST, MASTER_PORT), timeout)
                    _sock.settimeout(timeout)
                _tid = (_tid + 1) & 0xFFFF
                frame = struct.pack(">HHHB", _tid, 0, len(pdu) + 1, 1) + pdu
                _sock.sendall(frame)
                hdr = _recv_exact(_sock, 7)
                _tid_r, _pid, ln, _unit = struct.unpack(">HHHB", hdr)
                if ln < 2 or ln > 260:
                    raise SensorError("bad Modbus reply length")
                body = _recv_exact(_sock, ln - 1)
                if body[0] & 0x80:
                    raise SensorError("Modbus exception %d" % body[1])
                return body
            except (OSError, socket.timeout, SensorError) as exc:
                last_exc = exc
                _close_sock()
                if attempt == 0:
                    time.sleep(0.08)
        raise SensorError("master %s:%d unreachable (%s)" % (MASTER_HOST, MASTER_PORT, last_exc))


def read_regs(addr, count):
    body = _rpc(struct.pack(">BHH", 3, addr, count))
    nb = body[1]
    if nb < 2 * count:
        raise SensorError("short Modbus data")
    return list(struct.unpack(">" + "H" * count, body[2:2 + 2 * count]))


def write_regs(addr, values):
    values = [int(v) & 0xFFFF for v in values]
    pdu = struct.pack(">BHHB", 16, addr, len(values), len(values) * 2)
    pdu += b"".join(struct.pack(">H", v) for v in values)
    _rpc(pdu)


def _unswap(data):
    b = bytearray(data)
    for i in range(0, len(b) - 1, 2):
        b[i], b[i + 1] = b[i + 1], b[i]
    return bytes(b)


def _encode_words(data):
    """Little-endian byte stream -> master register words (16-bit words, byte-swapped)."""
    if len(data) % 2:
        data += b"\x00"
    payload = _unswap(data)
    return list(struct.unpack(">" + "H" * (len(payload) // 2), payload))


# --------------------------------------------------------------------------
# ISDU access library LB000 (per channel)
#   area 700..723:  [channel, index, sub, len, flag, 0, 0, 0, data words...]
#   Trigger reg 611: 1 = read, 2 = write.  Reg 603 = 1 selects LB000.
#   Result: 613 = 2 (done), 614 = ISDU error code, 617 = flag.
# --------------------------------------------------------------------------
def _run_area(channel, area_regs, trigger=1):
    area_regs = list(area_regs) + [0] * (AREA_LEN - len(area_regs))
    write_regs(AREA_BASE, area_regs[:AREA_LEN])
    write_regs(REG_CTL_TARGET, [ISDU_TARGET])
    write_regs(REG_TRIGGER, [0])
    write_regs(REG_TRIGGER, [trigger])
    time.sleep(0.03)
    result = 0
    deadline = time.time() + 2.5
    while time.time() < deadline:
        result = read_regs(REG_RESULT, 1)[0]
        if result in (2, 4):
            break
        time.sleep(0.01)
    area = read_regs(AREA_BASE, AREA_LEN)
    try:
        tail = read_regs(REG_ERROR, 4)   # 614 = error, 617 = flag
        err, flag = tail[0], tail[3]
    finally:
        try:
            write_regs(REG_TRIGGER, [0])
        except Exception:
            pass
    if result not in (2, 4):
        raise SensorError("ISDU transaction timed out (result=%s)" % result)
    length = area[3]
    raw = b"".join(struct.pack(">H", v) for v in area[8:])
    data = _unswap(raw)[:length]
    return result, err, flag, data


def isdu_read(channel, index, sub=0):
    last_exc = None
    for attempt in (0, 1):
        with _io_lock:
            try:
                result, err, _flag, data = _run_area(channel, [channel, index, sub, 0, 0, 0, 0, 0])
            except SensorError as exc:
                last_exc = exc
                time.sleep(0.15)
                continue
        if err:
            raise SensorError("ISDU read error 0x%04X (%s)" % (err, ISDU_ERRORS.get(err & 0xFF, "unknown")))
        return data
    raise last_exc


def isdu_write(channel, index, sub, data):
    if len(data) > 32:
        raise SensorError("ISDU payload too long (%d bytes)" % len(data))
    regs = [channel, index, sub, len(data), 0, 0, 0, 0] + _encode_words(data)
    with _io_lock:
        result, err, flag, _echo = _run_area(channel, regs, 2)
    return result, err, flag


# --------------------------------------------------------------------------
# Sensor definitions + catalog + value conversion
# --------------------------------------------------------------------------
def _load_catalog(fname):
    with open(os.path.join(HERE, fname), encoding="utf-8") as fh:
        cat = json.load(fh)
    for it in cat["items"]:
        it["key"] = "%d/%d" % (it["index"], it["sub"])
    return cat


SENSOR_DEFS = {
    "za_bl150": {
        "name": "OPTEX ZA-BL150",
        "short": "ZA-BL150",
        "kind": "za",
        "channel": int(os.environ["ZA_PORT_NO"]) if os.environ.get("ZA_PORT_NO") else None,
        "model_match": "ZA-BL",
        "catalog": "catalog_za_bl150.json",
    },
    "cd2s50": {
        "name": "OPTEX CD2S-50",
        "short": "CD2S-50",
        "kind": "cd2s",
        "channel": int(os.environ["CD2S_PORT_NO"]) if os.environ.get("CD2S_PORT_NO") else None,
        "model_match": "CD2S",
        "catalog": "catalog_cd2s50.json",
    },
    "sa80t4io": {
        "name": "OPTEX SA-80T-4IO",
        "short": "SA-80T-4IO",
        "kind": "sa80",
        "channel": int(os.environ["SA_PORT_NO"]) if os.environ.get("SA_PORT_NO") else None,
        "model_match": "SA-80",
        "catalog": "catalog_sa80t4io.json",
    },
}
SENSOR_ORDER = ["za_bl150", "cd2s50", "sa80t4io"]

CATALOGS = {}
ITEMS_BY_SENSOR = {}
ITEM_BY_KEY = {}
for _sid, _def in SENSOR_DEFS.items():
    _cat = _load_catalog(_def["catalog"])
    _def["catalog_data"] = _cat
    CATALOGS[_sid] = _cat
    ITEMS_BY_SENSOR[_sid] = _cat["items"]
    ITEM_BY_KEY[_sid] = {(it["index"], it["sub"]): it for it in _cat["items"]}


def key_of(it):
    return "%d/%d" % (it["index"], it["sub"])


def _scale(it):
    g = it.get("gradient") or 0
    return g if g not in (0, 1) else 1


def _fmt_number(eng, sc):
    if sc == 0.1:
        return "%.1f" % eng
    if sc == 0.01:
        return "%.2f" % eng
    if sc == 0.001:
        return "%.3f" % eng
    if isinstance(eng, float):
        return "%g" % eng
    return "%g" % eng


def decode_value(it, raw):
    """Raw ISDU bytes -> dict {raw, value, text}."""
    if raw is None:
        return None
    kind = it["kind"]
    if kind == "string":
        text = raw.split(b"\x00")[0].decode("utf-8", "replace")
        return {"raw": text, "value": text, "text": text}
    if kind == "octets":
        text = raw.hex()
        return {"raw": text, "value": text, "text": text}
    if kind == "array":
        return {"raw": None, "value": None, "text": "—"}
    if kind == "float":
        b = bytes(raw[:4]).ljust(4, b"\x00")
        num = struct.unpack("<f", b)[0]
        unit = it.get("unit") or ""
        text = ("%g" % num) + ((" " + unit) if unit else "")
        return {"raw": num, "value": num, "text": text, "unit": unit, "scale": 1}
    n = max(1, ((it.get("bits") or 8) + 7) // 8)
    if kind == "bool":
        num = 1 if (raw and raw[0]) else 0
    else:
        num = int.from_bytes(raw[:n].ljust(n, b"\x00"), "little", signed=(kind == "int"))
    sc = _scale(it)
    eng = num * sc
    unit = it.get("unit") or ""
    text = _fmt_number(eng, sc)
    text += (" " + unit) if unit else ""
    # Prefer the named enum option when there is one. Items with an explicit
    # numeric range are edited as numbers; a stray placeholder option (e.g.
    # Hysteresis carries a single "0" option) must not override the value.
    rng = it.get("range") or {}
    has_numeric_range = ("min" in rng) or ("max" in rng)
    out_of_range = has_numeric_range and (
        ("min" in rng and num < rng["min"]) or ("max" in rng and num > rng["max"]))
    if not has_numeric_range or out_of_range:
        for opt in it.get("values") or []:
            ov = str(opt["value"])
            match = (ov == str(num))
            if kind == "bool":
                match = (ov.lower() == ("true" if num else "false"))
            if match:
                if opt["name"]:
                    text = opt["name"]
                break
    return {"raw": num, "value": eng, "text": text, "unit": unit, "scale": sc}


def encode_value(it, value):
    """User input (engineering units) -> raw ISDU bytes."""
    kind = it["kind"]
    if kind == "string":
        return str(value).encode("utf-8")[: it.get("fixedLength") or 32]
    if kind == "bool":
        if isinstance(value, str):
            value = value.strip().lower() in ("1", "true", "on", "yes")
        return bytes([1 if value else 0])
    if kind == "float":
        try:
            eng = float(value)
        except (TypeError, ValueError):
            raise SensorError("invalid number: %r" % (value,))
        rng = it.get("range") or {}
        if "min" in rng and eng < rng["min"]:
            raise SensorError("value below minimum (%g)" % rng["min"])
        if "max" in rng and eng > rng["max"]:
            raise SensorError("value above maximum (%g)" % rng["max"])
        return struct.pack("<f", eng)
    if kind in ("uint", "int"):
        try:
            eng = float(value)
        except (TypeError, ValueError):
            raise SensorError("invalid number: %r" % (value,))
        sc = _scale(it)
        raw = int(round(eng / sc))
        rng = it.get("range") or {}
        has_numeric_range = ("min" in rng) or ("max" in rng)
        if "min" in rng and raw < rng["min"]:
            raise SensorError("value below minimum (%g)" % (rng["min"] * sc))
        if "max" in rng and raw > rng["max"]:
            raise SensorError("value above maximum (%g)" % (rng["max"] * sc))
        opts = it.get("values") or []
        if opts and not has_numeric_range and str(raw) not in {str(o["value"]) for o in opts}:
            raise SensorError("value is not one of the allowed options")
        n = max(1, ((it.get("bits") or 8) + 7) // 8)
        return int(raw).to_bytes(n, "little", signed=(kind == "int"))
    raise SensorError("unsupported parameter type (%s)" % kind)


# --------------------------------------------------------------------------
# Shared state + background poller
# --------------------------------------------------------------------------
_SA_SCAN = {"ts": 0.0}


def channel_for(sid):
    """Master channel of a sensor; auto-detects by connected model name."""
    cfg = SENSOR_DEFS[sid]
    ch = cfg.get("channel")
    if ch is not None:
        return ch
    token = cfg.get("model_match")
    if time.time() - _SA_SCAN["ts"] > 2.0:
        _SA_SCAN["ts"] = time.time()
        for c in range(16):
            try:
                model = _word_string(read_regs(DEVICE_MODEL_BASE + c * DEVICE_MODEL_WORDS, 16))
            except Exception:
                model = ""
            if token and token in model.upper():
                cfg["channel"] = c
                return c
    raise SensorError("%s not found on any master channel" % cfg["name"])


def _new_live():
    return {
        "ok": False, "ts": 0, "error": None,
        "pid": None, "serial": None, "firmware": None, "hardware": None,
        "vendor": None, "vendor_text": None, "product": None,
        "product_id": None, "product_text": None, "application_tag": None,
        "measurement_raw": None, "measurement_mm": None, "measurement_text": "—",
        "measurement_unit": None,
        "secondary_raw": None, "secondary_value": None, "secondary_text": None, "secondary_label": None,
        "output_state": None,
        "scale": None, "ssc1": None, "ssc2": None, "laser": None,
        "device_status_code": None, "device_status_text": None,
        "peak_error": None, "signal_level_warning": None, "peak_height_warning": None,
        "peak_shape_warning": None, "interference_warning": None, "exposure_time_warning": None,
        "status_word": None, "error_flag": None, "event_flag": None,
        "io_power": None, "overcurrent": None,
        "master_error_code": None, "master_error_index": None, "master_error_sub": None,
        "port_pdin": None,
        "sensor_present": None, "device_model": None, "channel_devices": [],
    }


RECORD_GROUPS = {}
READABLE = {}
for _sid in SENSOR_ORDER:
    _out = []
    _records = {}
    for _it in ITEMS_BY_SENSOR[_sid]:
        if _it["access"] == "wo" or _it.get("poll") is False:
            continue
        if _it.get("record_sub0"):
            _records.setdefault(_it["index"], []).append(_it)
        else:
            _out.append(_it)
    _groups = {}
    for _idx, _group in _records.items():
        _key = _group[0]["key"]
        _groups[_key] = _group
        _out.append(_group[0])
    RECORD_GROUPS[_sid] = _groups
    READABLE[_sid] = _out


def _readable_for(sid):
    return READABLE[sid]


def _new_sensor_state(sid):
    readable = READABLE[sid]
    return {
        "live": _new_live(),
        "params": {},
        "queue": list(readable),
        "readable": readable,
        "identity_done": False,
        "last_full_refresh": 0,
        "pass_started": time.time(),
        "pass_total": len(readable),
        "pass_done": 0,
    }


STATE = {sid: _new_sensor_state(sid) for sid in SENSOR_ORDER}
ACTIVE = {"sensor": SENSOR_ORDER[0]}
REFRESH_FLAGS = {sid: threading.Event() for sid in SENSOR_ORDER}

IDENTITY_ITEMS = [
    (0x10, "vendor"), (0x11, "vendor_text"), (0x12, "product"),
    (0x13, "product_id"), (0x14, "product_text"), (0x15, "serial"),
    (0x16, "hardware"), (0x17, "firmware"), (0x18, "application_tag"),
]

_WARN_BITS = [
    (0x04, "peak_error", "Peak detection error"),
    (0x08, "signal_level_warning", "Signal level warning"),
    (0x10, "peak_height_warning", "Signal peak height warning"),
    (0x20, "peak_shape_warning", "Signal peak shape warning"),
    (0x40, "interference_warning", "Interference peak warning"),
    (0x80, "exposure_time_warning", "Exposure time warning"),
]


def _decode_pdin_za(regs):
    pd = (regs[1] << 16) | regs[0]
    mv = (pd >> 16) & 0xFFFF
    if mv & 0x8000:
        mv -= 0x10000
    scale = (pd >> 8) & 0xFF
    if scale & 0x80:
        scale -= 0x100
    ssc1 = bool(pd & 1)
    ssc2 = bool((pd >> 1) & 1)
    laser = bool((pd >> 2) & 1)
    dev = (pd >> 5) & 0x07
    dev_names = ["Device is OK", "Maintenance required", "Out of specification",
                 "Functional check", "Failure"]
    special = {32764: "No measurement data", -32760: "Out of range (−)", 32760: "Out of range (+)"}
    if mv in special:
        mm = None
        text = special[mv]
    else:
        mm = round(mv * 0.1, 1)
        text = "%.1f mm" % mm
    return {
        "pd": pd, "measurement_raw": mv, "measurement_mm": mm, "measurement_text": text,
        "scale": scale, "ssc1": ssc1, "ssc2": ssc2, "laser": laser,
        "device_status_code": dev, "device_status_text": dev_names[dev] if dev < len(dev_names) else "Unknown",
    }


def _cd2s_unit_to_mm(sid):
    with _state_lock:
        p = STATE[sid]["params"].get("16512/3")
    unit = None
    if p and p.get("raw") is not None:
        unit = p.get("raw")
    if unit in (1010, 1011, 1012):   # m
        return 1000.0
    if unit == 1013:                 # mm
        return 1.0
    if unit == 1014:                 # µm
        return 0.001
    if unit == 1000:
        return 1000.0
    return 1000.0


_CD2S_SPECIAL = {
    2147483644: "No measurement data",
    -2147483640: "Out of range (−)",
    2147483640: "Out of range (+)",
}


def _decode_pdin_cd2s(regs, unit_to_mm):
    w0, w1, w2 = regs[0], regs[1], regs[2]
    status = w0 & 0xFF
    scale = (w0 >> 8) & 0xFF
    if scale & 0x80:
        scale -= 256
    raw = (w2 << 16) | w1
    if raw & 0x80000000:
        raw -= 0x100000000
    if raw in _CD2S_SPECIAL:
        mm = None
        text = _CD2S_SPECIAL[raw]
    else:
        try:
            mm = raw * (10 ** scale) * unit_to_mm
            mm = round(mm, 3)
            text = "%.3f mm" % mm
        except (OverflowError, ValueError):
            mm = None
            text = "—"
    out = {
        "pd": (w2 << 32) | (w1 << 16) | w0,
        "measurement_raw": raw, "measurement_mm": mm, "measurement_text": text,
        "scale": scale,
        "ssc1": bool(status & 0x01),
        "ssc2": bool(status & 0x02),
        "laser": None,
    }
    warnings = []
    for bit, field, label in _WARN_BITS:
        val = bool(status & bit)
        out[field] = val
        if val:
            warnings.append(label)
    out["device_status_code"] = 0 if not warnings else 3
    out["device_status_text"] = "Device is OK" if not warnings else ", ".join(warnings)
    return out


_SA_SECONDARY_LABELS = {
    0: "Peak Hold (°C)",
    1: "Valley Hold (°C)",
    2: "Ambient Temperature (°C)",
    3: "Peak Hold (°F)",
    4: "Valley Hold (°F)",
    5: "Ambient Temperature (°F)",
}


def _decode_pdin_sa(regs, selection):
    pd = (regs[1] << 16) | regs[0]
    raw_temp = (pd >> 16) & 0xFFFF
    if raw_temp & 0x8000:
        raw_temp -= 0x10000
    temp = round(raw_temp * 0.1, 1)
    unit = "°F" if selection in (3, 4, 5) else "°C"
    raw2 = (pd >> 1) & 0x7FFF
    if raw2 & 0x4000:
        raw2 -= 0x8000
    sec = round(raw2 * 0.1, 1)
    output_state = bool(pd & 1)
    return {
        "pd": pd,
        "measurement_raw": raw_temp,
        "measurement_mm": temp,
        "measurement_text": "%.1f %s" % (temp, unit),
        "measurement_unit": unit,
        "secondary_raw": raw2,
        "secondary_value": sec,
        "secondary_text": "%.1f %s" % (sec, unit),
        "secondary_label": _SA_SECONDARY_LABELS.get(selection, "Secondary"),
        "output_state": output_state,
        "scale": 0.1,
        "ssc1": None, "ssc2": None, "laser": None,
        "device_status_code": 0,
        "device_status_text": "Measured temperature",
    }


def _word_string(regs):
    b = bytearray()
    for v in regs:
        b.append(v & 0xFF)
        b.append((v >> 8) & 0xFF)
    return b.split(b"\x00")[0].decode("utf-8", "replace").strip()


def read_live(sid):
    cfg = SENSOR_DEFS[sid]
    channel = channel_for(sid)
    pdin_base = 90 + 16 * channel
    kind = cfg["kind"]
    with _io_lock:
        status = read_regs(71, 5)
        pdin = read_regs(pdin_base, 3 if kind == "cd2s" else 2)
    try:
        with _io_lock:
            model = _word_string(read_regs(DEVICE_MODEL_BASE + channel * DEVICE_MODEL_WORDS, 16))
    except Exception:
        model = ""
    present = bool(model)
    if present:
        if kind == "cd2s":
            live = _decode_pdin_cd2s(pdin, _cd2s_unit_to_mm(sid))
        elif kind == "sa80":
            selection = 0
            with _state_lock:
                sp = STATE[sid]["params"].get("192/0")
            if isinstance(sp, dict) and isinstance(sp.get("raw"), int):
                selection = sp["raw"]
            live = _decode_pdin_sa(pdin, selection)
        else:
            live = _decode_pdin_za(pdin)
        live["channel_devices"] = []
    else:
        if kind == "cd2s":
            live = {"pd": 0, "measurement_raw": None, "measurement_mm": None,
                    "measurement_unit": None,
                    "scale": None, "ssc1": None, "ssc2": None, "laser": None,
                    "device_status_code": None, "device_status_text": None,
                    "peak_error": None, "signal_level_warning": None,
                    "peak_height_warning": None, "peak_shape_warning": None,
                    "interference_warning": None, "exposure_time_warning": None}
        elif kind == "sa80":
            live = {"pd": 0, "measurement_raw": None, "measurement_mm": None,
                    "measurement_unit": None,
                    "secondary_raw": None, "secondary_value": None,
                    "secondary_text": None, "secondary_label": None,
                    "output_state": None,
                    "scale": None, "ssc1": None, "ssc2": None, "laser": None,
                    "device_status_code": None, "device_status_text": None}
        else:
            live = {"pd": 0, "measurement_raw": None, "measurement_mm": None,
                    "measurement_unit": None,
                    "scale": None, "ssc1": None, "ssc2": None, "laser": None,
                    "device_status_code": None, "device_status_text": None}
        live["measurement_text"] = "No IO-Link sensor on channel %d" % channel
        live["channel_devices"] = []
    sw = status[0]
    live.update({
        "ok": True, "ts": time.time(), "error": None,
        "sensor_present": present, "device_model": model,
        "status_word": sw,
        "error_flag": bool(sw & 0x8000),
        "event_flag": bool(sw & 0x0080),
        "io_power": bool(sw & 0x0040),
        "overcurrent": bool(sw & 0x0020),
        "master_error_code": status[2], "master_error_index": status[3], "master_error_sub": status[4] & 0xFF,
        "port_pdin": pdin,
    })
    return live


def read_identity(sid):
    channel = channel_for(sid)
    vals = {}
    for idx, field in IDENTITY_ITEMS:
        try:
            vals[field] = isdu_read(channel, idx).split(b"\x00")[0].decode("utf-8", "replace").strip()
        except Exception:
            vals[field] = None
        time.sleep(0.08)
    return vals


def read_param(sid, it):
    channel = channel_for(sid)
    raw = isdu_read(channel, it["index"], it["sub"])
    dec = decode_value(it, raw)
    dec["ts"] = time.time()
    dec["error"] = None
    return dec


def read_param_group(sid, it):
    """Read one normal parameter, or a whole bit-field record at subindex 0."""
    group = RECORD_GROUPS.get(sid, {}).get(it["key"])
    if not group:
        return {it["key"]: read_param(sid, it)}
    channel = channel_for(sid)
    raw = isdu_read(channel, it["index"], 0)
    total_bits = it.get("record_bit_length") or (len(raw) * 8)
    nbytes = max(1, (total_bits + 7) // 8)
    val = int.from_bytes(raw[:nbytes].ljust(nbytes, b"\x00"), "little", signed=False)
    now = time.time()
    out = {}
    for subit in group:
        bits = subit.get("field_bits") or 1
        off = subit.get("bit_offset") or 0
        field_val = (val >> off) & ((1 << bits) - 1)
        kind = subit["kind"]
        if kind == "bool":
            field_raw = bytes([1 if field_val else 0])
        else:
            n = max(1, (bits + 7) // 8)
            field_raw = int(field_val).to_bytes(n, "little", signed=(kind == "int"))
        dec = decode_value(subit, field_raw)
        dec["ts"] = now
        dec["error"] = None
        out[subit["key"]] = dec
    return out


def _store_param(sid, key, entry):
    with _state_lock:
        STATE[sid]["params"][key] = entry


POLL_PERIOD = 0.85          # seconds per poll cycle (keeps the master happy)
ISDU_PER_CYCLE = 1          # gentle: one ISDU parameter per cycle


def poller():
    while True:
        cycle_start = time.time()
        sid = ACTIVE["sensor"]
        st = STATE[sid]
        if REFRESH_FLAGS[sid].is_set():
            REFRESH_FLAGS[sid].clear()
            with _state_lock:
                st["queue"] = list(st["readable"])
                st["pass_started"] = cycle_start
                st["pass_done"] = 0
                st["pass_total"] = len(st["readable"])
        # --- fast live block (status + process data)
        try:
            live = read_live(sid)
            if not st["identity_done"]:
                try:
                    live.update(read_identity(sid))
                    st["identity_done"] = bool(live.get("serial"))
                except Exception:
                    pass
            with _state_lock:
                st["live"].update(live)
        except Exception as exc:
            with _state_lock:
                st["live"].update({"ok": False, "error": str(exc), "ts": time.time()})

        # --- one ISDU parameter per cycle
        for _ in range(ISDU_PER_CYCLE):
            if not st["queue"]:
                with _state_lock:
                    st["last_full_refresh"] = time.time()
                    st["pass_started"] = time.time()
                    st["pass_done"] = 0
                st["queue"] = list(st["readable"])
            it = st["queue"].pop(0)
            try:
                entries = read_param_group(sid, it)
                for key, entry in entries.items():
                    _store_param(sid, key, entry)
            except Exception as exc:
                entry = {"raw": None, "value": None, "text": None,
                         "ts": time.time(), "error": str(exc)}
                for subit in (RECORD_GROUPS.get(sid, {}).get(it["key"]) or [it]):
                    _store_param(sid, subit["key"], dict(entry))
            with _state_lock:
                st["pass_done"] = st["pass_total"] - len(st["queue"])
        elapsed = time.time() - cycle_start
        if elapsed < POLL_PERIOD:
            time.sleep(POLL_PERIOD - elapsed)


def snapshot(sid):
    st = STATE[sid]
    with _state_lock:
        live = dict(st["live"])
        params = {k: dict(v) for k, v in st["params"].items()}
        meta = {
            "sensor": sid,
            "name": SENSOR_DEFS[sid]["name"],
            "channel": SENSOR_DEFS[sid]["channel"],
            "kind": SENSOR_DEFS[sid]["kind"],
            "last_full_refresh": st["last_full_refresh"],
            "pass_started": st["pass_started"],
            "pass_total": st["pass_total"],
            "pass_done": st["pass_done"],
            "master": {"host": MASTER_HOST, "port": MASTER_PORT, "unit": 1, "port_no": SENSOR_DEFS[sid]["channel"]},
            "server_time": time.time(),
        }
    return {"live": live, "params": params, "meta": meta,
            "server_time": time.time()}


def clear_master_error():
    """Clear the master's latest error via holding register 00088 bit 2."""
    with _io_lock:
        reg88_before = read_regs(88, 1)[0]
        write_regs(88, [0x0004])
        time.sleep(0.35)
        reg88_mid = read_regs(88, 1)[0]
        mid = read_regs(71, 5)
        write_regs(88, [0])
        time.sleep(0.30)
        reg88_after = read_regs(88, 1)[0]
        return read_regs(71, 5), {
            "reg88_before": reg88_before, "reg88_mid": reg88_mid,
            "reg88_after": reg88_after, "mid_status_word": mid[0],
            "mid_error_code": mid[2],
        }


# --------------------------------------------------------------------------
# HTTP API
# --------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "OptexSensorDashboard/1.0"

    def _send(self, code, body, ctype):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, name, ctype):
        path = os.path.join(HERE, name)
        if not os.path.isfile(path):
            return self._send(404, {"error": "not found"}, "application/json")
        with open(path, "rb") as fh:
            self._send(200, fh.read(), ctype)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        qs = {}
        for part in query.split("&"):
            if "=" in part:
                k, v = part.split("=", 1)
                qs[k] = v
        sid = qs.get("sensor") or ACTIVE["sensor"]
        if path == "/":
            return self._file("index.html", "text/html; charset=utf-8")
        if path == "/style.css":
            return self._file("style.css", "text/css; charset=utf-8")
        if path == "/app.js":
            return self._file("app.js", "application/javascript; charset=utf-8")
        if path == "/manual-photo.jpeg":
            return self._file("manual_photo.jpeg", "image/jpeg")
        if path == "/api/sensors":
            out = []
            for s in SENSOR_ORDER:
                d = SENSOR_DEFS[s]
                cat = d["catalog_data"]
                out.append({
                    "id": s, "name": d["name"], "short": d["short"],
                    "channel": d["channel"], "kind": d["kind"],
                    "product": cat["device"]["product"],
                    "product_id": cat["device"]["product_id"],
                    "description": cat["device"].get("description", ""),
                })
            return self._send(200, out, "application/json")
        if path == "/api/state":
            if sid not in STATE:
                return self._send(404, {"error": "unknown sensor"}, "application/json")
            return self._send(200, snapshot(sid), "application/json")
        if path == "/api/catalog":
            if sid not in CATALOGS:
                return self._send(404, {"error": "unknown sensor"}, "application/json")
            return self._send(200, CATALOGS[sid], "application/json")
        return self._send(404, {"error": "not found"}, "application/json")

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        raw = self.rfile.read(n) if n else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except Exception:
            body = {}

        if path == "/api/select":
            sid = body.get("sensor")
            if sid not in SENSOR_DEFS:
                return self._send(404, {"ok": False, "error": "unknown sensor"}, "application/json")
            ACTIVE["sensor"] = sid
            return self._send(200, {"ok": True, "sensor": sid}, "application/json")

        if path == "/api/clear-master-error":
            try:
                status, diag = clear_master_error()
            except Exception as exc:
                return self._send(502, {"ok": False, "error": str(exc)}, "application/json")
            return self._send(200, {
                "ok": True, "status_word": status[0],
                "error_flag": bool(status[0] & 0x8000),
                "master_error_code": status[2],
                "diagnostics": diag,
            }, "application/json")

        if path == "/api/refresh":
            sid = body.get("sensor") or ACTIVE["sensor"]
            if sid not in REFRESH_FLAGS:
                return self._send(404, {"ok": False, "error": "unknown sensor"}, "application/json")
            ACTIVE["sensor"] = sid
            REFRESH_FLAGS[sid].set()
            return self._send(200, {"ok": True}, "application/json")

        if path == "/api/write":
            sid = body.get("sensor") or ACTIVE["sensor"]
            if sid not in SENSOR_DEFS:
                return self._send(404, {"ok": False, "error": "unknown sensor"}, "application/json")
            try:
                index = int(body["index"])
                sub = int(body.get("sub", 0))
                value = body.get("value")
            except Exception:
                return self._send(400, {"ok": False, "error": "invalid request"}, "application/json")
            it = ITEM_BY_KEY[sid].get((index, sub))
            if it is None:
                return self._send(404, {"ok": False, "error": "unknown parameter"}, "application/json")
            if it["access"] not in ("rw", "wo"):
                return self._send(403, {"ok": False, "error": "parameter is read-only"}, "application/json")
            try:
                payload = encode_value(it, value)
            except SensorError as exc:
                return self._send(400, {"ok": False, "error": str(exc)}, "application/json")
            want = decode_value(it, payload)
            try:
                channel = channel_for(sid)
            except Exception as exc:
                return self._send(502, {"ok": False, "error": str(exc)}, "application/json")

            # Write-only commands (e.g. IO-Link System Command index 2) cannot be
            # read back; send them once and report the master/ISDU result.
            if it["access"] == "wo":
                try:
                    result, err, flag = isdu_write(channel, index, sub, payload)
                except Exception as exc:
                    return self._send(502, {"ok": False, "error": str(exc)}, "application/json")
                if err:
                    msg = "master returned ISDU error 0x%04X (%s)" % (
                        err, ISDU_ERRORS.get(err & 0xFF, "unknown"))
                    return self._send(502, {
                        "ok": False, "error": msg, "isdu_result": result, "isdu_error": err,
                        "isdu_error_text": ISDU_ERRORS.get(err & 0xFF, "unknown"),
                        "flag": flag, "applied": False,
                    }, "application/json")
                return self._send(200, {
                    "ok": True, "isdu_result": result, "isdu_error": 0,
                    "applied": True, "readback": None,
                    "message": "command sent",
                }, "application/json")

            # Hold the I/O lock across write + verify and poll the read-back
            # until it matches or times out.
            with _io_lock:
                ACTIVE["sensor"] = sid
                result = err = flag = None
                dec = None
                last_exc = None
                match = False
                for attempt in range(3):
                    try:
                        result, err, flag = isdu_write(channel, index, sub, payload)
                    except Exception as exc:
                        return self._send(502, {"ok": False, "error": str(exc)}, "application/json")
                    if err:
                        break
                    time.sleep(0.10)
                    deadline = time.time() + 0.8
                    while True:
                        try:
                            cand = read_param(sid, it)
                            dec = cand
                            last_exc = None
                        except Exception as exc:
                            last_exc = exc
                        if dec and dec.get("raw") == want.get("raw") and dec.get("text") == want.get("text"):
                            match = True
                            break
                        if time.time() >= deadline:
                            break
                        time.sleep(0.08)
                    if match:
                        break
                    time.sleep(0.15)
                if dec is None:
                    try:
                        dec = read_param(sid, it)
                    except Exception as exc:
                        last_exc = exc
                if dec is None:
                    dec = {"raw": None, "value": None, "text": None,
                           "ts": time.time(), "error": str(last_exc)}
            _store_param(sid, it["key"], dec)
            applied = dec.get("raw") == want.get("raw") and dec.get("text") == want.get("text")
            if err:
                msg = "master returned ISDU error 0x%04X (%s)" % (
                    err, ISDU_ERRORS.get(err & 0xFF, "unknown"))
                return self._send(502, {
                    "ok": False, "error": msg, "isdu_result": result, "isdu_error": err,
                    "isdu_error_text": ISDU_ERRORS.get(err & 0xFF, "unknown"),
                    "flag": flag, "readback": dec, "applied": applied,
                }, "application/json")
            return self._send(200, {
                "ok": bool(applied), "isdu_result": result, "isdu_error": 0,
                "applied": applied, "readback": dec,
                "message": "written and verified" if applied else "write sent, but read-back value differs",
            }, "application/json")
        return self._send(404, {"error": "not found"}, "application/json")

    def log_message(self, *a):
        pass


def main():
    threading.Thread(target=poller, daemon=True).start()
    server = ThreadingHTTPServer((HTTP_HOST, HTTP_PORT), Handler)
    print("OPTEX sensor dashboard: http://%s:%d/  (master %s:%d, ZA-BL150 ch %s, CD2S-50 ch %s, SA-80T-4IO ch %s)"
          % (HTTP_HOST, HTTP_PORT, MASTER_HOST, MASTER_PORT,
             SENSOR_DEFS["za_bl150"]["channel"] if SENSOR_DEFS["za_bl150"]["channel"] is not None else "auto",
             SENSOR_DEFS["cd2s50"]["channel"] if SENSOR_DEFS["cd2s50"]["channel"] is not None else "auto",
             SENSOR_DEFS["sa80t4io"]["channel"] if SENSOR_DEFS["sa80t4io"]["channel"] is not None else "auto"))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
