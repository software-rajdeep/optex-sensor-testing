"""Build catalog.json for the ZA-BL150 dashboard from the sensor IODD."""
import json
import os
import sys
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
IODD = os.path.join(HERE, "za_bl150_iodd.xml")
OUT = os.path.join(HERE, "catalog.json")

root = ET.parse(IODD).getroot()
strip = lambda t: t.split("}", 1)[-1]
XSI = "{http://www.w3.org/2001/XMLSchema-instance}type"


def alltag(tag):
    return [e for e in root.iter() if strip(e.tag) == tag]


def child(e, tag):
    for c in e:
        if strip(c.tag) == tag:
            return c
    return None


def kids(e, tag):
    return [c for c in e if strip(c.tag) == tag]


texts = {}
for pl in alltag("PrimaryLanguage"):
    for e in pl:
        if strip(e.tag) == "Text" and "id" in e.attrib:
            texts[e.attrib["id"]] = e.attrib.get("value", "")

dtypes = {d.attrib["id"]: d for d in alltag("Datatype") if "id" in d.attrib}

# RecordItemRef display hints: gradient / offset / unitCode per (variableId, subindex)
rio = {}
for e in alltag("RecordItemRef"):
    rio[(e.attrib.get("variableId"), int(e.attrib.get("subindex", "0")))] = {
        "gradient": float(e.attrib.get("gradient", "0") or 0),
        "offset": float(e.attrib.get("offset", "0") or 0),
        "unitCode": e.attrib.get("unitCode"),
        "displayFormat": e.attrib.get("displayFormat", ""),
    }

UNIT_NAMES = {
    "1001": "°C", "1010": "m", "1013": "mm", "1054": "s", "1240": "V",
    "1289": "ms", "1342": "%",
}

# Scale/unit hints for direct (non-record) variables.
DIRECT_HINTS = {
    (65, 0): {"gradient": 0.1, "unit": "mm"},
    (160, 0): {"gradient": 1, "unit": "day"},
    (162, 0): {"gradient": 1, "unit": "day"},
    (163, 0): {"gradient": 1, "unit": "day"},
}


def parse_type(e):
    tag = strip(e.tag)
    if tag == "DatatypeRef":
        d = dtypes.get(e.attrib.get("datatypeId"))
        r = parse_type(d) if d is not None else {"kind": "unknown", "bits": 0}
        r["ref"] = e.attrib.get("datatypeId")
        return r
    if tag not in ("Datatype", "SimpleDatatype"):
        return {"kind": "unknown", "bits": 0}
    x = e.attrib.get(XSI, "")
    bits = int(e.attrib.get("bitLength") or 0)
    r = {"xsi": x, "bits": bits}
    fixed = e.attrib.get("fixedLength")
    if fixed:
        r["fixedLength"] = int(fixed)
    if e.attrib.get("subindexAccessSupported") is not None:
        r["subindexAccessSupported"] = e.attrib["subindexAccessSupported"] == "true"
    vr = child(e, "ValueRange")
    if vr is not None:
        r["range"] = {}
        for k in ("lowerValue", "upperValue"):
            v = vr.attrib.get(k)
            if v is not None:
                try:
                    r["range"]["min" if k == "lowerValue" else "max"] = int(float(v))
                except ValueError:
                    r["range"]["min" if k == "lowerValue" else "max"] = v
    svs = []
    for sv in kids(e, "SingleValue"):
        n = child(sv, "Name")
        svs.append({"value": sv.attrib.get("value"),
                    "name": texts.get(n.attrib.get("textId"), "") if n is not None else ""})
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
                "offset": int(ri.attrib["bitOffset"]),
                "name": texts.get(n.attrib.get("textId"), "") if n is not None else "",
                "desc": texts.get(desc.attrib.get("textId"), "") if desc is not None else "",
                "type": ft,
            })
        r["fields"] = fields
        return r
    r["kind"] = {"BooleanT": "bool", "IntegerT": "int", "UIntegerT": "uint",
                 "StringT": "string", "OctetStringT": "octets",
                 "Float32T": "float"}.get(x, x or "unknown")
    return r


def group_for(index, name):
    if index >= 16512:
        return "Process data descriptor"
    if index == 49 or index >= 17342:
        return "Diagnostics / identity"
    if index in (25, 26):
        return "Identification tags"
    if index == 58 or index == 59:
        return "Teach"
    if index in (60, 61):
        return "Output 1 — SSC.1"
    if index in (62, 63):
        return "Output 2 — SSC.2"
    if index in (64, 65, 66, 67, 68, 96, 131):
        return "Common settings"
    if index == 93:
        return "Edge detection"
    if index in (130, 132):
        return "Timers"
    if index == 133:
        return "Analog output"
    if index in (160, 161, 162, 163):
        return "Maintenance"
    if index in (190, 191, 192, 193, 194, 204, 205):
        return "Monitoring / device"
    return "Other"


# One row per ISDU sub-field.  Record-type objects (e.g. Teach Result #59.1-.5)
# share the same IO-Link object name, so give every field its own unique label
# for the dashboard instead of repeating the object name several times.
LABELS = {
    (49, 0): "BLOB Transfer ID",
    (59, 1): "Teach Result — State",
    (59, 2): "Teach Result — Flag SP1 TP1",
    (59, 3): "Teach Result — Flag SP1 TP2",
    (59, 4): "Teach Result — Flag SP2 TP1",
    (59, 5): "Teach Result — Flag SP2 TP2",
    (60, 1): "SSC.1 Setpoint 1 (SP1)",
    (60, 2): "SSC.1 Setpoint 2 (SP2)",
    (61, 1): "SSC.1 Logic (NO / NC)",
    (61, 2): "SSC.1 Mode",
    (61, 3): "SSC.1 Hysteresis",
    (62, 1): "SSC.2 Setpoint 1 (SP1)",
    (62, 2): "SSC.2 Setpoint 2 (SP2)",
    (63, 1): "SSC.2 Logic (NO / NC)",
    (63, 2): "SSC.2 Mode",
    (63, 3): "SSC.2 Hysteresis",
    (64, 1): "Applications (Standard / Invert)",
    (64, 2): "Response Time",
    (64, 3): "Sensitivity (Auto / Fix)",
    (64, 4): "Zero-set Teach",
    (66, 1): "Tolerance",
    (66, 2): "Threshold: Transparent",
    (67, 1): "OUT1 Function: Select",
    (67, 2): "OUT1 Function: Count Threshold",
    (68, 1): "OUT2 Function: Select",
    (68, 2): "OUT2 Function: Count Threshold",
    (93, 1): "Edge Detection: Cycle Offset",
    (93, 2): "Edge Detection: Lower Limit",
    (93, 3): "Edge Detection: Upper Limit",
    (93, 4): "Edge Detection: Hysteresis",
    (93, 5): "Edge Detection: Direction",
    (96, 0): "Input Pin Function",
    (130, 1): "Timer 1: Delay Mode",
    (130, 2): "Timer 1: Delay Time",
    (131, 0): "Output Type (NPN / PNP)",
    (132, 1): "Timer 2: Delay Mode",
    (132, 2): "Timer 2: Delay Time",
    (133, 1): "Analog Output: Mode",
    (133, 2): "Analog Output: Max Analog Value",
    (133, 3): "Analog Output: Min Analog Value",
    (180, 1): "Peak Distance",
    (180, 2): "Bottom Distance",
    (180, 3): "Edge Hold",
    (180, 4): "OUT1 Count",
    (180, 5): "OUT2 Count",
    (190, 1): "Total Operating Time",
    (190, 2): "Operating Time",
    (190, 3): "Laser Operating Time",
    (191, 1): "Internal Temperature",
    (191, 2): "Input Voltage",
    (192, 1): "Screen: Display (Normal / Invert)",
    (192, 2): "Screen: Language",
    (192, 3): "Screen: Eco Mode",
    (192, 4): "Screen: Logo Hidden",
    (16512, 1): "MDC Descriptor: Lower Value",
    (16512, 2): "MDC Descriptor: Upper Value",
    (16512, 3): "MDC Descriptor: Unit",
    (16512, 4): "MDC Descriptor: Scale",
}


def label_for(idx, sub, var_name, name):
    """Unique display name for one ISDU item (never repeats within a table)."""
    if (idx, sub) in LABELS:
        return LABELS[(idx, sub)]
    if name and name != var_name:
        return "%s — %s" % (var_name, name)
    return var_name


# defaults per Variable: RecordItemInfo children
# Manual-photo option labels (values are still the raw IODD option values).
VALUE_NAME_OVERRIDE = {
    (61, 1): {"0": "NO", "1": "NC"},
    (63, 1): {"0": "NO", "1": "NC"},
    (64, 3): {"0": "Auto", "1": "Fix", "2": "Auto+High Sensitivity", "3": "Fix+High Sensitivity"},
    (192, 2): {"0": "English", "1": "日本語", "2": "简体中文"},
    (192, 3): {"0": "ON", "1": "Eco", "2": "OFF"},
    (61, 2): {"0": "Displacement", "1": "1-point", "2": "Window", "3": "2-point",
              "128": "Dynamic", "129": "1-window", "130": "3-point",
              "131": "FGS 1-point", "132": "Transparent 1-point"},
    (63, 2): {"0": "Displacement", "1": "1-point", "2": "Window", "3": "2-point",
              "128": "Dynamic", "129": "1-window", "130": "3-point",
              "131": "FGS 1-point", "132": "Transparent 1-point"},
    (68, 1): {"0": "Normal", "1": "Count", "2": "Edge", "3": "Error/Event"},
}


def clean_values(rng, values, key=None):
    """Numeric parameters with a ValueRange are continuous, not enums.

    The IODD still attaches a lone SingleValue to a few of them as a metadata
    quirk (0 for Hysteresis although the range is 3..1700, and 65535 for Laser
    Lifetime although the range is 0..5000).  Treating those as enum options
    makes range validation/display look wrong, so drop them.
    """
    if rng and (rng.get("min") is not None or rng.get("max") is not None):
        return []
    vals = [dict(v) for v in (values or [])]
    if key in VALUE_NAME_OVERRIDE:
        for v in vals:
            if str(v["value"]) in VALUE_NAME_OVERRIDE[key]:
                v["name"] = VALUE_NAME_OVERRIDE[key][str(v["value"])]
    return vals


variables = []
for v in alltag("Variable"):
    idx = int(v.attrib["index"])
    n = child(v, "Name")
    name = texts.get(n.attrib.get("textId"), "") if n is not None else ""
    desc = child(v, "Description")
    d = child(v, "Datatype")
    if d is None:
        d = child(v, "DatatypeRef")
    t = parse_type(d)
    variable_id = v.attrib.get("id")
    items = []
    if t.get("kind") == "record":
        defaults = {}
        for rii in kids(v, "RecordItemInfo"):
            defaults[int(rii.attrib.get("subindex", "0"))] = rii.attrib.get("defaultValue")
        for f in t["fields"]:
            ft = f["type"] or {}
            hint = rio.get((variable_id, f["sub"]), {})
            gradient = hint.get("gradient") or 0
            unit = UNIT_NAMES.get(hint.get("unitCode") or "")
            entry = {
                "index": idx,
                "sub": f["sub"],
                "var_id": variable_id,
                "var_name": name,
                "name": f["name"],
                "label": label_for(idx, f["sub"], name, f["name"]),
                "desc": f.get("desc") or "",
                "access": v.attrib.get("accessRights", "ro"),
                "kind": ft.get("kind"),
                "bits": ft.get("bits"),
                "range": ft.get("range"),
                "values": clean_values(ft.get("range"), ft.get("values"), (idx, f["sub"])),
                "default": defaults.get(f["sub"]),
                "gradient": gradient,
                "unit": unit or "",
                "displayFormat": hint.get("displayFormat") or "",
                "group": group_for(idx, name),
            }
            items.append(entry)
    else:
        dh = DIRECT_HINTS.get((idx, 0), {})
        entry = {
            "index": idx,
            "sub": 0,
            "var_id": variable_id,
            "var_name": name,
            "name": name,
            "label": label_for(idx, 0, name, name),
            "desc": texts.get(desc.attrib.get("textId"), "") if desc is not None else "",
            "access": v.attrib.get("accessRights", "ro"),
            "kind": t.get("kind"),
            "bits": t.get("bits"),
            "range": t.get("range"),
            "values": clean_values(t.get("range"), t.get("values"), (idx, 0)),
            "default": v.attrib.get("defaultValue"),
            "gradient": dh.get("gradient", 0),
            "unit": dh.get("unit", ""),
            "displayFormat": "",
            "fixedLength": t.get("fixedLength"),
            "group": group_for(idx, name),
        }
        items.append(entry)
    variables.append({
        "index": idx, "var_id": variable_id, "name": name, "access": v.attrib.get("accessRights", "ro"),
        "group": group_for(idx, name), "items": items,
    })

# Standard IO-Link system parameters that are not listed as Variable elements
# in the IODD XML but are part of the device's IO-Link interface (and in the
# manufacturer's IODD CSV export): System Command (index 2) and Device Access
# Locks / local-parameterization lock (index 12).
STANDARD_PARAMS = [
    {
        "index": 2, "sub": 0, "var_id": "V_Sys_SystemCommand",
        "var_name": "System Command", "name": "System command",
        "label": "System Command", "desc": "IO-Link standard system command (write-only).",
        "access": "wo", "kind": "uint", "bits": 8,
        "values": [
            {"value": "64", "name": "Teach Apply"},
            {"value": "65", "name": "Teach SP1"},
            {"value": "66", "name": "Teach SP2"},
            {"value": "67", "name": "Teach SP1 TP1"},
            {"value": "68", "name": "Teach SP1 TP2"},
            {"value": "69", "name": "Teach SP2 TP1"},
            {"value": "70", "name": "Teach SP2 TP2"},
            {"value": "71", "name": "Teach SP1 Start"},
            {"value": "72", "name": "Teach SP1 Stop"},
            {"value": "73", "name": "Teach SP2 Start"},
            {"value": "74", "name": "Teach SP2 Stop"},
            {"value": "79", "name": "Teach Cancel"},
            {"value": "80", "name": "Start unlocking sequence"},
            {"value": "81", "name": "Unlocking command 1"},
            {"value": "82", "name": "Unlocking command 2"},
            {"value": "126", "name": "Locator Start"},
            {"value": "127", "name": "Locator Stop"},
            {"value": "128", "name": "Device reset"},
            {"value": "129", "name": "Application reset"},
            {"value": "130", "name": "Restore factory setting"},
            {"value": "131", "name": "Back-to-box"},
            {"value": "165", "name": "Count reset"},
            {"value": "166", "name": "Zero set"},
        ],
        "group": "Device commands",
    },
    {
        "index": 12, "sub": 0, "var_id": "V_DeviceAccessLocks",
        "var_name": "Device Access Locks", "name": "Device lock (Local parameterization)",
        "label": "Device Lock (Local Parameterization)",
        "desc": "Locks/unlocks parameterization from the device's local UI (index 12, bit 0).",
        "access": "rw", "kind": "uint", "bits": 16,
        "values": [
            {"value": "0", "name": "None (unlocked)"},
            {"value": "1", "name": "Locked"},
        ],
        "group": "Device commands",
    },
    {
        "index": 32, "sub": 0, "var_id": "V_ErrorCount",
        "var_name": "Error Count", "name": "Error Count",
        "label": "Error Count",
        "desc": "IO-Link standard error counter for the device.",
        "access": "ro", "kind": "uint", "bits": 16,
        "values": [],
        "group": "Monitoring / device",
    },
]
for sp in STANDARD_PARAMS:
    entry = {
        "index": sp["index"], "sub": sp["sub"], "var_id": sp["var_id"],
        "var_name": sp["var_name"], "name": sp["name"], "label": sp["label"],
        "desc": sp["desc"], "access": sp["access"], "kind": sp["kind"],
        "bits": sp["bits"], "range": None, "values": sp["values"],
        "default": None, "gradient": 0, "unit": "", "displayFormat": "",
        "group": sp["group"],
    }
    variables.append({
        "index": sp["index"], "var_id": sp["var_id"], "name": sp["var_name"],
        "access": sp["access"], "group": sp["group"], "items": [entry],
    })

# Process data input definition (PDin 32 bit)
pdin_def = dtypes["D_SSP_MSDC32_1"]
pdin = parse_type(pdin_def)
pdin_fields = []
for f in pdin["fields"]:
    ft = f["type"]
    pdin_fields.append({
        "sub": f["sub"], "offset": f["offset"], "name": f["name"], "kind": ft.get("kind"),
        "bits": ft.get("bits"), "values": ft.get("values") or [], "range": ft.get("range"),
    })

catalog = {
    "device": {
        "vendor": "OPTEX FA", "vendor_id": 1076, "product": "ZA-BL150", "product_id": 20722,
        "description": "BGS Laser Sensor with 4 wires cable and 35-150 mm.",
        "iodd_version": "V1.33", "iodd_release": "2026-08-03",
    },
    "process_input": {"bitLength": 32, "fields": pdin_fields},
    "variables": variables,
    "items": [it for v in variables for it in v["items"]],
}
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(catalog, fh, ensure_ascii=False, indent=1)

print("wrote", OUT, "variables:", len(variables), "items:", len(catalog["items"]),
      "rw:", sum(1 for i in catalog["items"] if i["access"] == "rw"),
      "ro:", sum(1 for i in catalog["items"] if i["access"] == "ro"))
for it in catalog["items"]:
    extra = ""
    if it["range"]:
        extra += f" range={it['range']}"
    if it["values"]:
        extra += f" opts={len(it['values'])}"
    print(f"{it['index']:>5} /{it['sub']} {it['access']} {it['kind']:<6} {it['var_name']} :: {it['name']}"
          f" [{it['label']}] grad={it['gradient']} unit={it['unit']!r} def={it['default']!r}{extra}")
