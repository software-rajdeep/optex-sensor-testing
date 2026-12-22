#!/usr/bin/env python3
"""Read OPTEX FA ZA-BL150 IO-Link parameters through an OPTEX UR-ES16DT master.

Transport: Modbus/UDP port 502 (also works over TCP), unit 1, using the
master's LB000 ISDU Access Library registers.  Reads only: the only writes
are to the master's access-library trigger registers 700/603/611.

Usage: python3 za_bl150_read.py [master_ip]
"""
import socket, struct, time, sys, os
import xml.etree.ElementTree as ET

HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.1.13"
PORT = 502
UNIT = 1
IODD = os.environ.get("ZA_BL150_IODD", "/home/linux/za_bl150_iodd.xml")

strip = lambda t: t.split("}", 1)[-1]
XSI = "{http://www.w3.org/2001/XMLSchema-instance}type"

# ---------------- Modbus over UDP ----------------
_tid = 0

def _frame(pdu):
    global _tid
    _tid = (_tid + 1) & 0xFFFF
    return struct.pack(">HHHB", _tid, 0, len(pdu) + 1, UNIT) + pdu

def _udp(pdu, timeout=1.5):
    f = _frame(pdu)
    tid = struct.unpack(">H", f[:2])[0]
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(f, (HOST, PORT))
        for _ in range(8):
            data, _ = s.recvfrom(1024)
            if struct.unpack(">H", data[:2])[0] == tid:
                return data
        raise IOError("transaction id mismatch")
    finally:
        s.close()

def _parse(data):
    _t, _p, ln, _u = struct.unpack(">HHHB", data[:7])
    body = data[7:7 + ln - 1]
    if body[0] & 0x80:
        raise IOError("modbus exception %d" % body[1])
    return body

def read_regs(addr, count):
    body = _parse(_udp(struct.pack(">BHH", 3, addr, count)))
    n = body[1]
    return list(struct.unpack(">" + "H" * (n // 2), body[2:2 + n]))

def write_regs(addr, vals):
    vals = [v & 0xFFFF for v in vals]
    pdu = struct.pack(">BHHB", 16, addr, len(vals), len(vals) * 2) + \
          b"".join(struct.pack(">H", v) for v in vals)
    return _parse(_udp(pdu))

def _unswap(data):
    b = bytearray(data)
    for i in range(0, len(b) - 1, 2):
        b[i], b[i + 1] = b[i + 1], b[i]
    return bytes(b)

def read_isdu(index, sub=0):
    write_regs(700, [0, index, sub, 0, 0])
    write_regs(603, [0x0001])      # LB000 execution target
    write_regs(611, [0x0000])
    write_regs(611, [0x0001])
    t0 = time.time()
    while time.time() - t0 < 2.5:
        if read_regs(612, 1)[0] == 1:
            break
        time.sleep(0.03)
    else:
        raise IOError("ISDU timeout")
    err = read_regs(614, 1)[0]
    area = read_regs(700, 24)      # 700..723; data starts at 708
    try:
        write_regs(611, [0])
    except Exception:
        pass
    if err:
        raise IOError("ISDU error 0x%04X" % err)
    length = area[3]
    raw = b"".join(struct.pack(">H", v) for v in area[8:])[:length]
    return _unswap(raw)

# ---------------- IODD parsing ----------------
root = ET.parse(IODD).getroot()
alltag = lambda tag: [e for e in root.iter() if strip(e.tag) == tag]
def child(e, tag):
    for c in e:
        if strip(c.tag) == tag: return c
    return None
def kids(e, tag): return [c for c in e if strip(c.tag) == tag]

texts = {}
for pl in alltag("PrimaryLanguage"):
    for e in pl:
        if strip(e.tag) == "Text" and "id" in e.attrib:
            texts[e.attrib["id"]] = e.attrib.get("value", "")
dtypes = {d.attrib["id"]: d for d in alltag("Datatype") if "id" in d.attrib}

def parse_type(e):
    tag = strip(e.tag)
    if tag == "DatatypeRef":
        d = dtypes.get(e.attrib.get("datatypeId"))
        if d is None: return {"kind": "unknown", "bits": 0}
        t = parse_type(d); t["id"] = e.attrib.get("datatypeId"); return t
    if tag not in ("Datatype", "SimpleDatatype"):
        return {"kind": "unknown", "bits": 0}
    x = e.attrib.get(XSI, "")
    bits = int(e.attrib.get("bitLength") or 0)
    fixed = int(e.attrib.get("fixedLength") or 0)
    vals = {}
    for sv in kids(e, "SingleValue"):
        n = child(sv, "Name")
        vals[sv.attrib.get("value")] = texts.get(n.attrib.get("textId"), "") if n is not None else ""
    if x == "RecordT":
        fields = []
        for ri in kids(e, "RecordItem"):
            n = child(ri, "Name")
            ft = None
            for c in ri:
                if strip(c.tag) in ("SimpleDatatype", "Datatype", "DatatypeRef"):
                    ft = parse_type(c); break
            fields.append({"sub": int(ri.attrib.get("subindex")),
                           "offset": int(ri.attrib.get("bitOffset")),
                           "name": texts.get(n.attrib.get("textId"), "") if n is not None else "",
                           "type": ft})
        return {"kind": "record", "bits": bits, "fields": fields}
    kind = {"BooleanT": "bool", "IntegerT": "int", "UIntegerT": "uint",
            "StringT": "string", "OctetStringT": "octets", "Float32T": "float"}.get(x, x or "unknown")
    return {"kind": kind, "bits": bits, "fixed": fixed, "values": vals, "xsi": x}

def var_type(v):
    d = child(v, "Datatype")
    if d is not None: return parse_type(d)
    ref = child(v, "DatatypeRef")
    return parse_type(ref) if ref is not None else {"kind": "unknown", "bits": 0}

def decode_simple(t, data):
    if t["kind"] == "string":
        return data.rstrip(b"\x00").decode("utf-8", "replace")
    if t["kind"] == "octets":
        return data.hex()
    n = max(1, (t["bits"] + 7) // 8)
    v = int.from_bytes(data[:n].ljust(n, b"\x00"), "little", signed=(t["kind"] == "int"))
    if t["kind"] == "bool": v = bool(v)
    if isinstance(v, int) and t.get("values") and str(v) in t["values"]:
        return f"{v} ({t['values'][str(v)]})"
    return str(v)

def main():
    try:
        status = read_regs(71, 5)
    except Exception as exc:
        print(f"Master {HOST}:{PORT} not reachable: {exc}")
        return 1
    print(f"Master {HOST}:{PORT} OK; status regs 71..75 = {status}")
    print("\nIdentification:")
    for idx, label in [(0x10, "VendorName"), (0x12, "ProductName"), (0x14, "ProductText"),
                       (0x15, "SerialNumber"), (0x16, "HardwareRevision"),
                       (0x17, "FirmwareRevision")]:
        print(f"  {label}: {decode_simple({'kind':'string'}, read_isdu(idx))!r}")

    m = read_regs(0, 100)
    pd = (m[91] << 16) | m[90]
    print(f"\nProcess input regs 90..91 = 0x{m[90]:04X} 0x{m[91]:04X} -> PDin 0x{pd:08X}")
    pdt = parse_type(dtypes["D_SSP_MSDC32_1"])
    rawval = pd
    for f in pdt["fields"]:
        ft = f["type"]; width = ft.get("bits") or 1
        v = (rawval >> f["offset"]) & ((1 << width) - 1)
        if ft["kind"] == "int" and v & (1 << (width - 1)): v -= 1 << width
        if ft["kind"] == "bool": v = bool(v)
        if isinstance(v, int) and ft.get("values") and str(v) in ft["values"]:
            v = f"{v} ({ft['values'][str(v)]})"
        print(f"  {f['name']}: {v}")

    print("\nParameters:")
    for v in alltag("Variable"):
        idx = int(v.attrib["index"])
        n = child(v, "Name")
        name = texts.get(n.attrib.get("textId"), "") if n is not None else ""
        t = var_type(v)
        try:
            if t["kind"] == "record":
                print(f"\n[{idx}] {name}")
                for f in t["fields"]:
                    if f["type"] is None: continue
                    try:
                        data = read_isdu(idx, f["sub"])
                        val = decode_simple(f["type"], data)
                    except Exception as exc:
                        val = f"ERROR {exc}"
                    print(f"    sub {f['sub']} {f['name']}: {val}")
                    time.sleep(0.05)
            else:
                data = read_isdu(idx, 0)
                print(f"[{idx}] {name} = {decode_simple(t, data)}")
                time.sleep(0.05)
        except Exception as exc:
            print(f"[{idx}] {name}: ERROR {exc}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
