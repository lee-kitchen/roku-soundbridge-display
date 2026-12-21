# SoundBridge firmware: servers, services and where presets live

What the 3.0.44 firmware says about the outside servers it talks to, the services it offers, and how radio presets are stored. Written 15 December 2026 from the strings in `documentation/firmware/main.bin` and the web-page region inside it. No unit was involved, and no server was contacted.

Part of the firmware documentation: [Firmware_Image_Format.md](Firmware_Image_Format.md) (file layout), [Firmware_Notes.md](Firmware_Notes.md) (the update process and tests on the M2000), [Firmware_Fonts.md](Firmware_Fonts.md), [Firmware_Graphics.md](Firmware_Graphics.md), [Firmware_Strings.md](Firmware_Strings.md).

**How sure this is.** Everything here is read from text strings, not from the running code (the code has not been disassembled; see Firmware_Image_Format.md). So a statement of what an address is *called* is solid, and a statement of what the unit *does with it* is marked **inferred**.

## 1. Every outside address in the firmware

| Address | Found at | What it is for | Today |
|---|---|---|---|
| `soundbridgeupgrade.rokulabs.com/cgi-bin/check-for-upgrades` | 0x231ad2 | The software update check. The answer comes back in HTTP headers (`Url`, `Versionnumber`, `Md5sum`, `Bytesize`, `PromptUrl`). Details in Firmware_Notes.md | Name no longer exists |
| `soundbridgeupgrade.rokulabs.com/cgi-bin/debug4` | 0x23ef98 | A usage report the unit posts before an update check (section 2) | Name no longer exists |
| `time.rokulabs.com` | 0x22e390 | The time server (section 3) | Not known (not tested) |
| `www.radioroku.com/services/presets.php` | 0x249164 | Presets kept on the Roku Radio server (section 4) | Service is gone or unreliable (**inferred**) |
| `www.radioroku.com/services/favorites.php` | 0x2492c8 | Favourite stations on the Roku Radio server | same |
| `www.radioroku.com/services/` with `browse.php`, `browse_stations.php`, `get_station.php` | 0x2492a4 and after | Browsing and fetching internet radio stations | same |
| `services1.radioroku.com/has_update.php` | 0x24911c | Asks the server whether the unit's presets have changed | same |
| `www.radioroku.com/services/url_playtitle.php` | 0x23ef30 | Reports what is playing (the "play title") | same |
| `www.radioroku.com/services/url_performance.php` | 0x23f044 | Reports stream performance (section 2) | same |
| `rokulabs.com/tos` | 0x247100 | The terms of service shown before a software update (`SR_SOFTUP_TITLE_TOS_FORMAT`) | Not known |
| `www.rokulabs.com/redirects/` with `sbsupport.php`, `sbfaq.php`, `sbmanual.php`, `sbpresethelp.php`, `forums.php` and the `sbr...` versions | 0x27007e and after | Help links on the unit's own web pages (`sbr` is probably the SoundBridge Radio version, **inferred**) | Not known |
| `www.rokulabs.com/products/soundbridge`, `.../SoundbridgeRadio` | 0x26c854 | Product pages shown in the unit's UPnP device description | Not known |
| `radioroku.com` | 0x2055a7 | A link in the unit's web pages | Not known |

The "Today" column is my reading: `soundbridgeupgrade.rokulabs.com` is confirmed not to resolve (Firmware_Notes.md, 12 December 2026). The others were not tested.

Also in the text, for completeness: the web standards addresses in page headers (`w3.org`), SOAP and Dublin Core name spaces (`schemas.xmlsoap.org`, `purl.org`), the `real.com/rhapsody` UPnP name space, and two partner names, `zmp.co.jp` and `miuro.com` ("Music Innovation based on Utility Robot technology"), which appear next to the UPnP device description (**inferred**: a partner device that uses the SoundBridge as a UPnP renderer).

Which on-screen menu items depend on these addresses, and what the unit shows when they fail, is in [Firmware_Menus.md](Firmware_Menus.md) section 6.

## 2. What the unit reports to Roku

Two kinds of report exist in the text. Both appear to be controlled by a setting called `urlLoggingEnable` (**inferred** from the name).

**The `debug4` usage report.** Posted to the update server before an update check (confirmed by the tests in Firmware_Notes.md, 13 December 2026). Field names found near it: `myrev`, `log`, `netControl`, `ncEnable`, `friendlyName`, `auth`, the MAC address (`%02X:%02X:...`), `<ip>`, `<wifiquality>`, `<wifistrength>`, `<serial>` and the product name (`SR_PRODUCT_NAME`). So the unit tells the server its name, address, serial number, software revision and Wi-Fi signal (**inferred** from the field names).

**The stream reports.** `url_playtitle.php` and `url_performance.php` receive play and performance records. The counters named in the text are `DaapConnect`, `DaapPlayTime`, `DaapRebuffers`, `DaapRecvTimeout` and the same four for UPnP (`UpnpConnect`, `UpnpPlayTime`, `UpnpRebuffers`, `UpnpRecvTimeout`). Messages such as "New stream in rebuffer" and "New stream in TrackChange" suggest a record is made at those events (**inferred**).

The update request itself carries `mymac=<MAC>&myver=3.0.44` (confirmed, Firmware_Notes.md).

## 3. Time

The firmware has an SNTP client (`cascade_sntpd`, configured with `server1` and `sntp`) whose default server is `time.rokulabs.com`. The default time zone strings in the text are `EST`, `EDT`, `Eastern` and `US/Eastern`. The unit also keeps a manual setting (the RCP commands `GetTime`, `GetDate`, `GetTimeZone` and related ones, see [Roku-RCP-commands.md](../manuals/Roku-RCP-commands.md)). Whether the clock works without the Roku time server was not tested.

## 4. Where radio presets are stored

The firmware points to three places. Which one is used depends on how a preset was made.

**On the unit (the normal case for the M1000, M1001 and M2000).**

- There are **18 local presets: 3 banks (A, B and C) of 6**. Evidence: the remote-key names `CK_PRESET_A1` to `CK_PRESET_A6`, `CK_PRESET_B1` to `B6` and `CK_PRESET_C1` to `C6`, the plain keys `CK_PRESET1` to `CK_PRESET6` (with `_IR` versions for the infrared remote), and the alarm text `SR_AL_PRESET_FORMAT`, whose own comment says `%c` is "A", "B" or "C" and `%d` is 1 to 6.
- The unit's persistent settings are kept in a **second flash chip, called "CascadeSettings"**. The start-up text "CascadeSettings: skipping initialization - no 2nd flash" and a shell command described as "clears CascadeSettings and reboots" confirm that name. That is the most likely place for presets, but **no string says so directly** (**inferred**).
- The firmware has no command that reads that flash out (Firmware_Notes.md, "Getting the firmware out of the unit"). The way to read presets is the RCP commands the app already uses (`SetPreset` and the preset commands, see Roku-RCP-commands.md).
- A preset holds a name, a location (a URL or path), a number and a kind. Those are the fields of the unit's own preset web form: `PresetName?n`, `PresetLocation?n`, `PresetNum?n` and `PresetKind?n`.

**On the unit's own web page.** The firmware has its own web server (section 6) with a `Presets.html` page, a `PresetScript.js` and a `PresetStyle.css`. The page lets you edit the presets in a browser and drag them into a new order. A help link on it points at `www.rokulabs.com/redirects/sbpresethelp.php`.

**On the Roku Radio server (a cloud copy).** The firmware has a thread called `RokuRadioThread` and code that talks to `presets.php` with these words: `request`, `client`, `update`, `Update`, `Overwrite`, `Presets`, `Preset`, `loc`, `lang`, `mac`, `radioFaves`, `add`, `delete` and the format name **`Version1EncodedPreset`**. The server is asked whether there is a newer copy (`has_update.php`), and the unit can overwrite or add or delete presets. This looks like a preset sync to a Roku account keyed by the unit's MAC address (**inferred**), and it appears to belong to the Roku Radio service (the SoundBridge Radio and the radio menu), not to the basic preset slots.

**Consequence for this project.** The presets the app manages live on the unit and are reached over RCP. They are not stored on the Roku Radio server unless the unit was set up with a Roku Radio account, and that server is now gone (**inferred**), so nothing here should depend on it.

**Radio station browsing.** `browse.php`, `browse_stations.php` and `get_station.php` take these parameters: `Type`, `Start`, `Count`, `Name`, `Genre`, `Country`, `Language`, `Keyword`, `Top`, `Favorites` and `Mac`. Replies are compressed with gzip (the text has `gzip` and `GZIP`). That is how the unit's "Internet radio" station lists were fetched.

## 5. Other services and formats the firmware speaks

All found as text strings. How each behaves in practice was not tested.

| Area | Evidence in the text |
|---|---|
| **UPnP AV** (the unit as a media renderer and a client) | `AvTransport.xml`, `ConnMgr.xml`, `RenderCtl.xml`, `DeviceDescription.xml`, `ConnectionManager`, DIDL-Lite |
| **iTunes sharing (DAAP)** | `Client-DAAP-Version`, `Client-DAAP-Validation`, `DAAP-Server`, `meta=dmap.itemid,...,daap.song...` queries, the `daap:` path |
| **Internet radio streams** | `Icy-Metadata`, `icy-metaint`, `icy-name`, `icy-br` (Shoutcast style metadata), `mms://`, `audio/mpeg`, `audio/x-ms-wma`, `audio/x-ms-wax`, `audio/x-realaudio`, `application/x-mms-framed`, `http-get:*:audio/...` lists |
| **SlimServer / Squeezebox** (a full client) | slimproto on TCP **3483**, UDP server discovery (`SlimDiscoMan`), the `HELO`/`STAT`/`strm`/`vfdc`/`i2cc` tags, `SqueezeClient`, `SlimVolume`, and server-driven firmware upgrade. Detailed in [section 5a](#5a-slimserver--squeezebox-client-in-detail-20-december-2026). |
| **Service discovery** | `mDNS_Execute` (Bonjour style) |
| **Shell over telnet** | `TelnetListener` (port 4444 on the M2000, from Firmware_Notes.md) |
| **Remote control (RCP)** | `CheckSoftwareUpgrade`, `ExecuteSoftwareUpgrade` and the other commands; see Roku-RCP-commands.md |
| **FTP radio recording** | "FTP Radio recording ON" and "OFF" messages, and the hidden commands `ftpsettings` and `ftpaudiorec` (not available on the M2000 tested) |
| **Model names** | `M400`, `M500`, `M1000`, `M1001`, `M2000`, `R1000` and `MR100`, each with its own icon file (`/M1000icon.gif` and so on) |

### 5a. SlimServer / Squeezebox client, in detail (20 December 2026)

The SoundBridge contains a complete SlimServer client &mdash; the software that was later renamed SqueezeCenter, then Squeezebox Server, and today **Logitech Media Server (LMS)**. In firmware 3.0.44 it is a first-class music source, not a leftover. All of the following is read from the code and the message table.

- **A live source type.** `slim` is one of the enumerated playback sources, parsed in `fn_11a0ba` alongside `daap` (iTunes sharing), `upnp`, `radio`, `flash` and `linein`, each mapped to its own capability bit (`daap`=1, `upnp`=2, `slim`=4, `radio`=8&nbsp;&hellip;). It has its own name-lookup function (`fn_118508`) like every other source. Nothing marks it deprecated, unsupported or disabled.
- **Discovery.** `SlimDiscoMan` ("Slim discovery manager") broadcasts a UDP request to find servers on the LAN (`SlimDiscoMan::BroadcastDiscover`); a found server is shown as `SlimServer %s`.
- **Protocol: slimproto on TCP port 3483.** The port `0xd9b` (3483) is loaded right next to the connect code. The protocol command tags present as strings are **`HELO`** (player&rarr;server hello), **`STAT`** (player status), **`strm`** (the server's stream command), **`vfdc`** (server-pushed display frames &mdash; the unit can render the server's own display output, as a Squeezebox does) and **`i2cc`** (the classic Squeezebox volume/I2C control). This is a genuine player implementation, not a token stub.
- **The client.** A `SqueezeClient` object drives the session; `SlimVolume` syncs the server's `mixer volume`, and `playlist shuffle` is handled. Connection state is surfaced to the user with `SR_SLIM_NO_CONTACT_FORMAT` ("Trying to contact %s"), `SR_SLIM_NO_CONNECT_FORMAT` ("Couldn't connect to %s!") and `SR_SLIM_LOST_FORMAT` ("Lost connection to %s").
- **Chosen server is remembered.** The `SB_SETTINGS` keys `SLIM_SQUEEZE_REV` and a companion value persist the selected server/revision across reboots (`fn_17d4ca`).
- **Minimum server version 5.** On connection trouble the unit shows `SR_SLIM_VERSION5`: **"Verify server is version 5 or greater."** This is a *floor*, not a ceiling &mdash; see the compatibility note below.
- **Server-driven firmware upgrade (`FakeSlimUpgrader`).** A dedicated sub-feature handles the Squeezebox firmware-upgrade handshake. It is detailed in [section 5b](#5b-the-fakeslimupgrader-20-december-2026) below.

### 5b. The `FakeSlimUpgrader` (20 December 2026)

This is one of the more interesting corners of the Slim client. It is a small C++ class &mdash; a constructor, `fn_0828d8`, and a UI/state machine, `fn_082a36` (the largest function in the cluster, 1,532 bytes) &mdash; reachable from exactly one place, `fn_17c656`, on the Slim client path. The constructor stores the literal tag `"FakeSlimUpgrader"` into the object (the usual Roku logging/RTTI pattern).

**What `fn_082a36` does, from the disassembly ([main-annotated.txt:220718](disasm/main-annotated.txt#L220718)):**

1. Reads a stored connection/capability value (`fn_073a94`); when it equals `4` &mdash; the **`slim` capability bit** &mdash; it enters this mode. So the screen only appears on the Slim path.
2. Shows the two-line prompt from `SR_SLIM_UP_BEGIN_L1`/`L2`: *"If the Slim Server is requiring a software upgrade, press SELECT now."*
3. Offers the choice (`SR_SLIM_UP_AUTO_L1`/`L2`): *"Press PLAY to start an automatic upgrade or SEARCH to enter a revision manually."*
4. In manual mode it shows `SR_SLIM_UP_REV_PROMPT_FORMAT` &mdash; *"revision: %2d (arrow keys to change)"* &mdash; so the user **dials a revision number up and down**, then presses PLAY (`SR_SLIM_UP_REV_USE`).
5. It then runs a **poll loop**: a ~10,000&nbsp;ms timeout (literal `0x2710`) checked about every 100&nbsp;ms (`0x64`), waiting for an internal state to reach one of two enum values (`0x1000b` / `0x10022`), while displaying `SR_SLIM_UP_RECONNECTING_FORMAT` *"Re-connecting at revision %d&hellip;"* and `SR_SLIM_UP_REV_FORMAT` *"(trying rev %d)"*.
6. It ends on `SR_SLIM_UP_SUCCEEDED` *"Upgrade succeeded!"*, `SR_SLIM_UP_FAILED` *"Upgrade failed."*, or `SR_SLIM_UP_CANCELLED` / `SR_SLIM_UP_CANCEL`.

**Why "Fake" (inference).** In the real Squeezebox world, SlimServer *pushes firmware to its players*: a Squeezebox reports its firmware revision in the `HELO`, and if the server has a newer image for that hardware it reflashes the player over slimproto &mdash; and a server may refuse to play to a player it considers stale. The SoundBridge is **not** a Squeezebox; it is a Roku running its own firmware and must never accept a Squeezebox image (that would brick it). The most plausible reading is therefore that the `FakeSlimUpgrader` **participates in the upgrade handshake so the server is satisfied, but never reflashes the unit** &mdash; the user-dialable "revision" being the number the device *claims* to the server, stepped manually until the server accepts the connection ("Re-connecting at revision %d…"). On that reading "Upgrade succeeded!" means the handshake was accepted, not that any Roku firmware changed.

The name, the UI, and the gating on the `slim` capability bit are **proven from the file**; the specific claim that it spoofs a revision without reflashing is an **inference** &mdash; confirming it would require tracing the actual slimproto bytes the class emits, which has not been done. If the inference holds, this is a compatibility *aid* rather than a limitation: it exists so a SoundBridge keeps working against servers that expect upgradeable players, which reinforces the conclusion below that 3.0.44 is built to get along with the SlimServer/LMS family, not to shed it.

**Confirmed on the unit (21 December 2026).** Connecting the M2000 to a current Lyrion Music Server (LMS 9.1.1) does reproduce this screen as the *"Software Update / Press and hold BRIGHTNESS to begin"* loop. LMS classifies the SoundBridge as `model=squeezebox`, whose rule in `Firmware/squeezebox.version` is `* 40`, so the player is treated as up-to-date only when it reports **exactly revision 40**. Dialling the claimed revision to 40 (by remote, or from the shell's `irman` when no remote is available) clears the loop, and the value **persists across a reboot** &mdash; so the inference above holds: the server is satisfied by the claimed number and no Roku firmware is changed. Step-by-step owner's guide: [Connect-Roku-SoundBridge-to-LMS.md](../guides/Connect-Roku-SoundBridge-to-LMS.md).

**On compatibility, and "support was dropped in later firmware".** Everything above is for the single version in hand, **3.0.44**. Within it, SlimServer support is complete and enabled, and the only version requirement is a *minimum* of server&nbsp;5. Modern Logitech Media Server is version 7&ndash;9, i.e. far above that floor and a direct lineal descendant of SlimServer, so **nothing in this image indicates incompatibility with a current LMS** &mdash; the stated requirement is comfortably met, and slimproto stayed broadly backward-compatible. What this file *cannot* show is whether a **later** SoundBridge firmware removed the feature: only 3.0.44 is available here, so reports that Slim support was dropped in a later build can be neither confirmed nor denied from this image. They would describe a different build, or possibly refer to the separate online "SqueezeNetwork" service rather than a local server. (**Update 21 December 2026:** a SoundBridge M2000 has now been connected to a current LMS and plays from it; see the confirmed note above and [Connect-Roku-SoundBridge-to-LMS.md](../guides/Connect-Roku-SoundBridge-to-LMS.md).)

## 6. The unit's built-in web server

The firmware contains a small website for the unit. It is stored as a block of about 105 KB from file offset `0x1f332f` to `0x20cbb9`, inside the main program (the 22 GIF pictures at `0x1efddc` to `0x1ff6aa` overlap its start). The pages are stored in a **tokenised binary form**, not as readable HTML: common tags are single bytes, and addresses are filled in at run time, so they cannot be read directly or opened in a browser as they are.

*Update 17 December 2026:* the tokens and run-time fill-ins are now worked out, and the pages are readable in `webpages/decoded/`. See [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 2.

What can be read:

- **Nine pages**, each beginning with a standard HTML 4.01 header at offsets `0x1f332f`, `0x1f36a3`, `0x1f3a1f`, `0x205229`, `0x205da5`, `0x207095`, `0x207c35`, `0x20b271` and `0x20bb41`. They share the layout of a header, a player block, a sub-menu and a content area. The menu links are `Presets.html`, `Config.html` and `Status.html`, with `NP.html` (now playing) shown in a frame.
- **Style and script files:** `Style.css`, `PresetStyle.css` and `PresetScript.js`. `PresetScript.js` is the drag-and-drop code for the preset editor. Its plain text is readable in the firmware (the references to `PresetName?`, `PresetLocation?`, `PresetNum?`, `PresetKind?`, `gStationData` and `gDragData`).
- **A refresh:** one page (the sixth, which has no menu header) refreshes itself every 10 seconds (`Refresh` 10). It is probably the now-playing frame (**inferred**).
- **Pictures** named in the pages: the transport buttons (`prev.gif`, `play-i.gif`, `play-a.gif`, `pause-i.gif`, `pause-a.gif`, `stop-i.gif`, `stop-a.gif`, `next.gif`, `rpt-off.gif`, `rpt-one.gif`, `rpt-all.gif`, `shuf-off.gif`, `shuf-on.gif`), `header.gif`, `header-oem.gif`, `header-radio.gif` and the model icons. The 22 GIF images have headers that look like real GIFs, but a normal decoder cannot read them; that is still unsolved (Firmware_Image_Format.md).
  - *Update 17 December 2026: solved.* The pictures are stored in chunks of up to 496 bytes, each with a 2-byte length; joined up, all 22 decode, and the 13 player buttons match what the M2000 serves. They are in `webpages/decoded/pictures/`.
- **A second set of page names** for the UPnP device's own presentation: `/SoundBridge.html`, `/SoundBridgeConfig.html`, `/SoundBridgeNP.html`, `/SoundBridgePresets.html`, `/SoundBridgeStatus.html`, `/SoundBridgeStyle.css`, `/SoundBridgePresetStyle.css` and `/SoundBridgePresetScript.js`, plus `Disabled.html`, `DisabledNP.html` and `Error.html`.

The unit serves these on port 80. Whether the web server is enabled depends on a setting; the pages `Disabled.html` and `DisabledNP.html` are the "web access turned off" replies (**inferred** from the names).

## 7. Support, safe mode and reset

- **Factory reset:** `ResetToFactoryDefaults` is an RCP command and a settings group, and the text has `FactoryDefaults` and `InstallationDefaults` groups. The shell command "clears CascadeSettings and reboots" is the matching reset on the settings flash. The `SR_RESETFD_*` messages (10 in the text file) are its on-screen wording.
- **Safe mode flash:** `flashprotect` writes protection on the M25P40 "safe mode boot rom" (the 512 KB Rom 0). It is not available on the M2000 tested.
- **Diagnostics:** "SoundBridge RunMode booted, performing system diagnostics...", `debug_assert`, `except assert|panic|alloc|...`, `phdebug` (a debug level for the `bgw200` Wi-Fi chip) and `urlLoggingEnable` are present. Some of these are shell commands and some are internal.

## 8. What is not known

- Whether any of the Roku servers still answer, and what they return. None was contacted.
- The exact request and reply formats of `presets.php`, `favorites.php` and `has_update.php`. The words are known; the layout is not. `Version1EncodedPreset` is a name only.
- Where on the settings flash the presets are written, and in what format.
- The code that builds the `debug4` report and the stream reports (needs a Blackfin disassembler).
- How to turn the tokenised web pages back into HTML. That needs the page template code, or a run on a real unit (fetch `/Presets.html` from port 80 on the M2000 and compare).
  - *Update 17 December 2026: done offline.* The phrase table and brand-settings table were found in the image, and all pages, stylesheets, the script and the UPnP files were turned back into text in `webpages/decoded/` (by `extract_web.py`). The script and both stylesheets match the files the M2000 serves byte for byte. See [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 2.

**A direct way to learn more, without a disassembler.** The unit's own web server is probably still reachable on port 80 on your M2000. Fetching its pages would show the rendered HTML, the preset editor form and its field values, which would fill the last gap above. That is a read-only request. It has not been done.

## Extracted files

Extracted by reading the firmware, in `documentation/firmware/`:

- `webpages/page1.html` to `page9.html`: the nine pages, raw bytes cut from the firmware (tokenised, so not readable in a browser).
  - Superseded by `webpages/decoded/`, which has the same pages as readable HTML.
- `webpages/_all_embedded_web_text.txt`: the whole web block in one file.
