# OPTEX ZA-BL150 (20722) — local web dashboard

White / navy-blue local web page for the OPTEX FA **ZA-BL150** BGS laser sensor
(product ID 20722, serial `2552207220001L`) connected as IO-Link device to an
**OPTEX UR-ES16DT** IO-Link master (Modbus/TCP `192.168.1.13:502`, port 0,
ISDU access library `LB000`).

![theme](manual_photo.jpeg)

## Run

```powershell
cd C:\Users\OLS\OneDrive\Documents\Optex\za_bl150_dashboard
python app.py
```

or double-click `start.bat`. Then open <http://127.0.0.1:8795/>.

No third-party packages are needed (Python 3 standard library only).

Environment overrides:

| Variable | Default | Meaning |
|---|---|---|
| `ZA_MASTER_HOST` | `192.168.1.13` | UR-ES16DT master IP |
| `ZA_MASTER_PORT` | `502` | Modbus/TCP port |
| `ZA_PORT_NO` | `13` | Master channel of the sensor (13 = port D, process data at reg 298) |
| `ZA_HTTP_HOST` | `127.0.0.1` | HTTP bind address |
| `ZA_HTTP_PORT` | `8795` | HTTP port |

## What the page shows

* **Live measurement** — process data word `PDin` (regs 90..91):
  measurement value (raw × 0.1 mm), scale, switching signals SSC.1/SSC.2,
  laser status, device status, status word / master error flag.
* **Monitoring readings** (read-only) — temperature, supply voltage, operating
  times, maintenance days, laser lifetime, peak/bottom distances, counters,
  zero offset.
* **Device identity** — vendor, product (20722), serial, hardware/firmware
  revision, master address.
* **All 72 parameters** built from the sensor IODD `za_bl150_iodd.xml` (V1.33):
  **48 writable** (with input controls + *Write* button) and **24 read-only**
  (value only, no input). Tabs: *All parameters*, *Writable inputs*,
  *Read-only*, *Manual reference* (photo of the setting-menu pages + tables).
* Live process data refreshes about once per second. Parameters are read
  sequentially, one per ~0.85 s cycle (full pass ≈ 1 minute) to keep the
  UR-ES16DT master stable.

## Files

| File | Purpose |
|---|---|
| `app.py` | Modbus/TCP client, LB000 ISDU read/write, background poller, HTTP API |
| `index.html`, `style.css`, `app.js` | White & navy-blue web page |
| `catalog.json` | Generated from the IODD: every variable/sub-field, access right, range, enum options, defaults, unit scaling |
| `build_catalog.py` | Regenerates `catalog.json` from `za_bl150_iodd.xml` |
| `za_bl150_iodd.xml` | OPTEX FA ZA-BL150 IODD V1.33 (source of parameter metadata) |
| `manual_photo.jpeg` | Supplied photo of the ZA-BL150 setting-menu manual pages |

## API

| Endpoint | Description |
|---|---|
| `GET /api/state` | Live process data + cached parameter values + poll progress |
| `GET /api/catalog` | Parameter catalog (access, ranges, options, defaults) |
| `POST /api/write` | `{"index":60,"sub":1,"value":12.5}` — validates range/options, writes via LB000 ISDU write, reads back and verifies |
| `POST /api/refresh` | Queue a full re-read of all parameters |

## Read-only vs writable (from the IODD)

Writable (`accessRights="rw"`, 48 entries): Function/Location tag, Teach Select,
SSC.1/SSC.2 setpoints & config, Common Configurations, Zero Offset, Common
Parameters (Tolerance / Transparent threshold), OUT1/OUT2 function, Edge,
Input, Timer Function 1/2, NPN/PNP, Analog Function, Maintenance Event, Laser
Lifetime Event, Screen Details, Transmission Rate, Sync Mode, Find Me, Error.

Read-only (`accessRights="ro"`, 24 entries): BLOB ID, Hardware ID key, Bootmode
status, Teach Result (5 fields), Maintenance Days, Laser Lifetime, Peak/Bottom
(5 fields), Operating Times (3 fields), Monitor temperature & voltage, and the
MDC Descriptor (4 fields).

## Notes on the current master state

* Readings and read-only parameters work normally.
* The master currently reports its error flag set: status word `0x8140`,
  latest error `0x8011` at index 204. When ISDU writes are attempted the master
  answers result `4` with ISDU error `0x11` and the sensor value is unchanged;
  the page shows that error in the row message and toast. Reading remains
  unaffected. Clear the master error (power-cycle the UR-ES16DT master) before
  relying on the writable inputs.
