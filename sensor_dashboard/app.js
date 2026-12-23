/* OPTEX multi-sensor dashboard – front-end (ZA-BL150 + CD2S-50) */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  // ---------------------------------------------------------------- helpers
  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function decimals(scale) {
    if (scale === 0.1) return 1;
    if (scale === 0.01) return 2;
    if (scale === 0.001) return 3;
    return 0;
  }
  function itemScale(it) {
    const g = it.gradient || 0;
    return (g && g !== 1) ? g : 1;
  }
  function fmtDuration(sec) {
    if (sec == null || isNaN(sec)) return "—";
    sec = Math.max(0, Math.round(sec));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return h + " h " + String(m).padStart(2, "0") + " m " + String(s).padStart(2, "0") + " s";
  }
  function fmtClock(ts) {
    if (!ts) return "—";
    return new Date(ts * 1000).toLocaleTimeString();
  }
  function paramObj(key) {
    return state && state.params ? state.params[key] : null;
  }
  function paramText(key, fallback) {
    const p = paramObj(key);
    if (!p) return fallback || "…";
    if (p.error) return "—";
    return p.text != null ? p.text : "—";
  }
  function paramDuration(key) {
    const p = paramObj(key);
    if (!p || p.error || p.value == null) return "—";
    return fmtDuration(p.value);
  }
  function toast(msg, cls) {
    const t = $("toast");
    t.textContent = msg;
    t.className = "toast " + (cls || "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.className = "toast hidden"; }, 5000);
  }

  // ---------------------------------------------------------------- sensor UI
  const LIVE_IDENTITY_ITEMS = [
    { key: "live/product", index: 0, sub: 1, idxLabel: "ISDU 0x12", var_id: "identity", var_name: "Product Name",
      name: "Product Name", label: "Product Name", desc: "Product name read from the sensor identity.",
      access: "ro", kind: "string", bits: 0, range: null, values: [], default: null,
      gradient: 0, unit: "", displayFormat: "", fixedLength: 0,
      group: "Device identity (read-only)", liveField: "product", synthetic: true },
    { key: "live/serial", index: 0, sub: 2, idxLabel: "ISDU 0x15", var_id: "identity", var_name: "Serial Number",
      name: "Serial Number", label: "Serial Number", desc: "Serial number read from the sensor identity.",
      access: "ro", kind: "string", bits: 0, range: null, values: [], default: null,
      gradient: 0, unit: "", displayFormat: "", fixedLength: 0,
      group: "Device identity (read-only)", liveField: "serial", synthetic: true },
    { key: "live/hardware", index: 0, sub: 3, idxLabel: "ISDU 0x16", var_id: "identity", var_name: "Hardware Revision",
      name: "Hardware Revision", label: "Hardware Revision", desc: "Hardware revision read from the sensor identity.",
      access: "ro", kind: "string", bits: 0, range: null, values: [], default: null,
      gradient: 0, unit: "", displayFormat: "", fixedLength: 0,
      group: "Device identity (read-only)", liveField: "hardware", synthetic: true },
    { key: "live/firmware", index: 0, sub: 4, idxLabel: "ISDU 0x17", var_id: "identity", var_name: "Firmware Revision",
      name: "Firmware Revision", label: "Firmware Revision", desc: "Firmware revision read from the sensor identity.",
      access: "ro", kind: "string", bits: 0, range: null, values: [], default: null,
      gradient: 0, unit: "", displayFormat: "", fixedLength: 0,
      group: "Device identity (read-only)", liveField: "firmware", synthetic: true }
  ];

  const ZA_MENU_ITEMS = [
    { code: "P1", label: "NO, NC", keys: ["61/1"] },
    { code: "P2", label: "Response Time", keys: ["64/2"] },
    { code: "P3", label: "Delay Mode", keys: ["130/1"] },
    { code: "P4", label: "Delay Time", keys: ["130/2"] },
    { code: "P5", label: "Tolerance", keys: ["66/1"] },
    { code: "P6", label: "Sensitivity", keys: ["64/3"] },
    { code: "P7", label: "Input", keys: ["96/0"] },
    { code: "P8", label: "ECO", keys: ["192/3"] },
    { code: "C1", label: "Applications", keys: ["64/1"] },
    { code: "C2-J1", label: "Peak Distance", keys: ["180/1"] },
    { code: "C2-J2", label: "Bottom Distance", keys: ["180/2"] },
    { code: "C3", label: "Zero-set Teach", keys: ["64/4"] },
    { code: "C4", label: "Zero-set → Zero Offset", keys: ["65/0"] },
    { code: "C5", label: "Hysteresis", keys: ["61/3"] },
    { code: "C6-G1", label: "Cycle Offset", keys: ["93/1"] },
    { code: "C6-G2", label: "Lower Limit", keys: ["93/2"] },
    { code: "C6-G3", label: "Upper Limit", keys: ["93/3"] },
    { code: "C6-G4", label: "Hysteresis", keys: ["93/4"] },
    { code: "C6-G5", label: "Direction", keys: ["93/5"] },
    { code: "C6-G6", label: "Edge Hold", keys: ["180/3"] },
    { code: "C7-N1", label: "Count", keys: ["180/4"] },
    { code: "C7-N2", label: "Count Threshold", keys: ["67/2"] },
    { code: "C8", label: "Display", keys: ["192/1"] },
    { code: "C9", label: "NPN/PNP", keys: ["131/0"] },
    { code: "CA", label: "Language", keys: ["192/2"] },
    { code: "CB", label: "OUT1 Function", keys: ["67/1"] },
    { code: "CC", label: "Threshold1 (OUT1 SP1)", keys: ["60/1"] },
    { code: "CD", label: "Threshold2 (OUT1 SP2)", keys: ["60/2"] },
    { code: "CE", label: "Threshold: Transparent", keys: ["66/2"] },
    { code: "E1", label: "Maintenance Days", keys: ["160/0"] },
    { code: "E2", label: "Maintenance Event", keys: ["161/0"] },
    { code: "E3", label: "Laser Lifetime", keys: ["162/0"] },
    { code: "E4", label: "Laser Lifetime Event", keys: ["163/0"] },
    { code: "E5", label: "Total Operating Time", keys: ["190/1"] },
    { code: "E6", label: "Operating Time", keys: ["190/2"] },
    { code: "E7", label: "Laser Operating Time", keys: ["190/3"] },
    { code: "E8", label: "Temperature", keys: ["191/1"] },
    { code: "E9", label: "Input Voltage", keys: ["191/2"] },
    { code: "EA", label: "Lower Limit", keys: ["16512/1"] },
    { code: "EB", label: "Upper Limit", keys: ["16512/2"] },
    { code: "EC", label: "Product Name", keys: ["live/product"] },
    { code: "ED", label: "Serial Number", keys: ["live/serial"] },
    { code: "EE", label: "Hardware Revision", keys: ["live/hardware"] },
    { code: "EF", label: "Firmware Revision", keys: ["live/firmware"] },
    { code: "F0", label: "Error", keys: ["205/0"] },
    { code: "F1", label: "Transmission Rate", keys: ["193/0"] },
    { code: "U1", label: "Teach Mode", keys: ["63/2"] },
    { code: "U2", label: "Threshold1 (OUT2 SP1)", keys: ["62/1"] },
    { code: "U3", label: "Threshold2 (OUT2 SP2)", keys: ["62/2"] },
    { code: "U4", label: "NO, NC (OUT2)", keys: ["63/1"] },
    { code: "U5", label: "Delay Mode (OUT2)", keys: ["132/1"] },
    { code: "U6", label: "Delay Time (OUT2)", keys: ["132/2"] },
    { code: "U7", label: "Hysteresis (OUT2)", keys: ["63/3"] },
    { code: "U8", label: "OUT2 Function", keys: ["68/1"] },
    { code: "U9-R1", label: "OUT2 Count", keys: ["180/5"] },
    { code: "U9-R2", label: "Count Threshold (OUT2)", keys: ["68/2"] }
  ];

  const CD2S_MENU_ITEMS = [
    // A. Measurement setting
    { code: "A1", label: "Sampling period", keys: ["4368/0"] },
    { code: "A2", label: "Moving average", keys: ["4373/0"] },
    { code: "A3", label: "Median filter", keys: ["4374/0"] },
    { code: "A4", label: "Measurement direction", keys: ["4375/0"] },
    { code: "A5", label: "Measured value offset", keys: ["4376/0"] },
    { code: "A6", label: "Mask Near", keys: ["4367/1"] },
    { code: "A7", label: "Mask Far", keys: ["4367/2"] },
    { code: "A8", label: "Error Mode", keys: ["4379/0"] },
    { code: "A9", label: "Set Clamp Value", keys: ["4378/0"] },
    { code: "A10", label: "Error Hold Time", keys: ["4377/0"] },
    { code: "A11", label: "Span Teach", keys: ["4381/0"] },
    { code: "A12", label: "Peak Select", keys: ["4369/0"] },
    { code: "A13", label: "Peak Selection Threshold", keys: ["4397/0"] },
    // B. Digital Output 1
    { code: "B1", label: "Output 1 Mode", keys: ["61/2"] },
    { code: "B2", label: "Teach 1 Auto", keys: ["2/0"] },
    { code: "B3", label: "Threshold 1 (SSC.1 SP1)", keys: ["60/1"] },
    { code: "B4", label: "Teach 2 Auto", keys: ["2/0"] },
    { code: "B5", label: "Threshold 2 (SSC.1 SP2)", keys: ["60/2"] },
    { code: "B6", label: "Output 1 Mode (Logic)", keys: ["61/1"] },
    { code: "B7", label: "Delay Timer", keys: ["1085/0"] },
    { code: "B8", label: "Timer Set", keys: ["1087/0"] },
    { code: "B9", label: "Hysteresis", keys: ["61/3"] },
    { code: "B10", label: "Tolerance", keys: ["4371/0"] },
    // C. Analog output
    { code: "C1", label: "Analog Output", keys: ["121/0"] },
    { code: "C3", label: "4 mA Manual / Teach", keys: ["630/1"] },
    { code: "C5", label: "20 mA Manual / Teach", keys: ["630/2"] },
    { code: "C7", label: "0 V Manual / Teach", keys: ["630/1"] },
    { code: "C9", label: "10 V Manual / Teach", keys: ["630/2"] },
    // D. Input
    { code: "D1", label: "Input Function", keys: ["122/0"] },
    { code: "D4", label: "Input Mode (Pin 5 logic)", keys: ["1093/0"] },
    { code: "D5", label: "Pin 5 debouncing", keys: ["4400/0"] },
    // E. Device
    { code: "E1", label: "Reset Factory Settings", keys: ["2/0"] },
    { code: "E2", label: "Save Customer Settings", keys: ["2/0"] },
    { code: "E3", label: "Apply Customer Settings", keys: ["2/0"] },
    { code: "E4", label: "Reset Calibration", keys: ["2/0"] },
    { code: "E5", label: "Language", keys: ["234/4"] },
    { code: "E6", label: "Display Off Time", keys: ["234/2"] },
    { code: "E7", label: "Display Brightness", keys: ["234/1"] },
    { code: "E8", label: "Rotate Display", keys: ["234/3"] },
    { code: "E11", label: "Decimal Places", keys: ["234/5"] },
    // G. Information
    { code: "G1", label: "Model Number", keys: ["live/product"] },
    { code: "G2", label: "Serial Number", keys: ["live/serial"] },
    { code: "G3", label: "Firmware Version", keys: ["live/firmware"] },
    { code: "G4", label: "Sensor Operating Hours", keys: ["190/1"] },
    { code: "G5", label: "Laser Operating Hours", keys: ["190/2"] },
    { code: "G6", label: "Internal Temperature", keys: ["153/1"] },
    { code: "G7", label: "Error Counter", keys: ["4390/1"] },
    { code: "G8", label: "Error History", keys: ["4389/1"] },
    // Output 2 (IO-Link only)
    { code: "U1", label: "Mode (SSC.2)", keys: ["63/2"] },
    { code: "U2", label: "Threshold 1 (SSC.2 SP1)", keys: ["62/1"] },
    { code: "U3", label: "Threshold 2 (SSC.2 SP2)", keys: ["62/2"] },
    { code: "U4", label: "Logic (SSC.2)", keys: ["63/1"] },
    { code: "U5", label: "Timer mode (SSC.2)", keys: ["1086/0"] },
    { code: "U6", label: "Timer setup (SSC.2)", keys: ["1088/0"] },
    { code: "U7", label: "Hysteresis (SSC.2)", keys: ["63/3"] },
    { code: "U8", label: "Tolerance (SSC.2)", keys: ["4372/0"] }
  ];

  const SA_MENU_ITEMS = [
    { code: "U1", label: "Upper Limit", keys: ["67/0"] },
    { code: "L1", label: "Lower Limit", keys: ["68/0"] },
    { code: "E1", label: "Emissivity", keys: ["64/0"] },
    { code: "E2", label: "Emissivity Teaching (Target Temp.)", keys: ["66/0"] },
    { code: "R1", label: "Response Time", keys: ["65/0"] },
    { code: "T0", label: "Timer Function", keys: ["128/0"] },
    { code: "T1", label: "One Shot Timer", keys: ["129/0"] },
    { code: "T2", label: "On Delay Timer", keys: ["130/0"] },
    { code: "T3", label: "Off Delay Timer", keys: ["131/0"] },
    { code: "A1", label: "Alarm Selection", keys: ["132/0"] },
    { code: "A2", label: "Alarm Hysteresis", keys: ["133/0"] },
    { code: "P1", label: "Process Data Selection", keys: ["192/0"] },
    { code: "M1", label: "Predicted Maintenance Days", keys: ["160/0"] },
    { code: "M2", label: "Maintenance Event Hours", keys: ["161/0"] },
    { code: "M3", label: "Operating Time", keys: ["162/0"] },
    { code: "TS", label: "Teaching Status", keys: ["193/0"] },
    { code: "C1", label: "System Command", keys: ["2/0"] },
    { code: "L2", label: "Device Access Locks", keys: ["12/0"] },
    { code: "G1", label: "Model Number", keys: ["live/product"] },
    { code: "G2", label: "Serial Number", keys: ["live/serial"] },
    { code: "G3", label: "Hardware Revision", keys: ["live/hardware"] },
    { code: "G4", label: "Firmware Revision", keys: ["live/firmware"] }
  ];

  const SENSOR_UI = {
    za_bl150: {
      title: "OPTEX ZA-BL150",
      short: "ZA-BL150",
      productId: 20722,
      measureDecimals: 1,
      defaultRange: [-170, 170],
      rangeKeys: ["16512/1", "16512/2"],
      groupOrder: [
        "Identification tags", "Teach", "Output 1 — SSC.1", "Output 2 — SSC.2",
        "Common settings", "Device commands", "Edge detection", "Timers", "Analog output",
        "Maintenance", "Monitoring / device", "Diagnostics / identity",
        "Process data descriptor", "Device identity (read-only)"
      ],
      menuItems: ZA_MENU_ITEMS,
      monitor: [
        { label: "Temperature", text: () => paramText("191/1") },
        { label: "Input voltage", text: () => paramText("191/2") },
        { label: "Total operating time", text: () => paramDuration("190/1") },
        { label: "Operating time", text: () => paramDuration("190/2") },
        { label: "Laser operating time", text: () => paramDuration("190/3") },
        { label: "Maintenance days left", text: () => paramText("160/0") },
        { label: "Laser lifetime left", text: () => paramText("162/0") },
        { label: "Peak distance", text: () => paramText("180/1") },
        { label: "Bottom distance", text: () => paramText("180/2") },
        { label: "Edge hold", text: () => paramText("180/3") },
        { label: "Count / OUT2 count", text: () => {
            const a = paramObj("180/4"), b = paramObj("180/5");
            return (a && a.value != null ? a.value : "—") + " / " + (b && b.value != null ? b.value : "—");
          } },
        { label: "Zero offset", text: () => paramText("65/0") }
      ],
      chips: (l, noSensor, chName) => {
        if (noSensor) return [
          { text: "SSC.1 —", cls: "off" }, { text: "SSC.2 —", cls: "off" },
          { text: "Laser —", cls: "off" }, { text: "No sensor on " + chName, cls: "err" }
        ];
        const devCls = l.device_status_code === 0 ? "on" : (l.device_status_code === 3 ? "warn" : "err");
        return [
          { text: "SSC.1 " + (l.ssc1 ? "High" : "Low"), cls: l.ssc1 ? "on" : "off" },
          { text: "SSC.2 " + (l.ssc2 ? "High" : "Low"), cls: l.ssc2 ? "on" : "off" },
          { text: "Laser " + (l.laser ? "ON" : "OFF"), cls: l.laser ? "on" : "off" },
          { text: "Device: " + (l.device_status_text || "—"), cls: devCls }
        ];
      },
      manualId: "za_bl150"
    },
    cd2s50: {
      title: "OPTEX CD2S-50",
      short: "CD2S-50",
      productId: 77832,
      measureDecimals: 3,
      defaultRange: [-15, 15],
      rangeKeys: ["16512/1", "16512/2"],
      groupOrder: [
        "Identification tags", "Teach", "Output 1 — SSC.1", "Output 2 — SSC.2",
        "Measurement settings", "Analog output", "Display settings", "Input / Pin 5",
        "Common settings", "Device commands", "Monitoring / device", "Diagnostics / identity",
        "Process data descriptor", "Device identity (read-only)"
      ],
      menuItems: CD2S_MENU_ITEMS,
      monitor: [
        { label: "Temperature", text: () => paramText("153/1") },
        { label: "Signal level", text: () => paramText("175/0") },
        { label: "Exposure time", text: () => paramText("177/0") },
        { label: "Peak width", text: () => paramText("4384/0") },
        { label: "Sensor operating hours", text: () => paramText("190/1") },
        { label: "Laser operating hours", text: () => paramText("190/2") },
        { label: "Distance to object", text: () => paramText("229/1") },
        { label: "Distance qualifier", text: () => paramText("229/2") },
        { label: "Max temperature (all time)", text: () => paramText("153/2") },
        { label: "Min temperature (all time)", text: () => paramText("153/3") },
        { label: "Pin 5 input state", text: () => paramText("226/1") },
        { label: "Signal level threshold", text: () => paramText("176/0") }
      ],
      chips: (l, noSensor, chName) => {
        if (noSensor) return [
          { text: "SSC.1 —", cls: "off" }, { text: "SSC.2 —", cls: "off" },
          { text: "No sensor on " + chName, cls: "err" }
        ];
        return [
          { text: "SSC.1 " + (l.ssc1 ? "High" : "Low"), cls: l.ssc1 ? "on" : "off" },
          { text: "SSC.2 " + (l.ssc2 ? "High" : "Low"), cls: l.ssc2 ? "on" : "off" },
          { text: "Peak error", cls: l.peak_error ? "err" : "off" },
          { text: "Signal level warning", cls: l.signal_level_warning ? "warn" : "off" },
          { text: "Peak height warning", cls: l.peak_height_warning ? "warn" : "off" },
          { text: "Peak shape warning", cls: l.peak_shape_warning ? "warn" : "off" },
          { text: "Interference warning", cls: l.interference_warning ? "warn" : "off" },
          { text: "Exposure time warning", cls: l.exposure_time_warning ? "warn" : "off" }
        ];
      },
      manualId: "cd2s50"
    },
    sa80t4io: {
      title: "OPTEX SA-80T-4IO",
      short: "SA-80T-4IO",
      productId: 98305,
      measureDecimals: 1,
      measureUnit: "°C",
      defaultRange: [0, 400],
      rangeFn: (l) => (l.measurement_unit === "°F" ? [32, 752] : [0, 400]),
      groupOrder: [
        "Measurement settings", "Alarm settings", "Timer settings",
        "Process data settings", "Maintenance", "Device commands",
        "Monitoring / device", "Device identity (read-only)"
      ],
      menuItems: SA_MENU_ITEMS,
      monitor: [
        { label: "Alarm Upper Limit", text: () => paramText("67/0") },
        { label: "Alarm Lower Limit", text: () => paramText("68/0") },
        { label: "Emissivity", text: () => paramText("64/0") },
        { label: "Response time", text: () => paramText("65/0") },
        { label: "Emissivity teaching temp.", text: () => paramText("66/0") },
        { label: "Timer function", text: () => paramText("128/0") },
        { label: "On delay timer", text: () => paramText("130/0") },
        { label: "Off delay timer", text: () => paramText("131/0") },
        { label: "One shot timer", text: () => paramText("129/0") },
        { label: "Alarm selection", text: () => paramText("132/0") },
        { label: "Alarm hysteresis", text: () => paramText("133/0") },
        { label: "Process data selection", text: () => paramText("192/0") },
        { label: "Predicted maintenance days", text: () => paramText("160/0") },
        { label: "Maintenance event hours", text: () => paramText("161/0") },
        { label: "Operating time", text: () => paramText("162/0") },
        { label: "Teaching status", text: () => paramText("193/0") }
      ],
      chips: (l, noSensor, chName) => {
        if (noSensor) return [{ text: "No sensor on " + chName, cls: "err" }];
        const t = paramObj("193/0");
        const teachTxt = t ? (t.error ? "—" : t.text) : "…";
        return [
          { text: "Alarm Output " + (l.output_state ? "ON" : "OFF"), cls: l.output_state ? "warn" : "off" },
          { text: (l.secondary_label || "Peak / Valley") + ": " + (l.secondary_text || "—"), cls: "off" },
          { text: "Teaching: " + teachTxt, cls: t && t.raw === 0 ? "on" : "off" }
        ];
      },
      manualId: "sa80t4io"
    }
  };

  let sensors = [];
  let currentSensor = null;
  let catalog = null;
  let itemsByKey = {};
  let rowRefs = {};
  let state = null;
  let activeTab = "menu";
  let searchText = "";
  let groupValue = "";
  let toastTimer = null;

  // ------------------------------------------------------------------ sensors
  function populateSensorSelect(filter) {
    const sel = $("sensorSelect");
    const q = (filter || "").trim().toLowerCase();
    sel.innerHTML = "";
    const list = sensors.filter((s) => {
      const hay = (s.name + " " + s.short + " " + s.id + " " + (s.description || "")).toLowerCase();
      return !q || hay.includes(q);
    });
    list.forEach((s) => {
      const o = document.createElement("option");
      o.value = s.id;
      o.textContent = s.name + (s.channel != null ? " · CH " + s.channel : " · CH auto");
      sel.appendChild(o);
    });
    if (list.some((s) => s.id === currentSensor)) sel.value = currentSensor;
    else if (list.length) sel.value = list[0].id;
  }

  async function loadSensors() {
    const r = await fetch("/api/sensors", { cache: "no-store" });
    sensors = await r.json();
    const wanted = new URLSearchParams(location.search).get("sensor");
    currentSensor = (wanted && sensors.some((s) => s.id === wanted)) ? wanted : (sensors[0] && sensors[0].id);
    $("sensorSearch").value = "";
    populateSensorSelect("");
    $("sensorSelect").value = currentSensor;
    await setSensor(currentSensor);
  }

  async function setSensor(sid) {
    if (!SENSOR_UI[sid]) return;
    currentSensor = sid;
    $("sensorSelect").value = sid;
    $("sensorTitle").textContent = SENSOR_UI[sid].title;
    document.title = SENSOR_UI[sid].title + " · Sensor Dashboard";
    const url = new URL(location.href);
    url.searchParams.set("sensor", sid);
    history.replaceState(null, "", url);
    try {
      await fetch("/api/select", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sensor: sid })
      });
    } catch (e) { /* state polling will retry */ }
    await loadCatalog(sid);
    await refreshState();
  }

  // ------------------------------------------------------------------ catalog
  async function loadCatalog(sid) {
    state = null;
    itemsByKey = {};
    rowRefs = {};
    const r = await fetch("/api/catalog?sensor=" + encodeURIComponent(sid), { cache: "no-store" });
    const cat = await r.json();
    if (sid !== currentSensor) return;
    catalog = cat;
    const cfg = SENSOR_UI[sid];
    catalog.items.forEach((it) => { it.key = it.index + "/" + it.sub; itemsByKey[it.key] = it; });
    LIVE_IDENTITY_ITEMS.forEach((it) => {
      const cp = Object.assign({}, it);
      if (!itemsByKey[cp.key]) { catalog.items.push(cp); itemsByKey[cp.key] = cp; }
    });
    const order = cfg.groupOrder;
    catalog.items.sort((a, b) => {
      const ga = order.indexOf(a.group), gb = order.indexOf(b.group);
      if (ga !== gb) return (ga < 0 ? 99 : ga) - (gb < 0 ? 99 : gb);
      if (a.index !== b.index) return a.index - b.index;
      return a.sub - b.sub;
    });

    const sel = $("groupFilter");
    sel.innerHTML = '<option value="">All groups</option>';
    const groups = [];
    catalog.items.forEach((it) => { if (!groups.includes(it.group)) groups.push(it.group); });
    groups.forEach((g) => {
      const o = document.createElement("option");
      o.value = g; o.textContent = g;
      sel.appendChild(o);
    });
    groupValue = "";
    searchText = "";
    $("search").value = "";

    cfg.menuItems.forEach((entry) => {
      entry.keys.forEach((k) => {
        const it = itemsByKey[k];
        if (!it) { console.warn("Setting-menu mapping: unknown catalog key " + k + " for " + sid); return; }
        it.inMenu = true;
        if (!it.menuCodes) it.menuCodes = [];
        const tag = entry.code + " " + entry.label;
        if (!it.menuCodes.includes(tag)) it.menuCodes.push(tag);
      });
    });

    buildMonitor(cfg);
    buildTable();
    updateManualBlocks();
    applyFilters();
  }

  function buildMonitor(cfg) {
    const grid = $("readingGrid");
    grid.innerHTML = "";
    cfg.monitor.forEach((m, i) => {
      const d = document.createElement("div");
      d.className = "reading";
      d.innerHTML = "<span>" + esc(m.label) + "</span><b id=\"mon_" + i + "\">—</b>";
      grid.appendChild(d);
    });
  }

  function renderMonitor(cfg) {
    cfg.monitor.forEach((m, i) => {
      const el = $("mon_" + i);
      if (el) el.textContent = m.text();
    });
  }

  // ------------------------------------------------------------------ table
  function numericRange(it) {
    const sc = itemScale(it);
    const rng = it.range || {};
    const hasMin = typeof rng.min === "number", hasMax = typeof rng.max === "number";
    return {
      min: hasMin ? rng.min * sc : null,
      max: hasMax ? rng.max * sc : null,
      step: it.kind === "float" ? 0.01 : sc
    };
  }

  function fmtNum(v, sc) {
    if (v == null) return "—";
    if (sc && sc !== 1) return (v * sc).toFixed(decimals(sc));
    return String(v);
  }

  function isNumericControl(it) {
    if (it.kind === "bool" || it.kind === "string" || it.kind === "octets" || it.kind === "array") return false;
    if (it.range && (it.range.min != null || it.range.max != null)) return true;
    return !(it.values && it.values.length);
  }

  function rangeHtml(it) {
    let html = "";
    const sc = itemScale(it);
    const rng = it.range || {};
    if (rng.min != null || rng.max != null) {
      const u = it.unit ? " " + it.unit : "";
      html += '<div class="range-text">' + esc(fmtNum(rng.min, sc)) + " – " + esc(fmtNum(rng.max, sc)) + esc(u) + "</div>";
    }
    if (it.values && it.values.length && !isNumericControl(it)) {
      html += '<div class="opt-text">' + it.values.map((v) => esc(v.name || v.value)).join(" · ") + "</div>";
    }
    if (it.kind === "string") {
      html += '<div class="opt-text">text' + (it.fixedLength ? " (max " + it.fixedLength + ")" : "") + "</div>";
    }
    if (it.kind === "octets") {
      html += '<div class="opt-text">octets' + (it.fixedLength ? " (" + it.fixedLength + " bytes)" : "") + "</div>";
    }
    if (it.poll === false) {
      html += '<div class="opt-text">' + esc(it.unsupported_reason || "not readable over ISDU") + "</div>";
    }
    return html || '<span class="muted">—</span>';
  }

  function controlHtml(it) {
    if (it.access !== "rw" && it.access !== "wo") return "";
    if (it.poll === false || it.kind === "array" || it.kind === "octets") return "";
    const id = "in_" + it.index + "_" + it.sub;
    if (it.kind === "string") {
      return '<div class="inp-wrap"><input type="text" id="' + id + '" data-key="' + it.key + '" placeholder="text" maxlength="' + (it.fixedLength || 32) + '">' +
        '<button class="btn btn-primary btn-sm" data-write="' + it.key + '">Write</button><div class="write-msg" id="msg_' + it.index + '_' + it.sub + '"></div></div>';
    }
    if (it.kind === "bool") {
      return '<div class="inp-wrap"><select id="' + id + '" data-key="' + it.key + '"><option value="0">Off</option><option value="1">On</option></select>' +
        '<button class="btn btn-primary btn-sm" data-write="' + it.key + '">Write</button><div class="write-msg" id="msg_' + it.index + '_' + it.sub + '"></div></div>';
    }
    if (isNumericControl(it)) {
      const r = numericRange(it);
      let attrs = "";
      if (r.min != null) attrs += ' min="' + r.min + '"';
      if (r.max != null) attrs += ' max="' + r.max + '"';
      attrs += ' step="' + r.step + '"';
      return '<div class="inp-wrap"><input type="number" id="' + id + '" data-key="' + it.key + '"' + attrs + '>' +
        (it.unit ? '<span class="inp-unit">' + esc(it.unit) + "</span>" : "") +
        '<button class="btn btn-primary btn-sm" data-write="' + it.key + '">Write</button><div class="write-msg" id="msg_' + it.index + '_' + it.sub + '"></div></div>';
    }
    const ph = it.access === "wo" ? '<option value="">Select command…</option>' : "";
    const opts = (it.values || []).map((v) => '<option value="' + esc(v.value) + '">' + esc(v.name || v.value) + "</option>").join("");
    return '<div class="inp-wrap"><select id="' + id + '" data-key="' + it.key + '">' + ph + opts + "</select>" +
      '<button class="btn btn-primary btn-sm" data-write="' + it.key + '">Write</button><div class="write-msg" id="msg_' + it.index + '_' + it.sub + '"></div></div>';
  }

  function buildTable() {
    const body = $("paramBody");
    body.innerHTML = "";
    let lastGroup = null;
    catalog.items.forEach((it) => {
      if (it.group !== lastGroup) {
        const gr = document.createElement("tr");
        gr.className = "group-row";
        gr.dataset.group = it.group;
        gr.innerHTML = '<td colspan="6">' + esc(it.group) + "</td>";
        body.appendChild(gr);
        lastGroup = it.group;
      }
      const tr = document.createElement("tr");
      tr.dataset.key = it.key;
      tr.dataset.access = it.access;
      tr.dataset.menu = it.inMenu ? "1" : "0";
      tr.dataset.search = (it.label + " " + it.var_name + " " + it.name + " " + (it.desc || "") + " " + it.index + " " + it.sub + " " + it.key + " " + (it.menuCodes || []).join(" ")).toLowerCase();
      const label = it.label || it.var_name;
      const def = it.default != null && it.default !== "" ? String(it.default) : "—";
      const badge = it.access === "rw"
        ? '<span class="badge badge-rw">Writable</span>'
        : (it.access === "wo"
          ? '<span class="badge badge-rw">Command</span>'
          : '<span class="badge badge-ro">Read-only</span>');
      const menuTags = (it.menuCodes || []).map((c) =>
        '<span class="p-idx">' + esc(c) + "</span>").join(" ");
      const idxText = it.idxLabel || ("#" + it.index + "." + it.sub);
      tr.innerHTML =
        '<td><div class="p-name">' + esc(label) +
        '<span class="p-idx">' + esc(idxText) + "</span>" + menuTags + "</div></td>" +
        '<td><div class="val none" data-val="' + it.key + '">reading…</div></td>' +
        "<td>" + badge + "</td>" +
        "<td>" + rangeHtml(it) + "</td>" +
        '<td><span class="default-text">' + esc(def) + "</span></td>" +
        "<td>" + controlHtml(it) + "</td>";
      body.appendChild(tr);
      rowRefs[it.key] = {
        tr: tr,
        val: tr.querySelector('[data-val="' + it.key + '"]'),
        msg: tr.querySelector("#msg_" + it.index + "_" + it.sub),
        input: tr.querySelector("#in_" + it.index + "_" + it.sub)
      };
      if (rowRefs[it.key].input) {
        const inp = rowRefs[it.key].input;
        inp.addEventListener("input", () => { inp.dataset.dirty = "1"; inp.classList.add("dirty"); });
        inp.addEventListener("change", () => { inp.dataset.dirty = "1"; inp.classList.add("dirty"); });
      }
    });

    body.querySelectorAll("[data-write]").forEach((btn) => {
      btn.addEventListener("click", () => doWrite(btn.dataset.write, btn));
    });
  }

  // ------------------------------------------------------------------ rendering
  function applyFilters() {
    const rows = Array.from($("paramBody").children);
    rows.forEach((tr) => {
      if (tr.classList.contains("group-row")) return;
      const it = itemsByKey[tr.dataset.key];
      const access = tr.dataset.access;
      let tabsOk;
      if (activeTab === "menu") tabsOk = true;
      else if (activeTab === "all") tabsOk = !it.synthetic;
      else if (activeTab === "rw") tabsOk = (access === "rw" || access === "wo") && !it.synthetic;
      else if (activeTab === "manual") tabsOk = true;
      else tabsOk = activeTab === access && !it.synthetic;
      const menuOk = activeTab !== "menu" || tr.dataset.menu === "1";
      const searchOk = !searchText || (tr.dataset.search || "").includes(searchText);
      const grpOk = !groupValue || it.group === groupValue;
      tr.style.display = (tabsOk && menuOk && searchOk && grpOk) ? "" : "none";
    });
    rows.forEach((tr, i) => {
      if (tr.classList.contains("group-row")) {
        let any = false;
        for (let j = i + 1; j < rows.length && !rows[j].classList.contains("group-row"); j++) {
          if (rows[j].style.display !== "none") { any = true; break; }
        }
        tr.style.display = any ? "" : "none";
      }
    });
  }

  function renderInputs() {
    if (!state) return;
    catalog.items.forEach((it) => {
      if (it.access !== "rw") return;
      const ref = rowRefs[it.key];
      if (!ref || !ref.input) return;
      const p = state.params[it.key];
      if (!p || p.raw == null || p.error) return;
      const inp = ref.input;
      if (document.activeElement === inp || inp.dataset.dirty === "1") return;
      if (inp.tagName === "SELECT") {
        inp.value = String(p.raw);
      } else if (it.kind === "string") {
        inp.value = String(p.raw);
      } else if (it.kind === "float") {
        inp.value = String(p.raw);
      } else {
        const sc = itemScale(it);
        inp.value = sc !== 1 ? Number(p.raw * sc).toFixed(decimals(sc)) : String(p.raw);
      }
    });
  }

  function renderValues() {
    if (!state) return;
    const params = state.params || {};
    catalog.items.forEach((it) => {
      const ref = rowRefs[it.key];
      if (!ref) return;
      if (it.liveField) {
        const lv = (state.live || {})[it.liveField];
        ref.val.className = (lv != null && lv !== "") ? "val" : "val none";
        ref.val.textContent = (lv != null && lv !== "") ? String(lv) : "—";
        return;
      }
      if (it.access === "wo" || it.poll === false || it.kind === "array") {
        ref.val.className = "val none";
        ref.val.textContent = "—";
        return;
      }
      const p = params[it.key];
      ref.val.className = "val";
      if (!p) {
        ref.val.textContent = "reading…";
        ref.val.classList.add("none");
        return;
      }
      if (p.error) {
        ref.val.textContent = "—";
        ref.val.classList.add("none");
        return;
      }
      ref.val.textContent = p.text != null ? p.text : "—";
    });
  }

  function renderLive() {
    if (!state) return;
    const cfg = SENSOR_UI[currentSensor];
    if (!cfg) return;
    const l = state.live || {};
    const m = (state.meta && state.meta.master) || {};
    const chNo = m.port_no != null ? m.port_no : (state.meta && state.meta.channel) || 0;
    const chName = "CH " + chNo.toString(16).toUpperCase() + " (" + chNo + ")";
    const noSensor = l.ok && l.sensor_present === false;
    const conn = $("conn");
    if (l.ok) {
      if (noSensor) {
        conn.textContent = "No sensor on " + chName;
        conn.className = "pill pill-off";
      } else {
        conn.textContent = "Sensor online";
        conn.className = "pill pill-on";
      }
    } else {
      conn.textContent = l.error ? "Master offline" : "Connecting…";
      conn.className = "pill pill-off";
    }
    $("updated").textContent = l.ts ? fmtClock(l.ts) : "—";

    const big = $("m_value");
    const unit = l.measurement_unit || cfg.measureUnit || "mm";
    if (l.measurement_mm != null) {
      big.textContent = Number(l.measurement_mm).toFixed(cfg.measureDecimals) + " " + unit;
      big.className = "measure-value";
    } else if (noSensor) {
      big.textContent = "No sensor on " + chName;
      big.className = "measure-value special";
    } else {
      big.textContent = l.measurement_text || "—";
      big.className = "measure-value special";
    }
    if (noSensor) {
      $("m_meta").textContent = "no sensor on " + chName;
    } else if (l.ok) {
      $("m_meta").textContent = l.device_status_text || "";
    } else {
      $("m_meta").textContent = l.error || "waiting for the sensor…";
    }

    const pd = state.params || {};
    let lo, hi;
    if (cfg.rangeFn) {
      const rr = cfg.rangeFn(l);
      lo = rr[0]; hi = rr[1];
    } else {
      const kLow = cfg.rangeKeys[0], kHigh = cfg.rangeKeys[1];
      const lowP = pd[kLow], highP = pd[kHigh];
      lo = lowP && lowP.value != null ? lowP.value : cfg.defaultRange[0];
      hi = highP && highP.value != null ? highP.value : cfg.defaultRange[1];
    }
    if (!(hi > lo)) { lo = cfg.defaultRange[0]; hi = cfg.defaultRange[1]; }
    $("r_min").textContent = Number(lo).toFixed(cfg.measureDecimals) + " " + unit;
    $("r_max").textContent = Number(hi).toFixed(cfg.measureDecimals) + " " + unit;
    const marker = $("r_marker"), fill = $("r_fill");
    if (l.measurement_mm == null) {
      marker.style.display = "none"; fill.style.width = "0%";
    } else {
      const pct = Math.max(0, Math.min(100, ((l.measurement_mm - lo) / (hi - lo)) * 100));
      marker.style.display = "";
      marker.style.left = pct + "%";
      fill.style.width = pct + "%";
    }

    const chips = cfg.chips(l, noSensor, chName);
    $("signal_chips").innerHTML = chips.map((c) =>
      '<span class="chip ' + esc(c.cls) + '">' + esc(c.text) + "</span>").join("");

    // identity
    $("id_vendor").textContent = (l.vendor || "-") + (l.vendor_text ? "  (" + l.vendor_text + ")" : "");
    $("id_product_function").textContent = l.product_text || "-";
    $("id_product_id").textContent = l.product_id || String(cfg.productId);
    $("id_tag").textContent = l.application_tag || "-";
    $("id_product").textContent = (l.product || cfg.short) + "  (ID " + cfg.productId + ")";
    $("id_serial").textContent = l.serial || "…";
    $("id_versions").textContent = (l.hardware != null ? "HW " + l.hardware : "HW —") + " / " + (l.firmware != null ? "FW " + l.firmware : "FW —");

    renderMonitor(cfg);

    // notices
    const notice = $("notice");
    if (!l.ok) {
      notice.className = "notice";
      notice.innerHTML = "<b>No connection to the IO-Link master.</b> " + esc(l.error || "") +
        " — check the master at " + esc((m.host || "—") + ":" + (m.port || 502)) + ".";
    } else if (noSensor) {
      notice.className = "notice warn";
      notice.innerHTML = "<b>No sensor connected on " + esc(chName) + ".</b>";
    } else if (l.error_flag) {
      notice.className = "notice warn";
      const code = l.master_error_code != null ? "0x" + Number(l.master_error_code).toString(16).toUpperCase().padStart(4, "0") : "—";
      notice.innerHTML = "<b>Master error " + esc(code) + ".</b> Power-cycle the UR-ES16DT master.";
    } else {
      notice.className = "notice hidden";
      notice.innerHTML = "";
    }
  }

  function render() {
    renderLive();
    renderValues();
    renderInputs();
  }

  // ------------------------------------------------------------------ write
  async function doWrite(key, btn) {
    const it = itemsByKey[key];
    const ref = rowRefs[key];
    if (!it || !ref || !ref.input) return;
    const rawVal = ref.input.value;
    if (rawVal === "" || rawVal == null) {
      showMsg(key, it.access === "wo" ? "Select a command first" : "Enter a value first", "err");
      return;
    }
    let value = rawVal;
    if (it.kind === "bool" || isNumericControl(it)) {
      value = Number(rawVal);
      if (!isFinite(value)) { showMsg(key, "Invalid number", "err"); return; }
      if (it.kind === "uint" || it.kind === "int") {
        const r = numericRange(it);
        if (r.min != null && value < r.min) { showMsg(key, "Minimum is " + r.min, "err"); return; }
        if (r.max != null && value > r.max) { showMsg(key, "Maximum is " + r.max, "err"); return; }
      }
    }
    btn.disabled = true;
    showMsg(key, "Writing…", "");
    try {
      const r = await fetch("/api/write", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sensor: currentSensor, index: it.index, sub: it.sub, value: value })
      });
      const d = await r.json();
      if (d.ok) {
        ref.input.dataset.dirty = "";
        ref.input.classList.remove("dirty");
        const shown = d.readback && d.readback.text != null ? " → " + d.readback.text : "";
        showMsg(key, (d.message || "written") + shown, "ok");
        toast((it.label || it.var_name) + " written" + shown, "ok");
      } else {
        handleWriteError(key, d);
      }
    } catch (e) {
      showMsg(key, "Request failed: " + e.message, "err");
      toast("Write request failed", "err");
    } finally {
      btn.disabled = false;
      refreshState();
    }
  }

  function handleWriteError(key, d) {
    let msg = d.error || d.message || "write failed";
    if (d.isdu_error) {
      msg = "ISDU error 0x" + Number(d.isdu_error).toString(16).toUpperCase().padStart(4, "0") +
        " (" + (d.isdu_error_text || "rejected by sensor/master") + ")";
    }
    if (d.applied === false && d.readback && d.readback.text != null) {
      msg += " · sensor keeps " + d.readback.text;
    }
    showMsg(key, msg, "err");
    toast("Write failed: " + msg, "err");
  }

  function showMsg(key, text, cls) {
    const ref = rowRefs[key];
    if (!ref || !ref.msg) return;
    ref.msg.textContent = text;
    ref.msg.className = "write-msg " + (cls || "");
  }

  // ------------------------------------------------------------------ state poll
  async function refreshState() {
    const sid = currentSensor;
    if (!sid) return;
    try {
      const r = await fetch("/api/state?sensor=" + encodeURIComponent(sid), { cache: "no-store" });
      const data = await r.json();
      if (sid !== currentSensor) return;
      state = data;
      render();
    } catch (e) {
      const conn = $("conn");
      conn.textContent = "Dashboard server offline";
      conn.className = "pill pill-off";
    }
  }

  function updateManualBlocks() {
    const cfg = SENSOR_UI[currentSensor];
    document.querySelectorAll(".manual-sensor").forEach((el) => {
      el.classList.toggle("hidden", !cfg || el.dataset.sensor !== cfg.manualId);
    });
  }

  // ------------------------------------------------------------------ events
  function setupEvents() {
    $("tabs").addEventListener("click", (ev) => {
      const b = ev.target.closest(".tab");
      if (!b) return;
      activeTab = b.dataset.tab;
      document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === b));
      const manual = activeTab === "manual";
      $("panel-manual").classList.toggle("hidden", !manual);
      $("panel-all").classList.toggle("hidden", manual);
      if (manual) updateManualBlocks();
      else applyFilters();
    });
    $("search").addEventListener("input", (e) => {
      searchText = e.target.value.trim().toLowerCase();
      applyFilters();
    });
    $("groupFilter").addEventListener("change", (e) => {
      groupValue = e.target.value;
      applyFilters();
    });
    $("refreshBtn").addEventListener("click", async () => {
      const b = $("refreshBtn");
      b.disabled = true;
      b.textContent = "Refreshing…";
      try {
        await fetch("/api/refresh", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sensor: currentSensor })
        });
        toast("Re-reading all parameters from the sensor…", "");
      } catch (e) {
        toast("Refresh request failed", "err");
      }
      setTimeout(() => { b.disabled = false; b.textContent = "Refresh all"; }, 1200);
    });
  }

  function setupSensorPicker() {
    $("sensorSearch").addEventListener("input", (e) => {
      populateSensorSelect(e.target.value);
    });
    $("sensorSearch").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        const sid = $("sensorSelect").value;
        if (sid && sid !== currentSensor) setSensor(sid);
      }
    });
    $("sensorSelect").addEventListener("change", (e) => {
      if (e.target.value && e.target.value !== currentSensor) setSensor(e.target.value);
    });
  }

  // ------------------------------------------------------------------ start
  async function start() {
    setupEvents();
    setupSensorPicker();
    try {
      await loadSensors();
    } catch (e) {
      toast("Cannot load sensor list", "err");
    }
    const wanted = new URLSearchParams(location.search).get("tab");
    if (wanted) {
      const b = document.querySelector('.tab[data-tab="' + wanted + '"]');
      if (b) b.click();
    }
    setInterval(refreshState, 600);
  }

  start();
})();
