#!/usr/bin/env python3
"""OPTEX ZA-BL150 (product 20722) local web dashboard.

Reads the IO-Link sensor through an OPTEX UR-ES16DT master (Modbus/TCP, port 502)
and serves a small white / navy-blue web page on http://127.0.0.1:8795/.

  * live process data (measurement value, switching signals, laser/device status)
  * every parameter from the sensor IODD, marked read-only or writable
  * input controls for writable parameters (ISDU write via the master LB000 library)
  * manual reference page (photo of the ZA-BL150 setting-menu pages)

Standard library only. Environment overrides:
  ZA_MASTER_HOST (default 192.168.1.13)   ZA_MASTER_PORT (502)
  ZA_PORT_NO     (auto-detected; fallback 15)  ZA_HTTP_HOST   (127.0.0.1)
  ZA_HTTP_PORT   (8795)
"""
import json
import os
import socket
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
MASTER_HOST = os.environ.get("ZA_MASTER_HOST", "192.168.1.13")
MASTER_PORT = int(os.environ.get("ZA_MASTER_PORT", "502"))
PORT_NO = int(os.environ.get("ZA_PORT_NO", "15"))
HTTP_HOST = os.environ.get("ZA_HTTP_HOST", "127.0.0.1")
HTTP_PORT = int(os.environ.get("ZA_HTTP_PORT", "8795"))

PDIN_BASE = 90 + 16 * PORT_NO
ISDU_TARGET = 0x0001          # LB000 (ISDU access library, channel group)
REG_CTL_TARGET = 603
REG_TRIGGER = 611
REG_RESULT = 613              # 2 = read done, 4 = write done / error
REG_ERROR = 614
REG_FLAG = 617
AREA_BASE = 700               # 24 registers: 700..723
AREA_LEN = 24

_tid = 0
_io_lock = threading.RLock()  # serialises every Modbus / ISDU transaction
_state_lock = threading.Lock()
REFRESH_FLAG = threading.Event()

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
    """Little-endian ISDU payload -> LB000 data registers.

    Empirically the UR-ES16DT LB000 write area takes 16-bit words in reverse
    data order, each word big-endian, e.g.:
      int16 raw 5 (05 00)        -> [0x0500]
      int32 raw 1 (01 00 00 00)  -> [0x0000, 0x0100]
      uint8 raw 1 (01)           -> [0x0001]
    """
    if len(data) % 2:
        data = b"\x00" + data          # left-pad odd payloads (uint8)
    words = [(data[i] << 8) | data[i + 1] for i in range(0, len(data) - 1, 2)]
    words.reverse()
    return words


# --------------------------------------------------------------------------
# ISDU access library LB000
#   area 700..723:  [channel, index, sub, len, flag, 0, 0, 0, data words...]
#   Trigger reg 611: 1 = read, 2 = write.  Reg 603 = 1 selects LB000.
#   Result: 613 = 2 (done), 614 = ISDU error code, 617 = flag.
# --------------------------------------------------------------------------
def _run_area(area_regs, trigger=1):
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


def isdu_read(index, sub=0):
    last_exc = None
    for attempt in (0, 1):
        with _io_lock:
            try:
                result, err, _flag, data = _run_area([PORT_NO, index, sub, 0, 0, 0, 0, 0])
            except SensorError as exc:
                last_exc = exc
                time.sleep(0.15)
                continue
        if err:
            raise SensorError("ISDU read error 0x%04X (%s)" % (err, ISDU_ERRORS.get(err & 0xFF, "unknown")))
        return data
    raise last_exc


def isdu_write(index, sub, data):
    if len(data) > 32:
        raise SensorError("ISDU payload too long (%d bytes)" % len(data))
    regs = [PORT_NO, index, sub, len(data), 0, 0, 0, 0] + _encode_words(data)
    with _io_lock:
        result, err, flag, _echo = _run_area(regs, 2)
    return result, err, flag


# --------------------------------------------------------------------------
# Catalog + value conversion
# --------------------------------------------------------------------------
with open(os.path.join(HERE, "catalog.json"), encoding="utf-8") as _fh:
    CATALOG = json.load(_fh)

ITEMS = CATALOG["items"]
ITEM_BY_KEY = {(it["index"], it["sub"]): it for it in ITEMS}

# Manual-derived default values for parameters whose IODD omits them.
DEFAULT_OVERRIDE = {
    (160, 0): "5000", (161, 0): "0", (162, 0): "5000", (163, 0): "0",
    (192, 4): "0", (193, 0): "0", (194, 0): "0",
}
# Presentation fixes for items where the IODD has no RecordItemRef display hint.
DISPLAY_OVERRIDE = {
    (65, 0): {"gradient": 0.1, "unit": "mm"},
    (180, 3): {"gradient": 0.1, "unit": "mm"},
    (160, 0): {"unit": "days"}, (161, 0): {"unit": "days"},
    (162, 0): {"unit": "days"}, (163, 0): {"unit": "days"},
}
for _it in ITEMS:
    key = (_it["index"], _it["sub"])
    _it["default"] = DEFAULT_OVERRIDE.get(key, _it["default"])
    if key in DISPLAY_OVERRIDE:
        _it.update(DISPLAY_OVERRIDE[key])


def key_of(it):
    return "%d/%d" % (it["index"], it["sub"])


for _it in ITEMS:
    _it["key"] = key_of(_it)


def _scale(it):
    g = it.get("gradient") or 0
    return g if g not in (0, 1) else 1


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
    n = max(1, ((it.get("bits") or 8) + 7) // 8)
    if kind == "bool":
        num = 1 if (raw and raw[0]) else 0
    else:
        num = int.from_bytes(raw[:n].ljust(n, b"\x00"), "little", signed=(kind == "int"))
    sc = _scale(it)
    eng = num * sc
    unit = it.get("unit") or ""
    if sc == 0.1:
        text = "%.1f" % eng
    elif sc == 0.01:
        text = "%.2f" % eng
    elif sc == 0.001:
        text = "%.3f" % eng
    else:
        text = "%g" % eng
    text += (" " + unit) if unit else ""
    # Prefer the named enum option when there is one. Items with an explicit
    # numeric range are edited as numbers; a stray placeholder option (e.g.
    # Hysteresis carries a single "0" option) must not override the value.
    rng = it.get("range") or {}
    has_numeric_range = ("min" in rng) or ("max" in rng)
    if not has_numeric_range:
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
    raise SensorError("unsupported parameter type")


# --------------------------------------------------------------------------
# Shared state + background poller
# --------------------------------------------------------------------------
STATE = {
    "live": {
        "ok": False, "ts": 0, "error": None,
        "pid": None, "serial": None, "firmware": None, "hardware": None,
        "vendor": None, "product": None, "product_text": None,
        "measurement_raw": None, "measurement_mm": None, "measurement_text": "—",
        "scale": None, "ssc1": None, "ssc2": None, "laser": None,
        "device_status_code": None, "device_status_text": None,
        "status_word": None, "error_flag": None, "event_flag": None,
        "io_power": None, "overcurrent": None,
        "master_error_code": None, "master_error_index": None, "master_error_sub": None,
        "port_pdin": None,
        "sensor_present": None, "device_model": None, "channel_devices": [],
    },
    "params": {},          # key -> {"raw", "value", "text", "ts", "error"}
    "last_full_refresh": 0,
    "pass_started": 0,
    "pass_total": len([it for it in ITEMS if it["access"] != "wo"]),
    "pass_done": 0,
    "master": {"host": MASTER_HOST, "port": MASTER_PORT, "unit": 1, "port_no": PORT_NO},
}

IDENTITY_ITEMS = [
    (0x10, "vendor"), (0x12, "product"), (0x14, "product_text"),
    (0x15, "serial"), (0x16, "hardware"), (0x17, "firmware"),
]


def _decode_pdin(regs):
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


DEVICE_MODEL_BASE = 7544   # holding register: connected-device model name, 32 words/channel
DEVICE_MODEL_WORDS = 32
_CHANNEL_SCAN_TS = 0.0
_CHANNEL_SCAN = []


def _word_string(regs):
    b = bytearray()
    for v in regs:
        b.append(v & 0xFF)
        b.append((v >> 8) & 0xFF)
    return b.split(b"\x00")[0].decode("utf-8", "replace").strip()


def connected_devices():
    """[{channel, model}] for every master channel that reports a device (cached 30 s)."""
    global _CHANNEL_SCAN_TS, _CHANNEL_SCAN
    if time.time() - _CHANNEL_SCAN_TS < 30:
        return _CHANNEL_SCAN
    out = []
    for ch in range(16):
        try:
            model = _word_string(read_regs(DEVICE_MODEL_BASE + ch * DEVICE_MODEL_WORDS, 16))
        except Exception:
            model = ""
        if model:
            out.append({"channel": ch, "model": model})
    _CHANNEL_SCAN_TS = time.time()
    _CHANNEL_SCAN = out
    return out


def read_live():
    with _io_lock:
        status = read_regs(71, 5)
        pdin = read_regs(PDIN_BASE, 2)
    try:
        with _io_lock:
            model = _word_string(read_regs(DEVICE_MODEL_BASE + PORT_NO * DEVICE_MODEL_WORDS, 16))
    except Exception:
        model = ""
    present = bool(model)
    if present:
        live = _decode_pdin(pdin)
        live["channel_devices"] = []
    else:
        live = {"pd": 0, "measurement_raw": None, "measurement_mm": None,
                "measurement_text": "No IO-Link sensor on channel %d" % PORT_NO,
                "scale": None, "ssc1": None, "ssc2": None, "laser": None,
                "device_status_code": None, "device_status_text": None}
        try:
            live["channel_devices"] = connected_devices()
        except Exception:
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


def _identity_available():
    with _state_lock:
        return bool(STATE["live"].get("serial"))


def read_identity():
    vals = {}
    for idx, field in IDENTITY_ITEMS:
        try:
            vals[field] = isdu_read(idx).split(b"\x00")[0].decode("utf-8", "replace").strip()
        except Exception:
            vals[field] = None
        time.sleep(0.08)
    return vals


def read_param(it):
    raw = isdu_read(it["index"], it["sub"])
    dec = decode_value(it, raw)
    dec["ts"] = time.time()
    dec["error"] = None
    return dec


def _store_param(key, entry):
    with _state_lock:
        STATE["params"][key] = entry


POLL_PERIOD = 0.85          # seconds per poll cycle (keeps the master happy)
ISDU_PER_CYCLE = 1          # gentle: one ISDU parameter per cycle (~1.2 reads/s)


def poller():
    readable = [it for it in ITEMS if it["access"] != "wo"]
    queue = list(readable)
    identity_done = False
    with _state_lock:
        STATE["pass_started"] = time.time()
    while True:
        cycle_start = time.time()
        if REFRESH_FLAG.is_set():
            REFRESH_FLAG.clear()
            queue = list(readable)
            with _state_lock:
                STATE["pass_started"] = cycle_start
                STATE["pass_done"] = 0
        # --- fast live block (status + process data)
        try:
            live = read_live()
            if not identity_done:
                try:
                    live.update(read_identity())
                    identity_done = bool(live.get("serial"))
                except Exception:
                    pass
            with _state_lock:
                STATE["live"].update(live)
        except Exception as exc:
            with _state_lock:
                STATE["live"].update({"ok": False, "error": str(exc), "ts": time.time()})

        # --- one ISDU parameter per cycle so live readings stay fresh and the
        #     master is never hammered (it resets connections under heavy load)
        for _ in range(ISDU_PER_CYCLE):
            if not queue:
                with _state_lock:
                    STATE["last_full_refresh"] = time.time()
                    STATE["pass_started"] = time.time()
                    STATE["pass_done"] = 0
                queue = list(readable)
            it = queue.pop(0)
            try:
                entry = read_param(it)
            except Exception as exc:
                entry = {"raw": None, "value": None, "text": None,
                         "ts": time.time(), "error": str(exc)}
            _store_param(it["key"], entry)
            with _state_lock:
                STATE["pass_done"] = STATE["pass_total"] - len(queue)
        elapsed = time.time() - cycle_start
        if elapsed < POLL_PERIOD:
            time.sleep(POLL_PERIOD - elapsed)


def snapshot():
    with _state_lock:
        live = dict(STATE["live"])
        params = {k: dict(v) for k, v in STATE["params"].items()}
        meta = {
            "last_full_refresh": STATE["last_full_refresh"],
            "pass_started": STATE["pass_started"],
            "pass_total": STATE["pass_total"],
            "pass_done": STATE["pass_done"],
            "master": dict(STATE["master"]),
            "server_time": time.time(),
        }
    return {"live": live, "params": params, "meta": meta,
            "server_time": time.time()}


# --------------------------------------------------------------------------
# HTTP API
# --------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "ZABL150Dashboard/1.0"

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
        path = self.path.split("?", 1)[0]
        if path == "/":
            return self._file("index.html", "text/html; charset=utf-8")
        if path == "/style.css":
            return self._file("style.css", "text/css; charset=utf-8")
        if path == "/app.js":
            return self._file("app.js", "application/javascript; charset=utf-8")
        if path == "/manual-photo.jpeg":
            return self._file("manual_photo.jpeg", "image/jpeg")
        if path == "/api/state":
            return self._send(200, snapshot(), "application/json")
        if path == "/api/catalog":
            return self._send(200, CATALOG, "application/json")
        return self._send(404, {"error": "not found"}, "application/json")

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        raw = self.rfile.read(n) if n else b"{}"
        if path == "/api/write":
            try:
                body = json.loads(raw or b"{}")
                index = int(body["index"])
                sub = int(body.get("sub", 0))
                value = body.get("value")
            except Exception:
                return self._send(400, {"ok": False, "error": "invalid request"}, "application/json")
            it = ITEM_BY_KEY.get((index, sub))
            if it is None:
                return self._send(404, {"ok": False, "error": "unknown parameter"}, "application/json")
            if it["access"] not in ("rw", "wo"):
                return self._send(403, {"ok": False, "error": "parameter is read-only"}, "application/json")
            try:
                payload = encode_value(it, value)
            except SensorError as exc:
                return self._send(400, {"ok": False, "error": str(exc)}, "application/json")
            want = decode_value(it, payload)
            # Write-only commands (e.g. IO-Link System Command index 2) cannot be
            # read back; send them once and report the master/ISDU result.
            if it["access"] == "wo":
                try:
                    result, err, flag = isdu_write(index, sub, payload)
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
            # The sensor applies an ISDU write asynchronously: an immediate
            # read-back can still return the old value (or a transient value
            # from the master's shared ISDU buffer).  Hold the I/O lock across
            # write + verify and poll the read-back until it matches or times out.
            with _io_lock:
                result = err = flag = None
                dec = None
                last_exc = None
                match = False
                for attempt in range(3):
                    try:
                        result, err, flag = isdu_write(index, sub, payload)
                    except Exception as exc:
                        return self._send(502, {"ok": False, "error": str(exc)}, "application/json")
                    if err:
                        break
                    time.sleep(0.30)
                    deadline = time.time() + 2.5
                    while True:
                        try:
                            cand = read_param(it)
                            dec = cand
                            last_exc = None
                        except Exception as exc:
                            last_exc = exc
                        if dec and dec.get("raw") == want.get("raw") and dec.get("text") == want.get("text"):
                            match = True
                            break
                        if time.time() >= deadline:
                            break
                        time.sleep(0.25)
                    if match:
                        break
                    # Sensor occasionally drops a write when writes are rapid;
                    # send it again after a short pause.
                    time.sleep(0.30)
                if dec is None:
                    try:
                        dec = read_param(it)
                    except Exception as exc:
                        last_exc = exc
                if dec is None:
                    dec = {"raw": None, "value": None, "text": None,
                           "ts": time.time(), "error": str(last_exc)}
            _store_param(it["key"], dec)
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
        if path == "/api/refresh":
            _force_refresh()
            return self._send(200, {"ok": True}, "application/json")
        return self._send(404, {"error": "not found"}, "application/json")

    def log_message(self, *a):
        pass


def _force_refresh():
    REFRESH_FLAG.set()


def _detect_sensor_channel():
    """Return the master channel whose connected-device model is the ZA-BL150."""
    try:
        for ch in range(16):
            try:
                model = _word_string(read_regs(DEVICE_MODEL_BASE + ch * DEVICE_MODEL_WORDS, 16))
            except Exception:
                model = ""
            if "ZA-BL150" in model.upper():
                return ch
    except Exception:
        pass
    return None


def main():
    global PORT_NO, PDIN_BASE
    if not os.environ.get("ZA_PORT_NO"):
        detected = _detect_sensor_channel()
        if detected is not None:
            PORT_NO = detected
            PDIN_BASE = 90 + 16 * PORT_NO
            STATE["master"]["port_no"] = PORT_NO
    threading.Thread(target=poller, daemon=True).start()
    server = ThreadingHTTPServer((HTTP_HOST, HTTP_PORT), Handler)
    print("OPTEX ZA-BL150 dashboard: http://%s:%d/  (master %s:%d, port %d)"
          % (HTTP_HOST, HTTP_PORT, MASTER_HOST, MASTER_PORT, PORT_NO))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
