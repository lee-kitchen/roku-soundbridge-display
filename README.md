# Roku SoundBridge display

## Three apps

| App | What it is for | Folder | Port |
|---|---|---|---|
| **Roku UI** | screens on the SoundBridge's display, and the rest of this README | `bin/` | 8090 |
| **Radio Guide** | the replacement for the Radio Roku website: stations, favourites, presets, stream relay and radio service | [`radiosite/`](radiosite/README.md) | 8095, relay 8096 |
| **Roku Remote** | a phone-friendly remote control | [`remote/`](remote/README.md) | 8094 |

Radio Guide and Roku Remote run without Roku UI. All three share code in `bin/py/`. Roku UI's Remote button opens
Roku Remote when it is running, and otherwise shows its own built-in remote.

## Roku UI

A web page and a small Python program that turn an old Roku SoundBridge (M1000, M1001 or M2000) into a programmable
display, a remote control and an internet-radio manager. It draws on the SoundBridge's own display through its telnet
"sketch" command, and controls it through its RCP port. It runs on any device that can run Python 3.9 or newer: a
Windows PC, a Linux or macOS machine, a NAS or a Raspberry Pi.

The M500 has a text-only display, so the drawing features (screens, icons, bars, images, sprites) cannot work on it; the remote
control and radio features can. See `documentation/manuals/Models_Comparison.md`.

> `documentation/manuals/Device_Notes_and_Build_Log.txt` is the original device notes and build log. It was written early on and
> stops around 2026-11-27, so parts of it are out of date (the default port is now 8090, and most of
> the features below did not exist then). This file describes the app as it is now.

**Full documentation:** open [`documentation/index.html`](documentation/index.html) for everything in one place: the user guide, the model comparison, the RCP and IRMAN command references, the Lyrion (LMS) connection guide, and the firmware research (how the firmware works, its menus, the emulator and the builder). This README is a summary.

**User guide:** with the app running, open `http://localhost:8090/guide/` (or use the **? Help** link on any page of the app, which opens that page's guide). The guide is in `bin/guide/`.

## Running it

**What it needs:** Python 3.9 or newer (it has been run with 3.12) and the packages in `bin/py/requirements.txt`: **Pillow** (drawing),
**tzdata** (time zones, needed on Windows) and **mutagen** (optional: reads song tags for the Music page). **ffmpeg** is only needed
to relay AAC radio streams (see Stream relay). The code has no Windows-only parts that I found; `ffmpeg.exe` is looked for in an `ffmpeg/` folder
next to `bin/` (or inside `bin/`), and `ffmpeg` anywhere on the PATH. It has been run on Windows with a SoundBridge M2000. The Linux, macOS and Raspberry Pi
routes follow from the code but have not been tried on this version.

**On a PC (Windows):** install Python 3.12, then double-click `Start-RokuUI-Python.cmd`. The first time it installs the packages in
`bin\py\requirements.txt` by itself (it needs an internet connection), then starts the app. Open `http://localhost:8090/`
(or the PC's address from a phone on the same network). Without the launcher: `py -m pip install -r bin\py\requirements.txt`, then
`python bin/py/roku_ui.py --lan --no-browser`.

**On Linux, macOS or a Raspberry Pi:** run `./bin/py/start-roku-ui.sh` (it starts with `--lan --no-browser`). The first time it installs the
packages by itself; if pip refuses system-wide installs (Raspberry Pi OS does) it makes a virtual environment in `.venv` and uses that. This needs
Python 3.9+ with `pip` and `venv`. For AAC relay install ffmpeg (`sudo apt install ffmpeg`). Open `http://<the device's address>:8090/`.
To start it at boot, use a systemd service or your system's own start-up list; this is not set up for you.

**On a Synology NAS:** Roku UI and Radio Guide run in Docker, built from this repository on GitHub. Follow
[Roku UI on a NAS](bin/guide/synology-roku-ui.html) and [Radio Guide on a NAS](bin/guide/synology-setup.html). To update,
commit and push, then stop the project in Container Manager and Build it. Spoken messages need Windows, so they are not
available there.

| Option | What it does |
|---|---|
| `--port 9000` | the web page port (default **8090**) |
| `--lan` | also answer other devices on your network (private addresses only) |
| `--ip 192.168.1.50` | the SoundBridge's address (otherwise it comes from the settings, or the first-run scan) |
| `--no-browser` | do not open a browser window |
| `--full-redraw` | fallback: clear and redraw everything on every change |

Only **one** copy of the program should drive the SoundBridge at a time. Two copies draw over each other.

## First run

If no SoundBridge has been set up, the page shows **Find your SoundBridge**. It scans your network for SoundBridges
(port 5555), shows each with its name and model, and **Use this one** saves it. With nothing found it offers **Skip**
("this can be configured later in Settings"). Settings has a **Find…** button next to the address for the same scan.

A new install starts from `bin/roku-config.default.json` (your preferred defaults, without addresses or secrets).

## The pages

The main menu has three groups. Each tile opens its settings in a popup; the page title and LCD preview stay at the top. Every page starts with its
first choice (Layout, Template, Feed...) in a collapsed panel, and all panels start collapsed.

**Device settings**

| Tile | What it does |
|---|---|
| **Roku settings** | the Roku's network (cable and Wi-Fi), power and standby, menu language, clock, about (model and software), restart, the software update trial (see below) and **Back up this app** (one file of your layouts, screens, playlists, short links, pictures, sprites and icons; the Home Assistant token and the program itself are not included) |
| **Radio presets** | the 18 presets and named preset banks (see below) |
| **Mini Remote** | a compact remote on its own page. The pop-up **Remote** in the header also has a sleep timer (15, 30, 60 or 90 minutes) that fades the volume out and pauses |
| **My Devices** | the SoundBridges on your network: add, name and remove them, and choose which one the page controls (see *Display models* below) |
| **Diagnostics** | reads everything the connected Roku will tell us, runs advanced checks while a spoken commentary plays through the Roku, and saves a detailed device report |
| **Demo** | a two-and-a-half-minute showcase with narration and music that the Roku plays itself. There is one for each kind of display: 512 x 32, 280 x 32, 280 x 16 and text-only. It changes nothing that is saved |

**Application Configuration**

| Tile | What it does |
|---|---|
| **Screen Playlists** | cycles through screens (any ready-made template, your own designs or your favourites), each for its own number of seconds, with transitions. Three lists: when something is playing, when nothing is playing, and standby |
| **Music Server** | the app's own UPnP playlists (see the end of this file) |
| **Connections** | places and secrets: weather location, Home Assistant, MQTT, National Rail token |
| **Custom** | the Screen library: your named screens (including the ready-made ones), a star on the ones the remote's Screens key flicks through, and the editor for building your own layout from widgets (text, time, date, images, icons, sprites, Home Assistant and MQTT values, countdown parts). The "days until" and "to go" parts can say days or sleeps, and the target and current date parts have a choice of date formats. Each countdown part can have its own target date, time and name in its properties; left blank it follows the first countdown part in the layout that has a date (so one date drives the days, the "days until" and the rest), or else the countdown chosen on the Countdown page. Each design is a file in `screens/` |

**Screen Displays** (the **More** button opens the list). These are the templates that screens are made from:

| Tile | What it does |
|---|---|
| **Message** | up to four lines of your own text, per-line font, size, alignment and scrolling |
| **Clock** | 15 templates (classic, seven-segment, dashboard, stacked, one line, analogue, two dials, big centre, binary, two time zones, time and weather, countdown, day bar, flip, ticker); time, day and date formats |
| **Now playing** | the playing track on the display. Templates: *Roku Default* (the Roku shows its own screen), classic, wide, big, countdown, title and album, track number, album art, equaliser, segments and sections (place the parts yourself). Radio streams show the date and/or time, the station name and an optional station icon. A level meter (visualiser) can be drawn from the Roku's live audio data |
| **Weather** | Open-Meteo weather; eight layouts (icon and temperature, forecast, big temperature, compact, high and low, minimal, rain, wind), with an option to cycle through chosen layouts |
| **Headlines** | RSS headlines; a feed list you can add to and delete from; optional stories, feed name |
| **Trains** | UK departures (National Rail through the Huxley service; an optional token) |
| **Flights** | live aircraft near your home, from the free community ADS-B feeds adsb.lol and airplanes.live; the route of the nearest few comes from adsbdb.com. No account or key. Code: `bin/py/flights.py` |
| **Countdown** | days to Christmas, a Disney holiday, a birthday and more (see below) |
| **Sprite Manager** | wandering characters and logos from the sprite library |

There is no separate page for MQTT or for "Auto". An MQTT value is a widget you place in a **Custom** layout (the broker is set in **Connections**).
The ready-made screen *Auto: now playing, otherwise the clock* does what the old Auto mode did, and the playlists choose what shows while something plays or not.

The app can also be installed on a phone's home screen as a web app (`bin/pwa/` holds its icons).

### Display models

**Several devices.** The **My Devices** tile (the first in the menu) keeps a list of your SoundBridges (name, address, model). Each has its own screens, playlists and display settings; one is in use at a time and the list in the status bar (bottom left of the page; on a phone, the left of the bottom bar) switches between them. They are stored in `app_config/devices.json`; the screen library, sprites and fonts are shared.

**Roku settings > SoundBridge model** is *Auto-detect* by default. You can also choose a device by hand (M2000, M1000, M1001, M500, R1000, M1001HR, M400PX, P-M1001, P-RADIO); the list matches `documentation/manuals/Models_Comparison.md`. The model sets the display size the layouts are built for: 512 x 32, 280 x 32, 280 x 16 or a text-only character display. Screens that need more room are swapped for ones that fit, text is trimmed and centred to the chosen width, and on a text-only model only the text screens, the remote and the radio features are offered. Only the M2000 has been tried on real hardware; the other sizes are checked in the preview.

### Remote control, countdown, library and radio presets

**The page.** The header along the top (black) has the Real VFD switch, the VFD brightness slider, Remote and the theme button. The status bar
along the bottom (black, desktop) has the SoundBridge list, the connection status, the source and what the unit is doing, progress badges and the
version. On a phone the bar along the bottom keeps only the SoundBridge list (left), Remote and the theme button (right). Closing a menu page puts
the display back on Now playing while something plays (asked of the Roku itself when the app's own reading is old), else on the screen playlist.

- **Remote** (header button): a pop-up remote with all the SoundBridge's keys, which relabel for the brightness menu.
  Opening it puts the SoundBridge on its own screen so menus are visible; the LCD preview mirrors that screen. The Remote's own small display (the VFD
  button) is drawn like the main one: the same green, frame and dot shape, without the glow. The power
  key switches the app's display off and the SoundBridge shows its own clock. Volume keys set the volume and show a bar.
- **Countdown** (More menu): days to Christmas, Halloween, Easter and more, or to a date you set (a Disney holiday, a birthday, a wedding).
  Pick a template card to show it; "Add my own countdown" takes a name, date and icon (yearly ones roll on). Choose the layout and count in
  days or sleeps. The icons are `sprites/Countdown/`; it is also a step type in playlists. Code: `bin/py/countdown.py`.
- **Library:** browse and play from the connected music server.
- **Radio presets:** *Maintains Presets* opens a window with the 18 presets: edit, delete, move up and down (Save order),
  pick an icon for each station, and apply a relay address to all. **Preset banks** keep a named copy of all 18 presets
  (save what is on the Roku now, put a saved bank back later; `app_config/presetbanks.json`). There are also **Check stations**, **Update icons** and **Random** (fills the empty slots with random stations of the kinds of music you choose). *Find a station* searches the free radio-browser.info
  directory, tests a station on the SoundBridge and adds it to a preset (optionally keeping its logo as the icon).
  **Update icons** fills in the icon of every station in the list that has none: first from the `radio - ...` pictures in
  an `images/` folder (if you have one), then from the station's logo in the directory, and with the default radio icon if nothing matches.

### Lyrion Music Server

The SoundBridge cannot be a Lyrion (Logitech Media Server) player: choosing a Lyrion entry on the unit shows "Software Update - press and hold BRIGHTNESS"
(never do that). The app is a bridge instead. Code: `bin/py/lyrion.py`.

- **Found automatically** with the one-packet UDP broadcast Lyrion's players use (port 3483; the reply gives the name, JSON port and version). A reply from
  127.0.0.1 (Lyrion on the same PC) is turned into this PC's address, which the SoundBridge can reach. The server is remembered in `app_config/lyrion.json`,
  looked for again if it stops answering, and can be typed under **Connections > Lyrion Music Server** (clear the box to search again).
- **Browse and play from the Remote:** the Source key (app mode) lists the sources that are there (see below). Lyrion is
  read through its JSON-RPC interface (`/jsonrpc.js`): artists, albums, playlists, search. Nothing on Lyrion is changed.
- **The Remote's sources:** in app mode the Source key lists Internet Radio, Lyrion (when it answers), the app's own media server and any other UPnP
  media server found on the network (`bin/py/sources.py`, `/api/sources`). The search is sent from each of the PC's addresses, because on Windows a search
  sent without choosing the network adapter can go out on a virtual one and find nothing; if it still finds none, the servers the Roku lists are offered.
  The chosen source is kept per SoundBridge in `app_config/source.json` (`POST /api/source`) and follows what starts playing. The Remote's
  Search key opens that source's search screen (Internet Radio: a station search, radio-browser.info, UK), and Lists its playlists (radio: the presets).
  Media servers found are remembered in `app_config/mediaservers.json`: one that misses a search (a Humax answers only some) is asked at its address and
  kept while it answers (forgotten after a month unseen), and the app's SSDP listener also adds servers that announce themselves (NOTIFY alive).
  In Roku mode the key goes to the unit. The source is shown on the Remote under the Roku label, and in the status bar along the bottom of the page
  with what the unit is doing ("⇄ Internet Radio · Now playing"; `source` and `npFresh` in `/api/state`, `GET /api/source`). Clicking either opens the
  Source list. While a list is looked up the Remote shows a busy cursor, a spinner and a sweeping bar.
- **One search screen per source:** choosing a source opens a search box that searches as you type (results under Artists, Albums, Songs), with a list
  of the source's ways to browse under it: Lyrion and this app's server have Albums / Artists / Playlists (the app's from `GET /api/music/list`, by the
  music folder's Artist/Album folders), another media server has its own folders.
- **Other UPnP media servers** (`bin/py/mediaserver.py`, `/api/media/home|browse|search`, `POST /api/media/play`): browsed through their
  ContentDirectory; many (a Synology among them) cannot search, so the app reads the server's "All music" list once (about 30 s for 43,000 songs)
  into `app_config/media-<id>.json`, read again after a day. Songs play through the Lyrion queue by UPnP (`lyrion.set_queue`), so Next / Previous
  and moving on work the same; title, length and cover come from what the server said when the song was queued. An artist plays at most 300 songs.
- **Videos as sound** (a TV recorder such as a Humax FVP-4000T, `GET /sound?u=`): video items, and sound in TV-style MPEG-TS files, are listed
  (marked with a square, "sound only") and played as MP3: the Roku asks the app, ffmpeg reads the video from the server and sends only its sound
  (`proxy.sound_only`), nothing is stored. Only addresses on a media server the app has found are converted. Copy-protected (DTCP) recordings
  are left out. Humax recording names ("Programme_20241117_1919") are shown as the programme and "Recorded 17 Nov 2024 19:19". A Humax
  sends 20 entries per request and does not always answer the search, and it refuses some recordings (the newest few here).
- **Playing (UPnP, the usual way):** the SoundBridge is also a UPnP renderer, so the app (`bin/py/avt.py`) gives it the song to play now
  (`SetAVTransportURI` + `Play`) and the one after (`SetNextAVTransportURI`), and the unit moves on by itself when a song ends. A background watcher notices the
  change and tells it the next song. The song's details are always sent with it: without them the unit plays but reports "Stop" and no address over RCP.
- **Playing (fallback):** if the unit does not take the UPnP request, the app uses the older way: the Roku treats a playlist address as one station and plays only
  its first entry, so each song is served as `/lyr/<n>.pls` (the media server's port) and `PlayStation`ed, and the watcher starts the next song when the elapsed
  time reaches the song's length. It also does that if the unit stops at the end of a song instead of moving on. Next and Previous on the Remote (and the page's
  own keys) skip in the queue either way. The queue (and which way it is playing, `mode` in `/api/lyrion/queue`) is saved in `app_config/lyrion-queue.json`
  and resumed after a restart. The unit cannot seek within a song by UPnP.
- **What the display shows:** the unit calls everything "Internet Radio", so the Now Playing code looks the song up in Lyrion from the address the unit reports
  (`resource[0] url`, `/music/<id>/download`) and replaces the artist, title, album, track, year, genre and length. The cover comes from Lyrion
  (`/music/<id>/cover_300x300_o`) through the same cover code as local music; without one a drawn disc is shown. Facts (origin, about) use the usual lookups.
- **Not done:** the unit's proper music mode (it browsing a Lyrion folder on the app's media server) was tried but the unit refuses to connect to that server while
  it plays a stream. Only MP3 has been tried. Starting something from the Remote switches the app to Now playing.

### UK radio station logos

The UK station icons in `images/` (files named `radio - <Station>.png`) were made from the free **RadioDNS UK** logo set:
<https://www.radiodns.uk/logos/RadioStationLogos_32x32.zip> (about 350 logos, 32x32). Each was converted to the white-on-black style the
display uses, and named after the station. They live in one place, the sprite library, category **Radio**: `sprites/Radio/<Station>.png`.
The presets, Now playing and **Update icons** find them there by the name `radio - <Station>.png`, so a picture dropped into
`sprites/Radio/` with the station's name is used straight away. A picture with that name in an `images/` folder (`radio - <Station>.png`; the folder is made when you upload a picture)
wins over the sprite, so you can still override one. To refresh the set, download the zip again and convert the pictures the same
way (`radiosearch._mono` in `bin/py/radiosearch.py` does the conversion).

### Stream relay

The old SoundBridge cannot play https or HLS (.m3u8) streams, and cannot play AAC. The app can relay them: it fetches the
stream and serves it as plain MP3 at `http://<this computer>:8090/radio?u=<address>`. AAC is converted with **ffmpeg**
(needed on every machine that relays AAC). Stream titles are passed through. If a relayed address is longer than the
190 characters a preset can hold, a short link (`/radio?s=<id>`) is stored in `app_config/shortlinks.json` instead.

### Sprites

A still sprite is just a picture: `sprites/<Category>/<Sprite>.png` (the category's `.category` file holds the settings its sprites share, and an
optional `<Sprite>.json` beside the picture holds one sprite's own). An animated or multi-state sprite is a folder:
`sprites/<Category>/<Sprite>/<State>/<pictures>`; adding a second picture to a flat sprite turns it into a folder. Add pictures, GIFs or whole folders from the page, or put files in the
folders by hand (the page's Refresh button picks them up). Categories: Cars (50 logos), Characters, Christmas, Countdown, Radio
(UK station logos) and music. Wide sprites bounce between the edges. Sprites also appear in the Custom layouts' Sprite widget.

## Files and folders

The guide's *Folders and files* page (`bin/guide/folders.html`) says which of these the app needs, which are optional and which it makes itself.

| Path | What it is |
|---|---|
| `bin/` | everything the program needs to run (not your data): the folders and files below |
| `bin/py/` | the program (`roku_ui.py` is the entry point) |
| `bin/guide/` | the user guide: one page per feature (`index.html` is the start), a shared `guide.css` and `guide.js` (the menu is built from the list in `guide.js`: add a line there for a new page). The app serves it at `/guide/` |
| `bin/ui.html`, `bin/pwa/`, `bin/menuicons/` | the whole web page, the icons that let a phone install it, and the menu icons |
| `app_config/` | your settings and secrets, all in one folder (see the next rows). An older install's files are moved in here the first time the app starts |
| `app_config/roku-config.json` | your settings (made and saved by the app) |
| `bin/roku-config.default.json` | the starting settings for a new install (no addresses or secrets) |
| `app_config/ha-token.txt`, `mqtt-password.txt`, `rail-token.txt` | secrets, one line each, written from Settings, never sent to the page |
| `app_config/lyrion.json`, `lyrion-queue.json` | the Lyrion server the app found (or you typed) and the Lyrion queue being played |
| `app_config/shortlinks.json`, `playlists.json`, `presetbanks.json`, `standby.json`, `devices.json` | short links for long relay addresses, the Music page's playlists, saved preset banks, the standby playlist, your list of SoundBridges (My Devices) |
| `screens/` | the Screen library: one file for each saved screen design |
| `sprites/`, `fonts/`, `icons/` | the sprite library (car and station logos, characters, countdown icons), your own `.ttf`/`.otf` fonts, the icon cache (Material Design icons, fetched on demand) |
| `images/` | optional: pictures you upload for the Custom layouts' Image widget. It is made on the first upload and is not there until then |
| `Start-RokuUI-Python.cmd` | double-click launcher for Windows (Linux, macOS and Raspberry Pi use `bin/py/start-roku-ui.sh`) |
| `bin/speech/` | the 14 short spoken clips (MP3) that Diagnostics plays through the Roku. They come with the app, so speech works on any computer; Windows and ffmpeg are only needed to make a new clip (`bin/py/speech.py`) |
| `bin/fontmetrics.json`, `bin/fontglyphs.json` | measured sizes and pixels of the Roku's built-in fonts, used for layout and previews |
| `radiosite/`, `remote/` | the Radio Guide and Roku Remote apps (see their READMEs) |
| `documentation/` | write-ups and notes, in three folders: `manuals/`, `blog/` and `firmware/` |
| `documentation/manuals/` | the SoundBridge manuals, and notes on models, firmware and commands (see below) |
| `firmware/` | `update.rok` and its unpacked `x/main.bin`, used for the firmware notes. They contain certificates: keep them private |
| `documentation/blog/` (`press-release.html`, `blog-post.html`, `images/`) | a one-page press release and a blog-style write-up of the app (each is a single file with its screenshots built in); `documentation/blog/images/` holds the screenshots on their own |
| `bin/py/requirements.txt` | the Python packages |
| `archive/` | old copies kept for rolling back (`ui.html`, config and earlier `.py` backups) and the app's first version (not used now). Nothing in it is needed to run the app |

Set `ROKU_DATA` to keep the settings, secrets and the data folders in another place.

## The manuals folder

| File | What it is |
|---|---|
| `Models_Comparison.md` | what separates the M500, M1000, M1001 and M2000, from the manuals; the M1001 guide calls the unit "M1000" |
| *(firmware)* | the firmware notes, image format, fonts, graphics, strings, servers and the interactive map now live in [`documentation/firmware/`](documentation/firmware/README.md) |
| `Device_Notes_and_Build_Log.txt` | the original device notes and build log from the app's first version: shell and RCP command lists, display findings, early design history (out of date in places) |
| `Roku-RCP-commands.md`, `.html`, `rcp-commands.json` | the 149 commands the Roku lists, which the app uses and which work. Rebuilt by `bin/py/rcp_report.py` each time the app starts (`--probe` retests the read-only commands first) |
| `all_v2.1.pdf`, `m1001-userguide-v2.5.pdf`, `roku m1000-2000-v2.0.pdf` | the Roku user guides |

## Modules in `bin/py/`

| File | Role |
|---|---|
| `roku_ui.py` | the web server, API and start-up |
| `screens.py`, `screenlib.py` | picks the scene, the display loop, Headlines and Trains; the Screen library |
| `link.py` | the telnet sketch link and the partial redraw |
| `engine.py`, `cells.py`, `fonts.py`, `tface.py`, `rectcover.py` | widgets, text cells, fonts and typefaces, rectangle cover |
| `clock.py`, `clock2.py`, `countdown.py`, `nowplaying.py`, `npview.py`, `npicons.py`, `trackinfo.py`, `weather.py`, `flights.py`, `sprites.py`, `levels.py` | the screens and what they show |
| `rcp.py`, `mirror.py`, `display.py`, `discover.py` | remote control, screen read-back, model detection, network scan |
| `proxy.py`, `shortlinks.py`, `radiosearch.py`, `presetbanks.py`, `sleeptimer.py` | stream relay, short links, station search and logos, preset banks, sleep timer |
| `upnp.py`, `musicsearch.py` | the UPnP playlists server, and search of the music folder |
| `lyrion.py` | Lyrion Music Server bridge: discovery, browsing, the queue, covers |
| `rcpclient.py` | one-off requests to the unit, shared by Radio Guide and Roku Remote |
| `roku_radio.py` | the replacement Roku Radio service (the server the unit asks for radio menus and favourites) |
| `fwserver.py`, `fwdns.py` | the software update trial (see below) |
| `rcp_report.py` | rebuilds the command report in `documentation/manuals/` |
| `splib.py`, `images.py`, `icons.py`, `backup.py` | sprite library, images, icons, back up and restore |
| `config.py`, `settings.py`, `util.py`, `net.py`, `feeds.py`, `ha.py`, `mqtt.py` | settings, secrets, helpers, data sources |

## Development notes

- Command line: `python bin/py/roku_ui.py [--lan] [--ip 192.168.1.149] [--port 9000] [--no-browser]`. `--lan` also allows phones and other computers
  (private network addresses only). On Linux, macOS, a Raspberry Pi or a NAS, `bin/py/start-roku-ui.sh` always adds `--lan`.
- Run only one copy at a time: the Roku allows one drawing session. The update trial needs ports 80 and 53, which some systems reserve;
  allow 8090 and 8091 on a firewall you may run.
- Testing without touching your real settings or display: set the environment variable `ROKU_CONFIG` to a copy of the config file and
  use `--ip 192.0.2.1` (an unreachable address).
- Version number: `bin/version.json` holds the version (`1.0.N`, where N is the commit number) and release date. A pre-commit hook in `.githooks/`
  updates it on every commit and adds it to that commit. Switch the hook on once in each clone with `git config core.hooksPath .githooks`.
  The page shows it next to the title (`/api/version` returns it), and the console prints it at start-up. Commits made on github.com do not bump it.
- Custom typefaces are drawn with Pillow, so a few fonts can differ by a pixel in height or a few in width from how the same font looks in
  Windows (the built-in Roku fonts are exact); Pillow has no synthetic bold, so bold text is drawn twice, 1 px apart.

## Things to know

- The SoundBridge uses port 4444 (drawing) and 5555 (remote control); they are fixed. This app uses **8090** (the page), **8091** (the playlists
  server, plus UDP 1900 for discovery), and, only while the update trial is on, **80** and UDP **53**.
- The SoundBridge handles only a few connections at once on those ports, and a connection that is dropped without `exit` can stay half open
  and lock out new ones until the unit is restarted. If you script it, always send `exit` (shell) before closing.
- Drawing speed is limited by the SoundBridge, about 19 ms per command, so everything is drawn in as few commands as
  possible and only the parts that change are redrawn.
- After the app lets go of the display (remote open, power off, Roku Default layout) the SoundBridge does not repaint
  by itself; the app flips its view mode and back to make it.
- Station logos are trademarks of their owners and are for private use.
- The page only answers private (home network) addresses. Do not forward its port to the internet.

## Music playlists (UPnP media server)

`bin/py/upnp.py` makes the app a small UPnP/DLNA media server (SSDP discovery on UDP 1900, HTTP on port 8091, `ROKU_UPNP_PORT`; `ROKU_UPNP=0` disables it).
The **Music** page edits the playlists (stored in `app_config/playlists.json`): internet radio streams (sent through the same relay as the presets)
and songs from an optional music folder. On the SoundBridge: Change Library, then the server, then Playlists or Music folder. API: `GET/POST /api/playlists`,
`GET /api/playlists/files?path=`. Only one copy of the app should have the server switched on.

## Software update trial and the firmware notes

Roku's update server (`soundbridgeupgrade.rokulabs.com`) no longer exists. **Roku settings > Software update** switches on a stand-in on this
computer: an HTTP server on port 80 (`bin/py/fwserver.py`) that answers the Roku's "is there an update?" question, and a small DNS server on UDP port 53
(`bin/py/fwdns.py`) that answers only that one name with this computer's address and passes every other lookup on to your router
(`ROKU_DNS_UPSTREAM`, default `192.168.1.1`). **It is a dry run.** It always sends a deliberately wrong MD5, so the Roku can fetch the file but stops before
it writes anything, and it switches itself off after 30 minutes.

For the Roku to find it, either make the name point to this computer in your router, or give the Roku this computer as DNS server 1 (and the router as
server 2) with the shell's `ipset` command, then restart it. Undo that with `ipset` and `A` (automatic), then restart. `softwareupgrade checknet` on the
Roku's shell shows whether it works. The size limit found for the Roku (about 1.9 MB) means the `update.rok` in `firmware/` cannot be installed as it is.
There is a test mode in the API (`POST /api/fwtrial` with `advertise` and `cut`) that claims a size and hangs up part-way. Everything found, and what
is still unknown, is in `documentation/firmware/Firmware_Notes.md`. Ports 80 and 53 must be free (on a Synology NAS, DSM's own web server usually holds 80).

## Licence

The code and writing in this project are free for **non-commercial** use under the [PolyForm Noncommercial License 1.0.0](LICENSE). You may use, copy and change them for personal use, hobby projects, research and charities. You may not sell them or use them for business without permission. Copyright (c) 2026 Lee Kitchen.

The licence does not cover Roku's firmware, manuals or trademarks, station and car-maker logos, or fonts, which belong to their owners. See [NOTICE](NOTICE). This project is not affiliated with or endorsed by Roku.
