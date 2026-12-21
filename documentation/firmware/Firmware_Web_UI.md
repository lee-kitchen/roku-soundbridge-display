# The SoundBridge's built-in web UI (port 80)

Every SoundBridge with *network control* switched on serves a small website on
**port 80** (mirrored on **8080**). What it looks like depends on the model — but
it is **one adaptive user interface, not a separate site per device**. The same
pages are filled in differently: a model name here, a brand banner there, a
different icon, and a few features that only some models have.

This note describes that web UI as the **M2000 firmware 3.0.44** holds it, and
sets out what changes from model to model. The decoded pages it refers to are in
[`webpages/decoded/`](webpages/decoded/) and can be opened in a browser.

> **How sure is each claim?**
> **[live]** confirmed by fetching it from the real M2000 · **[fw]** read from
> the firmware image · **[inferred]** reasoned from the firmware's assets, the
> model comparison and the manuals · **[fetch]** not yet confirmed — needs a
> page fetched from a real unit of that model.

Last reviewed: 21 December 2026.

---

## At a glance

| | |
|---|---|
| **Server** | Allegro RomPager 4.32 **[fw]** |
| **Ports** | 80, mirrored on 8080 **[live]** (only 80, 4444, 5555 and 8080 answered a scan of 1–10000) |
| **On / off** | a device setting; the remote's *System Configuration* menu enables or disables *network control* **[fw]** |
| **When off** | the pages are replaced by `Disabled.html` / `DisabledNP.html` **[fw]** |
| **Files served** | 63 in all — 9 HTML pages, a stylesheet, a preset script, the UPnP XML set, 23 pictures **[fw]**; 16 match the M2000 byte-for-byte **[live]** |

---

## The pages a user sees

All four menu pages share the same frame: a **header banner**, the **player name**,
a **sub-menu** (*Now Playing · Presets · Configuration · Status*) and a content area.

| Page | URL | What it does |
|---|---|---|
| **Now Playing** (home) | `/SoundBridge.html` | Frames the status panel below; links out to the user forums, RadioRoku, the user guide, support and the FAQ. |
| &nbsp;&nbsp;↳ status panel | `/SoundBridgeNP.html` | Shows the transport state (*standby / not connected / buffering / playing / paused / stopped / processing*), the track lines, the transport buttons (prev, play, pause, stop, next, repeat off/one/all, shuffle off/on) and a volume box (0–100). Auto-refreshes every 10 seconds. |
| **Presets** | `/SoundBridgePresets.html` | A drag-to-reorder preset editor (JavaScript). Rename presets, edit internet-radio URLs, and change a preset's type to *URL*. "Update Presets" submits the changes. |
| **Configuration** | `/SoundBridgeConfig.html` | Player name (the unit **reboots** on change); language (pick one, download the current string file, upload a replacement, or revert to factory); standby and restart behaviour; date and time formats; time zone and network time server; and a bitrate setting. |
| **Status** | `/SoundBridgeStatus.html` | Software version, and network information — connection type, IP address (as a telnet link), address source, and more. |
| **Disabled** | `/Disabled.html`, `/DisabledNP.html` | "Network control is disabled. You may enable it by using your remote control…" |
| **Error** | `/Error.html` | The error reply. |

There is also a second, machine-facing set for the device's **UPnP/DLNA**
presentation — `DeviceDescription.xml`, `RenderCtl.xml`, `ConnMgr.xml`,
`AvTransport.xml` — which name the model (`modelName`, `modelNumber`,
`manufacturer`, `presentationURL`, …) and expose the renderer controls. The
live M2000 reports itself here as **"Roku SoundBridge M2000"**, a `MediaRenderer:1`
(`DMP-1.00`). **[live]**

**See the real pages:**
[Now Playing](webpages/decoded/SoundBridge.html) ·
[status panel](webpages/decoded/SoundBridgeNP.html) ·
[Presets](webpages/decoded/SoundBridgePresets.html) ·
[Configuration](webpages/decoded/SoundBridgeConfig.html) ·
[Status](webpages/decoded/SoundBridgeStatus.html)
(these are the decoded templates — live values and buttons show as `[value]` / `[image-button …]` placeholders).

---

## One UI, many models — how it adapts

The pages are **templates**. The device substitutes values as it serves them, so
the same files suit every model:

- **`$product`** — the product's marketing name (it appears 17 times across the
  pages). On the M2000 this reads as the model's own name.
- **`[value]`** — live values: the player name, the current track, the software
  version, the IP address, and so on.
- **`[item5 Forums|Manual|Support|FAQ]`** — the help links, which can point at the
  right place for the brand.
- **The model icon** — the firmware's picture set holds an icon for every model
  name (below).
- **The header banner** — the stylesheet sets `div.Header { background-image:
  url("header.gif") }`, and the picture set also carries **`header-oem.gif`** (for
  OEM builds such as Pinnacle) and **`header-radio.gif`** (for the SoundBridge
  Radio). This M2000 build references the standard `header.gif`; the OEM and radio
  banners belong to the sibling builds for those brands. **[fw]**

### The model icons in the firmware

| Icon | Name in firmware | Served by the live M2000? |
|---|---|---|
| ![M2000](webpages/decoded/pictures/M2000icon.gif) | `M2000icon.gif` | Yes — 1,135 bytes **[live]** |
| ![R1000](webpages/decoded/pictures/R1000icon.gif) | `R1000icon.gif` | Yes — 2,247 bytes **[live]** |
| ![M1000](webpages/decoded/pictures/M1000icon.gif) | `M1000icon.gif` | Aliased — one shared 1,312-byte file answers for the M1000, M1001, M500 and M400 names **[live]** |
| ![M1001](webpages/decoded/pictures/M1001icon.gif) | `M1001icon.gif` | Aliased (as above) |
| ![M500](webpages/decoded/pictures/M500icon.gif) | `M500icon.gif` | Aliased (as above) |
| ![M400](webpages/decoded/pictures/M400icon.gif) | `M400icon.gif` | Aliased (as above) |
| ![MR100](webpages/decoded/pictures/MR100icon.gif) | `MR100icon.gif` | Not served — `MR1000icon.gif` was not returned **[live]** |

The live M2000 returns the model icons, but the icons **do not identify the model**:
several names map to one shared file, so the icon alone cannot tell you which unit
you are looking at.

### The header banners in the firmware

| Banner | File | Used for |
|---|---|---|
| ![standard](webpages/decoded/pictures/header.gif) | `header.gif` | The standard Roku web UI — the one this M2000 build uses **[fw]** |
| ![oem](webpages/decoded/pictures/header-oem.gif) | `header-oem.gif` | OEM / re-badged builds (e.g. Pinnacle) **[inferred]** |
| ![radio](webpages/decoded/pictures/header-radio.gif) | `header-radio.gif` | The SoundBridge Radio (R1000) **[inferred]** |

---

## What changes from model to model

| Model | Name shown (`$product`) | Header banner | Icon | Radio presets / alarm page | Display the Now-Playing reflects | How confirmed |
|---|---|---|---|---|---|---|
| **Roku M2000** | Roku SoundBridge M2000 | standard | `M2000icon.gif` | No | 512 × 32 graphical | **[live]** full page set fetched |
| **Roku M1000 / M1001** | Roku SoundBridge | standard | shared icon | No | 280 × 16 graphical | **[inferred]** same firmware family |
| **Roku M500** | Roku SoundBridge | standard | shared icon | No | 2 × 40 **text** LCD | **[fetch]** text model may frame Now Playing differently |
| **Roku R1000 (Radio)** | Roku SoundBridge Radio | radio | `R1000icon.gif` | Likely (built-in radio, alarm) | 280 × 32 graphical | **[fetch]** radio-specific pages not confirmed here |
| **Pinnacle HomeMusic (M400) / M1001-like** | Pinnacle branding | OEM | shared icon | Varies | small LCD / VFD | **[fetch]** re-badged; help links and banner differ |
| **miuro MR100** | OEM branding | OEM | `MR100icon.gif` (in set, not served) | — | — | **[inferred]** asset present only |

**What is genuinely the same everywhere:** the page layout, the sub-menu, the forms
and the preset editor. What varies is **branding** (name, banner, icon, help links),
whether **radio features** appear, and how the Now-Playing panel suits a **text** vs a
**graphical** display.

**What we have *not* proven:** the rows above for anything other than the M2000 are
reasoned from this one firmware image, the model comparison and the manuals — **not**
from each model's own firmware. An older firmware line (early M1000, the text M500,
the Pinnacle units, the MR100) could serve older or different pages entirely.

---

## See it on your own device

1. Make sure **network control is on** (remote → *System Configuration*).
2. Browse to **`http://<your-SoundBridge-IP>/`** (for the M2000 in this project,
   `http://192.168.1.149/`). The pages above should appear.
3. To document another model, fetch its `/SoundBridge.html`, `/SoundBridgeConfig.html`,
   the header image (`/header.gif`) and its model icon, and compare them with the
   M2000's here. Those are read-only requests — nothing on the unit is changed.

---

## Sources

- [`webpages/decoded/`](webpages/decoded/) — the decoded pages, stylesheet, preset
  script, UPnP XML and the 23 pictures, extracted from `main.bin`.
- [Firmware_Further_Findings.md](Firmware_Further_Findings.md) §2 — the web server
  fully decoded (RomPager 4.32, the object table, the 63 files, 16 matched against
  the live M2000).
- [Firmware_Servers_and_Presets.md](Firmware_Servers_and_Presets.md) §6 — the page
  set, the preset editor and the UPnP presentation names.
- [Firmware_Notes.md](Firmware_Notes.md) — the open-ports scan and the served model
  icons.
- [Models_Comparison.md](../manuals/Models_Comparison.md) — displays, networking and
  branding per model.
