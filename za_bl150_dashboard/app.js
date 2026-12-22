/* OPTEX ZA-BL150 dashboard – front-end */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const GROUP_ORDER = [
    "Identification tags", "Teach", "Output 1 — SSC.1", "Output 2 — SSC.2",
    "Common settings", "Edge detection", "Timers", "Analog output",
    "Maintenance", "Monitoring / device", "Diagnostics / identity",
    "Process data descriptor", "Device identity (read-only)"
  ];

  // Parameters visible in the supplied ZA-BL150 setting-menu photos
  // (Table 1 / [K1] Function / [K2] Maintenance / [K3] Output2), mapped to
  // the matching IO-Link ISDU objects from the IODD catalog.
  const MENU_ITEMS = [
    // Table 1 — setting menu list
    { code: "P1", label: "NO, NC", keys: ["61/1"] },
    { code: "P2", label: "Response Time", keys: ["64/2"] },
    { code: "P3", label: "Delay Mode", keys: ["130/1"] },
    { code: "P4", label: "Delay Time", keys: ["130/2"] },
    { code: "P5", label: "Tolerance", keys: ["66/1"] },
    { code: "P6", label: "Sensitivity", keys: ["64/3"] },
    { code: "P7", label: "Input", keys: ["96/0"] },
    { code: "P8", label: "ECO", keys: ["192/3"] },
    // [PA]-[K1] Function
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
    // [PA]-[K2] Maintenance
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
    // [PA]-[K3] Output2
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

  // Read-only device identity values shown in the manual's [K2] table
  // (EC–EF). They come from the live ISDU identity block, not from state.params.
  const LIVE_MENU_ITEMS = [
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

  let catalog = null;
  let itemsByKey = {};
  let rowsByKey = {};
  let state = null;
  let activeTab = "menu";
  let searchText = "";
  let groupValue = "";
  let lastStateAt = 0;
  let toastTimer = null;

  const rowRefs = {};   // key -> { tr, val, valRaw, input, msg }

  // ------------------------------------------------------------------ helpers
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
  function paramText(key, fallback) {
    const p = state && state.params && state.params[key];
    if (!p) return fallback || "…";
    if (p.error) return "—";
    return p.text != null ? p.text : "—";
  }
  function toast(msg, cls) {
    const t = $("toast");
    t.textContent = msg;
    t.className = "toast " + (cls || "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.className = "toast hidden"; }, 5000);
  }

  // ------------------------------------------------------------------ catalog
  async function loadCatalog() {
    const r = await fetch("/api/catalog", { cache: "no-store" });
    catalog = await r.json();
    catalog.items.forEach((it) => { it.key = it.index + "/" + it.sub; itemsByKey[it.key] = it; });
    LIVE_MENU_ITEMS.forEach((it) => {
      if (!itemsByKey[it.key]) { catalog.items.push(it); itemsByKey[it.key] = it; }
    });
    catalog.items.sort((a, b) => {
      const ga = GROUP_ORDER.indexOf(a.group), gb = GROUP_ORDER.indexOf(b.group);
      if (ga !== gb) return (ga < 0 ? 99 : ga) - (gb < 0 ? 99 : gb);
      if (a.index !== b.index) return a.index - b.index;
      return a.sub - b.sub;
    });

    const groups = [];
    catalog.items.forEach((it) => { if (!groups.includes(it.group)) groups.push(it.group); });
    groups.forEach((g) => {
      const o = document.createElement("option");
      o.value = g; o.textContent = g;
      $("groupFilter").appendChild(o);
    });

    // annotate the items that belong to the photographed setting-menu subset
    MENU_ITEMS.forEach((entry) => {
      entry.keys.forEach((k) => {
        const it = itemsByKey[k];
        if (!it) { console.warn("Setting-menu mapping: unknown catalog key " + k); return; }
        it.inMenu = true;
        if (!it.menuCodes) it.menuCodes = [];
        const tag = entry.code + " " + entry.label;
        if (!it.menuCodes.includes(tag)) it.menuCodes.push(tag);
      });
    });
    const menuItems = catalog.items.filter((it) => it.inMenu);
    const menuRw = menuItems.filter((it) => it.access === "rw").length;
    const menuRo = menuItems.length - menuRw;
    $("menuInfo").innerHTML =
      "<b>Setting-menu photo subset:</b> " + menuItems.length + " rows — " +
      '<span class="badge badge-rw">' + menuRw + " accessible / writable</span> " +
      '<span class="badge badge-ro">' + menuRo + " read-only</span>" +
      " (includes EC–EF product/serial/hardware/firmware from the live device identity)." +
      " · PA Details is a submenu; PB Initialization is an action, not an ISDU parameter; C4 Zero-set is mapped to the stored Zero Offset.";

    buildTable();
    const realItems = catalog.items.filter((i) => !i.synthetic);
    const rw = realItems.filter((i) => i.access === "rw").length;
    $("sum_rw").textContent = rw;
    $("sum_ro").textContent = realItems.length - rw;
  }

  function numericRange(it) {
    const sc = itemScale(it);
    const rng = it.range || {};
    const hasMin = typeof rng.min === "number", hasMax = typeof rng.max === "number";
    return {
      min: hasMin ? rng.min * sc : null,
      max: hasMax ? rng.max * sc : null,
      step: sc
    };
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
    return html || '<span class="muted">—</span>';
  }

  function fmtNum(v, sc) {
    if (v == null) return "—";
    if (sc && sc !== 1) return (v * sc).toFixed(decimals(sc));
    return String(v);
  }

  function isNumericControl(it) {
    if (it.kind === "bool" || it.kind === "string") return false;
    // A numeric parameter with an explicit range is edited as a number even if it
    // also carries an enum list (e.g. Hysteresis carries a single '0' option).
    if (it.range && (it.range.min != null || it.range.max != null)) return true;
    return !(it.values && it.values.length);
  }

  function controlHtml(it) {
    if (it.access !== "rw") return '<span class="ro-none">— no input —</span>';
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
    // enum select
    const opts = it.values.map((v) => '<option value="' + esc(v.value) + '">' + esc(v.name || v.value) + "</option>").join("");
    return '<div class="inp-wrap"><select id="' + id + '" data-key="' + it.key + '">' + opts + "</select>" +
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
      const subLine = (label !== it.var_name) ? '<div class="p-sub">IODD object: ' + esc(it.var_name) + "</div>" : "";
      const desc = it.desc ? '<div class="p-desc">' + esc(it.desc) + "</div>" : "";
      const def = it.default != null && it.default !== "" ? String(it.default) : "—";
      const badge = it.access === "rw"
        ? '<span class="badge badge-rw">Writable</span>'
        : '<span class="badge badge-ro">Read-only</span>';
      const menuTags = (it.menuCodes || []).map((c) =>
        '<span class="p-idx" title="Setting-menu code from the manual photo">' + esc(c) + "</span>").join(" ");
      const idxText = it.idxLabel || ("#" + it.index + "." + it.sub);
      tr.innerHTML =
        '<td><div class="p-name">' + esc(label) +
        '<span class="p-idx" title="IO-Link index/subindex">' + esc(idxText) + "</span>" + menuTags + "</div>" +
        subLine + desc + "</td>" +
        '<td><div class="val none" data-val="' + it.key + '">reading…</div><div class="val-raw" data-raw="' + it.key + '"></div></td>' +
        "<td>" + badge + "</td>" +
        "<td>" + rangeHtml(it) + "</td>" +
        '<td><span class="default-text">' + esc(def) + "</span></td>" +
        "<td>" + controlHtml(it) + "</td>";
      body.appendChild(tr);
      rowRefs[it.key] = {
        tr: tr,
        val: tr.querySelector('[data-val="' + it.key + '"]'),
        raw: tr.querySelector('[data-raw="' + it.key + '"]'),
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
    const menuInfo = $("menuInfo");
    if (menuInfo) menuInfo.classList.toggle("hidden", activeTab !== "menu");
    const rows = Array.from($("paramBody").children);
    rows.forEach((tr) => {
      if (tr.classList.contains("group-row")) return;
      const it = itemsByKey[tr.dataset.key];
      const access = tr.dataset.access;
      let tabsOk;
      if (activeTab === "menu") tabsOk = true;
      else if (activeTab === "all") tabsOk = !it.synthetic;
      else tabsOk = activeTab === access && !it.synthetic;
      const menuOk = activeTab !== "menu" || tr.dataset.menu === "1";
      const searchOk = !searchText || (tr.dataset.search || "").includes(searchText);
      const grpOk = !groupValue || it.group === groupValue;
      tr.style.display = (tabsOk && menuOk && searchOk && grpOk) ? "" : "none";
    });
    // hide group headers that have no visible parameter rows below them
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
        ref.raw.textContent = "device identity (ISDU)";
        return;
      }
      const p = params[it.key];
      ref.val.className = "val";
      if (!p) {
        ref.val.textContent = "reading…";
        ref.val.classList.add("none");
        ref.raw.textContent = "";
        return;
      }
      if (p.error) {
        ref.val.textContent = "—";
        ref.val.classList.add("none");
        ref.raw.innerHTML = '<span class="val-err" title="' + esc(p.error) + '">' + esc(p.error) + "</span>";
        return;
      }
      ref.val.textContent = p.text != null ? p.text : "—";
      let rawTxt = "raw " + p.raw;
      if (p.scale && p.scale !== 1) rawTxt += " × " + p.scale;
      ref.raw.textContent = rawTxt;
      if (p.error) ref.val.classList.add("special");
    });
  }

  function setChip(el, text, cls) {
    el.textContent = text;
    el.className = "chip " + (cls || "");
  }

  function renderLive() {
    if (!state) return;
    const l = state.live || {};
    const m = (state.meta && state.meta.master) || {};
    const chNo = m.port_no != null ? m.port_no : 0;
    const chName = "CH " + chNo.toString(16).toUpperCase() + " (" + chNo + ")";
    const noSensor = l.ok && l.sensor_present === false;
    const pdRaw = Number(l.port_pdin ? ((l.port_pdin[1] << 16) >>> 0 | l.port_pdin[0]) : 0);
    const pdHex = pdRaw.toString(16).toUpperCase().padStart(8, "0");
    const now = Date.now() / 1000;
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
    if (l.measurement_mm != null) {
      big.textContent = Number(l.measurement_mm).toFixed(1) + " mm";
      big.className = "measure-value";
    } else if (noSensor) {
      big.textContent = "No sensor on " + chName;
      big.className = "measure-value special";
    } else {
      big.textContent = l.measurement_text || "—";
      big.className = "measure-value special";
    }
    if (noSensor) {
      $("m_meta").textContent = "master " + (m.host || "—") + ":" + (m.port || 502) +
        " reachable · no IO-Link device on " + chName + " · PDin 0x" + pdHex;
    } else if (l.ok) {
      $("m_meta").textContent = "raw " + l.measurement_raw + " · scale " + l.scale + " · PDin 0x" + pdHex + " · " + l.device_status_text;
    } else {
      $("m_meta").textContent = l.error || "waiting for the sensor…";
    }

    // range track from MDC descriptor (params 16512/1 and /2)
    const pd = state.params || {};
    const lowP = pd["16512/1"], highP = pd["16512/2"];
    let lo = lowP && lowP.value != null ? lowP.value : -170;
    let hi = highP && highP.value != null ? highP.value : 170;
    if (!(hi > lo)) { lo = -170; hi = 170; }
    $("r_min").textContent = lo.toFixed(1) + " mm";
    $("r_max").textContent = hi.toFixed(1) + " mm";
    const marker = $("r_marker"), fill = $("r_fill");
    if (l.measurement_mm == null) {
      marker.style.display = "none"; fill.style.width = "0%";
    } else {
      const pct = Math.max(0, Math.min(100, ((l.measurement_mm - lo) / (hi - lo)) * 100));
      marker.style.display = "";
      marker.style.left = pct + "%";
      fill.style.width = pct + "%";
    }

    if (noSensor) {
      setChip($("c_ssc1"), "SSC.1 —", "off");
      setChip($("c_ssc2"), "SSC.2 —", "off");
      setChip($("c_laser"), "Laser —", "off");
      setChip($("c_dev"), "No sensor on " + chName, "err");
    } else {
      setChip($("c_ssc1"), "SSC.1 " + (l.ssc1 ? "High" : "Low"), l.ssc1 ? "on" : "off");
      setChip($("c_ssc2"), "SSC.2 " + (l.ssc2 ? "High" : "Low"), l.ssc2 ? "on" : "off");
      setChip($("c_laser"), "Laser " + (l.laser ? "ON" : "OFF"), l.laser ? "on" : "off");
      const devCls = l.device_status_code === 0 ? "on" : (l.device_status_code === 3 ? "warn" : "err");
      setChip($("c_dev"), "Device: " + (l.device_status_text || "—"), devCls);
    }

    // identity
    $("id_vendor").textContent = l.vendor || "OPTEX FA";
    $("id_product").textContent = (l.product || "ZA-BL150") + "  (ID 20722)";
    $("id_text").textContent = l.product_text || "BGS Laser Sensor";
    $("id_serial").textContent = l.serial || "…";
    $("id_versions").textContent = (l.hardware != null ? "HW " + l.hardware : "HW —") + " / " + (l.firmware != null ? "FW " + l.firmware : "FW —");
    $("id_master").textContent = (m.host || "—") + ":" + (m.port || 502) + " · port " + (m.port_no != null ? m.port_no : 0) + " (LB000)";

    // monitoring readings
    $("rd_temp").textContent = paramText("191/1");
    $("rd_volt").textContent = paramText("191/2");
    const t1 = pd["190/1"], t2 = pd["190/2"], t3 = pd["190/3"];
    $("rd_op_total").textContent = t1 && t1.value != null ? fmtDuration(t1.value) : "—";
    $("rd_op").textContent = t2 && t2.value != null ? fmtDuration(t2.value) : "—";
    $("rd_op_laser").textContent = t3 && t3.value != null ? fmtDuration(t3.value) : "—";
    $("rd_maint").textContent = paramText("160/0");
    $("rd_life").textContent = paramText("162/0");
    $("rd_peak").textContent = paramText("180/1");
    $("rd_bottom").textContent = paramText("180/2");
    $("rd_hold").textContent = paramText("180/3");
    const cnt = pd["180/4"], cnt2 = pd["180/5"];
    $("rd_count").textContent = (cnt && cnt.value != null ? cnt.value : "—") + " / " + (cnt2 && cnt2.value != null ? cnt2.value : "—");
    $("rd_zero").textContent = paramText("65/0");

    // summary
    const meta = state.meta || {};
    $("sum_progress").textContent = (meta.pass_done || 0) + " / " + (meta.pass_total || 0);
    $("sum_status").textContent = l.status_word != null
      ? "0x" + Number(l.status_word).toString(16).toUpperCase().padStart(4, "0") + " · " + l.device_status_text
      : "—";

    // notices
    const notice = $("notice");
    if (!l.ok) {
      notice.className = "notice";
      notice.innerHTML = "<b>No connection to the IO-Link master.</b> " + esc(l.error || "") +
        " — check the master at " + esc((m.host || "—") + ":" + (m.port || 502)) + ".";
    } else if (noSensor) {
      notice.className = "notice warn";
      const others = (l.channel_devices || []).map((d) =>
        "CH " + Number(d.channel).toString(16).toUpperCase() + " (" + d.channel + "): " + d.model).join(", ");
      notice.innerHTML = "<b>Master is reachable, but no IO-Link sensor is connected on " + esc(chName) + ".</b> " +
        "Live values stay empty and parameter reads keep returning errors (0x0083) until a sensor is connected on this channel. " +
        (others ? "Master currently sees: " + esc(others) + "." : "Master does not see any device on any channel.");
    } else if (l.error_flag) {
      notice.className = "notice warn";
      const code = l.master_error_code != null ? "0x" + Number(l.master_error_code).toString(16).toUpperCase().padStart(4, "0") : "—";
      notice.innerHTML = "<b>Master error flag is set (latest error " + esc(code) + ", index " + esc(l.master_error_index) +
        ", sub " + esc(l.master_error_sub) + ").</b> Live readings and all read-only values are updating normally. Parameter writes through the master may be rejected until this flag is cleared (power-cycle the UR-ES16DT master).";
    } else {
      notice.className = "notice hidden";
      notice.innerHTML = "";
    }
    const dot = document.querySelector(".live-dot");
    if (dot) dot.className = "live-dot" + (l.ok ? "" : " stale");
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
      showMsg(key, "Enter a value first", "err");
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
        body: JSON.stringify({ index: it.index, sub: it.sub, value: value })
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
    try {
      const r = await fetch("/api/state", { cache: "no-store" });
      state = await r.json();
      lastStateAt = Date.now();
      render();
    } catch (e) {
      const conn = $("conn");
      conn.textContent = "Dashboard server offline";
      conn.className = "pill pill-off";
    }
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
      if (!manual) applyFilters();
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
        await fetch("/api/refresh", { method: "POST" });
        toast("Re-reading all parameters from the sensor…", "");
      } catch (e) {
        toast("Refresh request failed", "err");
      }
      setTimeout(() => { b.disabled = false; b.textContent = "Refresh all"; }, 1200);
    });
  }

  // ------------------------------------------------------------------ start
  async function start() {
    setupEvents();
    try {
      await loadCatalog();
    } catch (e) {
      toast("Cannot load parameter catalog", "err");
    }
    const wanted = new URLSearchParams(location.search).get("tab");
    if (wanted) {
      const b = document.querySelector('.tab[data-tab="' + wanted + '"]');
      if (b) b.click();
    }
    await refreshState();
    setInterval(refreshState, 600);
  }

  start();
})();
