"""Build catalog_cd2s50.json from the OPTEX FA CD2S-50 IODD."""
import json
import os
import sys
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(HERE)
IODD = os.path.join(ROOT_DIR, "OPTEX_FA-CD2S-50-20260706-IODD1.1.xml")
OUT = os.path.join(HERE, "catalog_cd2s50.json")

root = ET.parse(IODD).getroot()
strip = lambda t: t.split("}", 1)[-1]


def alltag(tag):
    return [e for e in root.iter() if strip(e.tag) == tag]


def child(e, tag):
    if e is None:
        return None
    for c in e:
        if strip(c.tag) == tag:
            return c
    return None


def kids(e, tag):
    if e is None:
        return []
    return [c for c in e if strip(c.tag) == tag]


def xsi_type(e):
    for k, v in e.attrib.items():
        if k.split("}")[-1] == "type":
            return v
    return ""


texts = {}
for pl in alltag("PrimaryLanguage"):
    for e in pl:
        if strip(e.tag) == "Text" and "id" in e.attrib:
            texts[e.attrib["id"]] = e.attrib.get("value", "")

dtypes = {d.attrib["id"]: d for d in alltag("Datatype") if "id" in d.attrib}

# RecordItemRef display hints, merged across role menus so a hint that only
# appears in one role (unitCode / gradient) is not lost.
rio = {}
for e in alltag("RecordItemRef"):
    a = dict(e.attrib)
    k = (a.get("variableId"), int(a.get("subindex", "0")))
    cur = rio.setdefault(k, {})
    for key in ("gradient", "offset", "unitCode", "displayFormat"):
        if a.get(key) not in (None, ""):
            cur[key] = a[key]

PD_HINTS = {}
for e in alltag("ProcessDataRef"):
    pid = e.attrib.get("processDataId", "")
    for c in e:
        if strip(c.tag) == "ProcessDataRecordItemInfo":
            a = dict(c.attrib)
            PD_HINTS[(pid, int(a.get("subindex", "0")))] = a

UNIT_NAMES = {
    "1001": "°C",
    "1010": "m",
    "1013": "mm",
    "1014": "µm",
    "1054": "s",
    "1059": "h",
    "1240": "V",
    "1289": "ms",
    "1342": "%",
}


def parse_type(e):
    if e is None:
        return {"kind": "unknown", "bits": 0}
    tag = strip(e.tag)
    if tag == "DatatypeRef":
        did = e.attrib.get("datatypeId")
        d = dtypes.get(did)
        r = parse_type(d) if d is not None else {"kind": "unknown", "bits": 0}
        r["ref"] = did
        return r
    if tag not in ("Datatype", "SimpleDatatype"):
        return {"kind": "unknown", "bits": 0}
    x = xsi_type(e)
    bits = int(e.attrib.get("bitLength") or 0)
    r = {"xsi": x, "bits": bits}
    if e.attrib.get("fixedLength"):
        r["fixedLength"] = int(e.attrib["fixedLength"])
    if e.attrib.get("subindexAccessSupported") is not None:
        r["subindexAccessSupported"] = e.attrib["subindexAccessSupported"] == "true"
    vr = child(e, "ValueRange")
    if vr is not None:
        r["range"] = {}
        for k in ("lowerValue", "upperValue"):
            v = vr.attrib.get(k)
            if v is not None:
                try:
                    r["range"]["min" if k == "lowerValue" else "max"] = float(v) if ("." in v or "e" in v.lower()) else int(v)
                except ValueError:
                    r["range"]["min" if k == "lowerValue" else "max"] = v
    svs = []
    for sv in kids(e, "SingleValue"):
        n = child(sv, "Name")
        svs.append({
            "value": sv.attrib.get("value"),
            "name": texts.get(n.attrib.get("textId"), "") if n is not None else "",
        })
    if svs:
        r["values"] = svs
    if x == "RecordT":
        r["kind"] = "record"
        fields = []
        for ri in kids(e, "RecordItem"):
            n = child(ri, "Name")
            desc = child(ri, "Description")
            ft = None
            for c in ri:
                if strip(c.tag) in ("SimpleDatatype", "Datatype", "DatatypeRef"):
                    ft = parse_type(c)
                    break
            fields.append({
                "sub": int(ri.attrib["subindex"]),
                "offset": int(ri.attrib.get("bitOffset") or 0),
                "name": texts.get(n.attrib.get("textId"), "") if n is not None else "",
                "desc": texts.get(desc.attrib.get("textId"), "") if desc is not None else "",
                "type": ft,
            })
        r["fields"] = fields
        return r
    if x == "ArrayT":
        count = int(e.attrib.get("count") or 0)
        elem = None
        for c in e:
            if strip(c.tag) in ("SimpleDatatype", "Datatype", "DatatypeRef"):
                elem = parse_type(c)
                break
        r["kind"] = "array"
        r["count"] = count
        r["element"] = elem
        return r
    kind = {
        "BooleanT": "bool", "IntegerT": "int", "UIntegerT": "uint",
        "StringT": "string", "OctetStringT": "octets", "Float32T": "float",
    }.get(x, "unknown")
    if kind == "float" and not bits:
        bits = 32
    r["bits"] = bits
    r["kind"] = kind
    return r


def group_for(index, vid):
    if index >= 16512:
        return "Process data descriptor"
    if index in (25, 26):
        return "Identification tags"
    if index in (58, 59):
        return "Teach"
    if index in (60, 61, 1085, 1087, 4371, 4372):
        return "Output 1 — SSC.1" if index in (60, 61, 1085, 1087, 4371) else "Output 2 — SSC.2"
    if index in (62, 63, 1086, 1088, 4372):
        return "Output 2 — SSC.2"
    if index in (234,):
        return "Display settings"
    if index in (121, 630, 635):
        return "Analog output"
    if index in (122, 226, 4400, 1093, 227):
        return "Input / Pin 5"
    if index in (4367, 4368, 4369, 4373, 4374, 4375, 4376, 4377, 4378, 4379,
                 4381, 4384, 4396, 4397, 4399, 176, 177, 175, 4360, 4361, 4362,
                 4363, 4364):
        return "Measurement settings"
    if index in (153, 190, 229, 4389, 4390, 4534, 17341, 17342, 17343, 16000, 16010):
        return "Monitoring / device"
    if index in (2, 12):
        return "Device commands"
    if index in (64,):
        return "Common settings"
    return "Other"


LABELS = {
    (59, 1): "Teach Result — State",
    (59, 2): "Teach Result — Flag SP1 TP1",
    (59, 3): "Teach Result — Flag SP1 TP2",
    (59, 4): "Teach Result — Flag SP2 TP1",
    (59, 5): "Teach Result — Flag SP2 TP2",
    (60, 1): "SSC.1 Setpoint 1 (SP1)",
    (60, 2): "SSC.1 Setpoint 2 (SP2)",
    (62, 1): "SSC.2 Setpoint 1 (SP1)",
    (62, 2): "SSC.2 Setpoint 2 (SP2)",
    (61, 1): "SSC.1 Logic (High / Low active)",
    (61, 2): "SSC.1 Mode",
    (61, 3): "SSC.1 Hysteresis",
    (63, 1): "SSC.2 Logic (High / Low active)",
    (63, 2): "SSC.2 Mode",
    (63, 3): "SSC.2 Hysteresis",
    (234, 1): "Display Brightness",
    (234, 2): "Eco Mode / Display Off Time",
    (234, 3): "Turn Display (0° / 180°)",
    (234, 4): "Display Language",
    (234, 5): "Decimal Digits",
    (630, 1): "Analog Output MVlow",
    (630, 2): "Analog Output MVhigh",
    (4367, 1): "ROI / Mask Near",
    (4367, 2): "ROI / Mask Far",
    (16512, 1): "MDC Descriptor: Lower Value",
    (16512, 2): "MDC Descriptor: Upper Value",
    (16512, 3): "MDC Descriptor: Unit",
    (16512, 4): "MDC Descriptor: Scale",
    (190, 1): "Operating Hours — Sensor",
    (190, 2): "Operating Hours — Laser",
    (153, 1): "Temperature — Current",
    (153, 2): "Temperature — Max. (all time)",
    (153, 3): "Temperature — Min. (all time)",
    (153, 4): "Temperature — Max. (since reset)",
    (153, 5): "Temperature — Min. (since reset)",
    (229, 1): "Distance to Object — Distance",
    (229, 2): "Distance to Object — Qualifier",
    (4399, 1): "Signal Status — Peak Detection Error",
    (4399, 2): "Signal Status — Signal Level Warning",
    (4399, 3): "Signal Status — Signal Peak Height Warning",
    (4399, 4): "Signal Status — Signal Peak Shape Warning",
    (4399, 5): "Signal Status — Interference Peak Warning",
    (4399, 6): "Signal Status — Exposure Time Warning",
    (4389, 1): "Error History — 1",
    (4389, 2): "Error History — 2",
    (4389, 3): "Error History — 3",
    (4389, 4): "Error History — 4",
    (4389, 5): "Error History — 5",
    (4389, 6): "Error History — 6",
    (4389, 7): "Error History — 7",
    (4389, 8): "Error History — 8",
    (4389, 9): "Error History — 9",
    (4389, 10): "Error History — 10",
    (4390, 1): "Error Counter — High Temp",
    (4390, 2): "Error Counter — Low Temp",
    (4390, 3): "Error Counter — Output Short",
    (4390, 4): "Error Counter — IO-Link PHY High Temp",
    (4390, 5): "Error Counter — Power High",
    (4390, 6): "Error Counter — Power Low",
    (4390, 7): "Error Counter — Laser Degradation",
    (4390, 8): "Error Counter — Analog Current Open",
    (4390, 9): "Error Counter — Analog Voltage Short",
    (4390, 10): "Error Counter — Analog Component Overheat",
}


def label_for(idx, sub, var_name, name):
    if (idx, sub) in LABELS:
        return LABELS[(idx, sub)]
    if name and name != var_name:
        return "%s — %s" % (var_name, name)
    return var_name


# Display hints: length values in the IODD are raw micrometres (unit code 1014).
# Present them in millimetres (gradient 0.001) like the sensor's own display.
MM_OVERRIDE = {
    (60, 1), (60, 2), (62, 1), (62, 2), (61, 3), (63, 3),
    (229, 1), (4367, 1), (4367, 2), (4371, 0), (4372, 0),
    (4376, 0), (4378, 0), (4396, 0), (630, 1), (630, 2),
    (16512, 1), (16512, 2),
}
EXTRA_HINTS = {
    (4377, 0): ("ms", 1),
    (1087, 0): ("ms", 1),
    (1088, 0): ("ms", 1),
    (153, 1): ("°C", 1), (153, 2): ("°C", 1), (153, 3): ("°C", 1),
    (153, 4): ("°C", 1), (153, 5): ("°C", 1),
    (190, 1): ("h", 1), (190, 2): ("h", 1),
}
# Parameters whose array payload is larger than the master's 32-byte ISDU area.
SKIP_POLL = {(4360, 0), (4361, 0), (4362, 0), (4363, 0), (4364, 0), (16010, 0)}


def clean_values(rng, values):
    # Keep named SingleValue entries even when a ValueRange exists: numeric
    # parameters may carry special sentinel values (e.g. the MDC measurement
    # value 2147483644 = "No measurement data").
    return [dict(v) for v in (values or [])]


variables = []
for v in alltag("Variable"):
    idx = int(v.attrib["index"])
    nn = child(v, "Name")
    name = texts.get(nn.attrib.get("textId"), "") if nn is not None else ""
    dd = child(v, "Description")
    desc = texts.get(dd.attrib.get("textId"), "") if dd is not None else ""
    d = child(v, "Datatype")
    if d is None:
        d = child(v, "DatatypeRef")
    t = parse_type(d)
    vid = v.attrib.get("id")
    access = v.attrib.get("accessRights", "ro")
    items = []
    if t.get("kind") == "record":
        defaults = {}
        for rii in kids(v, "RecordItemInfo"):
            defaults[int(rii.attrib.get("subindex", "0"))] = rii.attrib.get("defaultValue")
        for f in t.get("fields") or []:
            ft = f.get("type") or {}
            hint = rio.get((vid, f["sub"]), {})
            gradient = float(hint.get("gradient") or 0)
            unit = UNIT_NAMES.get(hint.get("unitCode") or "", "")
            entry = {
                "index": idx,
                "sub": f["sub"],
                "var_id": vid,
                "var_name": name,
                "name": f["name"],
                "label": label_for(idx, f["sub"], name, f["name"]),
                "desc": f.get("desc") or desc,
                "access": access,
                "kind": ft.get("kind"),
                "bits": ft.get("bits"),
                "range": ft.get("range"),
                "values": clean_values(ft.get("range"), ft.get("values")),
                "default": defaults.get(f["sub"], v.attrib.get("defaultValue")),
                "gradient": gradient,
                "unit": unit,
                "displayFormat": hint.get("displayFormat") or "",
                "fixedLength": ft.get("fixedLength"),
                "group": group_for(idx, vid),
                "poll": True,
            }
            key = (idx, f["sub"])
            if key in MM_OVERRIDE:
                entry["gradient"] = 0.001
                entry["unit"] = "mm"
            if key in EXTRA_HINTS:
                unit, grad = EXTRA_HINTS[key]
                entry["unit"] = unit
                if not entry["gradient"]:
                    entry["gradient"] = grad
            if vid in ("V_SSP_TI_TeachResult", "V_MeasurementSignalStatus", "V_SystemState"):
                # Dynamic bit-field records read as one object (subindex 0);
                # the device rejects individual subindex reads for these.
                entry["record_sub0"] = True
                entry["bit_offset"] = f["offset"]
                entry["field_bits"] = ft.get("bits") or (1 if ft.get("kind") == "bool" else 0)
                entry["record_bit_length"] = t.get("bits")
            if key in SKIP_POLL:
                entry["poll"] = False
                entry["unsupported_reason"] = "Payload is larger than the master's 32-byte ISDU library area"
            items.append(entry)
    else:
        hint = rio.get((vid, 0), {})
        gradient = float(hint.get("gradient") or 0)
        unit = UNIT_NAMES.get(hint.get("unitCode") or "", "")
        entry = {
            "index": idx,
            "sub": 0,
            "var_id": vid,
            "var_name": name,
            "name": name,
            "label": label_for(idx, 0, name, name),
            "desc": desc,
            "access": access,
            "kind": t.get("kind"),
            "bits": t.get("bits"),
            "range": t.get("range"),
            "values": clean_values(t.get("range"), t.get("values")),
            "default": v.attrib.get("defaultValue"),
            "gradient": gradient,
            "unit": unit,
            "displayFormat": hint.get("displayFormat") or "",
            "fixedLength": t.get("fixedLength"),
            "count": t.get("count"),
            "element": t.get("element"),
            "group": group_for(idx, vid),
            "poll": True,
        }
        key = (idx, 0)
        if key in MM_OVERRIDE:
            entry["gradient"] = 0.001
            entry["unit"] = "mm"
        if key in EXTRA_HINTS:
            unit, grad = EXTRA_HINTS[key]
            entry["unit"] = unit
            if not entry["gradient"]:
                entry["gradient"] = grad
        if key in SKIP_POLL or t.get("kind") == "array":
            entry["poll"] = False
            if t.get("kind") == "array":
                entry["unsupported_reason"] = "Array payload is larger than the master's 32-byte ISDU library area"
        items.append(entry)
    variables.append({
        "index": idx, "var_id": vid, "name": name, "access": access,
        "group": group_for(idx, vid), "items": items,
    })

# IO-Link standard parameters present in the manufacturer's CSV/IODD interface
STANDARD_PARAMS = [
    {
        "index": 2, "sub": 0, "var_id": "V_Sys_SystemCommand",
        "var_name": "System Command", "name": "System Command",
        "label": "System Command",
        "desc": "IO-Link standard system command (write-only).",
        "access": "wo", "kind": "uint", "bits": 8,
        "values": [
            {"value": "129", "name": "Application reset"},
            {"value": "131", "name": "Back-to-box"},
            {"value": "65", "name": "Teach SP1"},
            {"value": "66", "name": "Teach SP2"},
            {"value": "80", "name": "Start unlocking sequence"},
            {"value": "81", "name": "Unlocking command 1"},
            {"value": "82", "name": "Unlocking command 2"},
            {"value": "126", "name": "Locator Start"},
            {"value": "127", "name": "Locator Stop"},
            {"value": "192", "name": "Save Customer Settings"},
            {"value": "193", "name": "Restore Customer Settings"},
            {"value": "194", "name": "Zero point teach"},
            {"value": "195", "name": "Zero point reset"},
            {"value": "196", "name": "Calibration"},
            {"value": "130", "name": "Restore factory settings"},
            {"value": "128", "name": "Device reset"},
            {"value": "165", "name": "Count reset"},
        ],
        "group": "Device commands",
    },
    {
        "index": 12, "sub": 0, "var_id": "V_DeviceAccessLocks",
        "var_name": "Device Access Locks", "name": "Device lock (Local user interface)",
        "label": "Device Lock (Local User Interface)",
        "desc": "Locks/unlocks parameterization from the device's local UI (index 12).",
        "access": "rw", "kind": "uint", "bits": 16,
        "values": [
            {"value": "0", "name": "None (unlocked)"},
            {"value": "1", "name": "Locked"},
        ],
        "group": "Device commands",
    },
]
for sp in STANDARD_PARAMS:
    entry = {
        "index": sp["index"], "sub": sp["sub"], "var_id": sp["var_id"],
        "var_name": sp["var_name"], "name": sp["name"], "label": sp["label"],
        "desc": sp["desc"], "access": sp["access"], "kind": sp["kind"],
        "bits": sp["bits"], "range": None, "values": sp["values"],
        "default": None, "gradient": 0, "unit": "", "displayFormat": "",
        "fixedLength": None, "group": sp["group"], "poll": True,
    }
    items = [entry]
    variables.append({
        "index": sp["index"], "var_id": sp["var_id"], "name": sp["var_name"],
        "access": sp["access"], "group": sp["group"], "items": items,
    })

# Process data input definition (PDin 48 bit: 32-bit measurement, 8-bit scale,
# 8 status bits).
pdin_el = next((x for x in root.iter() if strip(x.tag) == "ProcessDataIn"), None)
pdin_type = None
pdin_id = ""
if pdin_el is not None:
    pdin_id = pdin_el.attrib.get("id", "")
    pdin_type = parse_type(pdin_el)
pdin_fields = []
if pdin_type and pdin_type.get("fields"):
    for f in pdin_type["fields"]:
        ft = f.get("type") or {}
        hint = PD_HINTS.get((pdin_id, f["sub"]), {})
        entry = {
            "sub": f["sub"], "offset": f["offset"], "name": f["name"],
            "kind": ft.get("kind"), "bits": ft.get("bits"),
            "values": ft.get("values") or [], "range": ft.get("range"),
            "gradient": float(hint.get("gradient") or 0),
            "unitCode": hint.get("unitCode"),
        }
        pdin_fields.append(entry)

# Device identity metadata
device = {
    "vendor": "OPTEX FA",
    "vendor_id": 1076,
    "product": "CD2S-50",
    "product_id": 77832,
    "description": "FASTUS CD2S Series Optical/Laser Displacement Sensor, 50 mm centre, IO-Link",
    "iodd_version": "V1.1",
    "iodd_release": "2026-07-06",
    "manual": "CD2S-50.pdf",
}

catalog = {
    "device": device,
    "channel": None,
    "process_input": {"bitLength": int(pdin_el.attrib.get("bitLength")) if pdin_el is not None else 48,
                      "fields": pdin_fields},
    "variables": variables,
    "items": [it for v in variables for it in v["items"]],
}
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(catalog, fh, ensure_ascii=False, indent=1)

print("wrote", OUT, "variables:", len(variables), "items:", len(catalog["items"]),
      "rw:", sum(1 for i in catalog["items"] if i["access"] == "rw"),
      "ro:", sum(1 for i in catalog["items"] if i["access"] == "ro"),
      "wo:", sum(1 for i in catalog["items"] if i["access"] == "wo"))
for it in catalog["items"]:
    if not it.get("poll", True):
        print("SKIP", it["index"], it["sub"], it["label"])
