"""Build catalog_sa80t4io.json from the OPTEX FA SA-80T-4IO IODD."""
import json
import os
import sys
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(HERE)
IODD = os.path.join(ROOT_DIR, "OPTEX_FA-SA-20220114-IODD1.1.xml")
OUT = os.path.join(HERE, "catalog_sa80t4io.json")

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

UNIT_NAMES = {"1001": "°C", "1002": "°F", "1054": "s", "1059": "h"}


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
    r["kind"] = {
        "BooleanT": "bool", "IntegerT": "int", "UIntegerT": "uint",
        "StringT": "string", "OctetStringT": "octets", "Float32T": "float",
    }.get(x, "unknown")
    if r["kind"] == "float" and not bits:
        r["bits"] = 32
    return r


GROUP_FOR = {
    64: "Measurement settings",
    65: "Measurement settings",
    66: "Measurement settings",
    67: "Alarm settings",
    68: "Alarm settings",
    132: "Alarm settings",
    133: "Alarm settings",
    128: "Timer settings",
    129: "Timer settings",
    130: "Timer settings",
    131: "Timer settings",
    192: "Process data settings",
    160: "Maintenance",
    161: "Maintenance",
    162: "Maintenance",
    193: "Monitoring / device",
    2: "Device commands",
    12: "Device commands",
}

# unit / gradient overrides from the datasheet and CSV (raw IODD integer values)
HINTS = {
    (67, 0): ("°C", 0.1),
    (68, 0): ("°C", 0.1),
    (66, 0): ("°C", 0.1),
    (133, 0): ("°C", 0.1),
    (64, 0): ("", 0.001),      # emissivity 0.100 .. 1.200
    (65, 0): ("s", 1),
    (129, 0): ("s", 1),
    (130, 0): ("s", 1),
    (131, 0): ("s", 1),
    (160, 0): ("d", 1),
    (161, 0): ("h", 1),
    (162, 0): ("h", 1),
}

LABELS = {
    (67, 0): "Alarm Upper Limit",
    (68, 0): "Alarm Lower Limit",
    (64, 0): "Emissivity",
    (65, 0): "Response Time",
    (66, 0): "Emissivity Teaching (Target Temp.)",
    (128, 0): "Timer Function",
    (129, 0): "One Shot Timer",
    (130, 0): "On Delay Timer",
    (131, 0): "Off Delay Timer",
    (132, 0): "Alarm Selection",
    (133, 0): "Alarm Hysteresis",
    (160, 0): "Predicted Maintenance Days",
    (161, 0): "Maintenance Event Hours",
    (162, 0): "Operating Time",
    (192, 0): "Process Data Selection",
    (193, 0): "Teaching Status",
}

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
    key = (idx, 0)
    unit, gradient = HINTS.get(key, ("", 0))
    entry = {
        "index": idx,
        "sub": 0,
        "var_id": vid,
        "var_name": name,
        "name": name,
        "label": LABELS.get(key, name),
        "desc": desc,
        "access": access,
        "kind": t.get("kind"),
        "bits": t.get("bits"),
        "range": t.get("range"),
        "values": [dict(x) for x in (t.get("values") or [])],
        "default": v.attrib.get("defaultValue"),
        "gradient": gradient,
        "unit": unit,
        "displayFormat": "",
        "fixedLength": t.get("fixedLength"),
        "group": GROUP_FOR.get(idx, "Other"),
        "poll": True,
    }
    items = [entry]
    variables.append({
        "index": idx, "var_id": vid, "name": name, "access": access,
        "group": entry["group"], "items": items,
    })

# IO-Link standard parameters from the manufacturer's CSV
STANDARD_PARAMS = [
    {
        "index": 2, "sub": 0, "var_id": "V_Sys_SystemCommand",
        "var_name": "System Command", "name": "System Command",
        "label": "System Command",
        "desc": "IO-Link standard system command (write-only).",
        "access": "wo", "kind": "uint", "bits": 8,
        "values": [
            {"value": "130", "name": "Restore factory setting"},
            {"value": "160", "name": "Hold Reset"},
            {"value": "128", "name": "Device reset"},
        ],
        "group": "Device commands",
    },
    {
        "index": 12, "sub": 0, "var_id": "V_DeviceAccessLocks",
        "var_name": "Device Access Locks", "name": "Device Access Locks",
        "label": "Device Access Locks",
        "desc": "IO-Link standard Device Access Locks (bit 0: parameters locked, bit 1: data storage locked).",
        "access": "rw", "kind": "uint", "bits": 16,
        "values": [
            {"value": "0", "name": "None (unlocked)"},
            {"value": "1", "name": "Parameters locked"},
            {"value": "2", "name": "Data storage locked"},
            {"value": "3", "name": "Parameters + data storage locked"},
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
    variables.append({
        "index": sp["index"], "var_id": sp["var_id"], "name": sp["var_name"],
        "access": sp["access"], "group": sp["group"], "items": [entry],
    })

# Process data input definitions: 6 layouts chosen by Process Data Selection (192)
conditions = []
ref_hints = {}
for ref in alltag("ProcessDataRef"):
    pid = ref.attrib.get("processDataId", "")
    for c in ref:
        if strip(c.tag) == "ProcessDataRecordItemInfo":
            ref_hints[(pid, int(c.attrib.get("subindex", "0")))] = dict(c.attrib)

for pd in alltag("ProcessData"):
    cond = child(pd, "Condition")
    pdin = child(pd, "ProcessDataIn")
    if pdin is None:
        continue
    pid = pdin.attrib.get("id", "")
    data_el = child(pdin, "Datatype")
    t = parse_type(data_el)
    fields = []
    for f in t.get("fields") or []:
        ft = f.get("type") or {}
        hint = ref_hints.get((pid, f["sub"]), {})
        unit = UNIT_NAMES.get(hint.get("unitCode") or "", "")
        fields.append({
            "sub": f["sub"], "offset": f["offset"], "name": f["name"],
            "kind": ft.get("kind") or ("bool" if f["sub"] == 3 else "int"),
            "bits": ft.get("bits") or (1 if f["sub"] == 3 else 0),
            "gradient": float(hint.get("gradient") or (0.1 if f["sub"] in (1, 2) else 0)),
            "unit": unit,
            "values": ft.get("values") or [],
        })
    sel = int(cond.attrib.get("value", "0")) if cond is not None else 0
    conditions.append({
        "selection": sel,
        "id": pid,
        "bitLength": int(pdin.attrib.get("bitLength") or 32),
        "fields": fields,
    })

catalog = {
    "device": {
        "vendor": "OPTEX FA",
        "vendor_id": 1076,
        "product": "SA-80T-4IO",
        "product_id": 98305,
        "description": "M18 Cylindrical Thermometer, 0 to +400 °C, IO-Link, 4-byte input / 0-byte output",
        "iodd_version": "V1.1",
        "iodd_release": "2022-01-14",
        "manual": "SA-80_datasheet_7803901.pdf",
    },
    "channel": None,
    "process_input": conditions[0] if conditions else {"bitLength": 32, "fields": []},
    "process_input_conditions": conditions,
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
    print(f"{it['index']:>4}/{it['sub']} {it['access']} {it['kind']:<5} {it['label']!r} grad={it['gradient']} unit={it['unit']!r} def={it['default']!r} range={it['range']} vals={len(it['values'] or [])}")
