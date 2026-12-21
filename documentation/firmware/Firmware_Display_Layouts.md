# On-device UI: Now Playing, visualizers and display layouts

What the 3.0.44 firmware puts on screen once it is running: the home menu, the
Now Playing screen and the controls that reshape it, the six visualizers, the
Settings and Song Info screens, and the Standby clock. Compiled 21 December 2026
from the resource strings (`disasm/strings.tsv`, `IDR_SOUNDBRIDGE_STRINGS_table.tsv`)
and the handler functions (`disasm/functions.tsv`); the menu wording is quoted
from the English column of the string table. A few points were checked on a real
M2000 and are marked **(on the unit)**.

This is the source for the "On the device" sections of
[Firmware_How_It_Works.html](Firmware_How_It_Works.html).

## 1. The home menu (confirmed)

The full menu tree, exact wording, navigation and which items still work without Roku's servers are in [Firmware_Menus.md](Firmware_Menus.md).

The top-level menu is assembled by `fn_0993c6` (`0x993c6`) from a fixed list of
item tokens: `SR_IT_BROWSE`, `SR_IT_SEARCH`, `SR_IT_PRESETS`,
`SR_IT_NOW_PLAYING` ("Show Now Playing") and `SR_IT_SETTINGS`, plus the context
items a source adds — `SR_IT_SEL_STATION`, `SR_IT_MY_FAVORITES`,
`SR_IT_PLAYLISTS`, `SR_IT_TOP_STATIONS`, `SR_IT_SEL_TRACK`, `SR_IT_SONG_QUEUE`,
`SR_IT_SEL_SERVER`. Because every item is a resource token, the same menu is
drawn in all eleven languages.

List screens (artists, albums, songs) are drawn by shared code at `0x39a50` and
`0xd6cfc`. Each **measures its own font and picks a matching icon set** — small,
large or huge — so the Text Size setting (section 2) changes the whole look of a
list, not just the text ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 1).

## 2. Now Playing layout controls (confirmed)

There is no single "layout" setting. The Now Playing screen is composed from four
independent controls; their combination gives the different looks (full-screen
visualizer, two-line title/artist, one big title line with a progress bar, …).

| Control | Menu | Choices | What it changes | Where |
|---|---|---|---|---|
| **Visualization mode** | Settings → Visualizer Settings… | No / Partial-screen / Full-screen; *Select visualizer…* | whether a visualizer shows and whether track text shares the screen | `fn_1a0dc6`; prefs `SB_IT_VIZ_NAME`, `SB_IT_VIZ_BITS` |
| **Text Size** (one-line vs two-line) | Settings → Display → Text Size | font families 10, 11, 12, 14 (+ 8-px, 32-px) | a large font fills one line; a smaller one fits two, and icons scale with it | `display_settings_text_size_menu` (`0x7ce2a`); prefs `SB_FONT_ID`, `SB_TWO_LINE_FONT_ID` |
| **Elapsed time** | Settings → Elapsed Time Display Settings… | Always / Auto-hide / Never | shows or hides the elapsed-time / progress line | `fn_09977a` |
| **Scroll long info / Composer** | Settings | on / off | long titles scroll instead of truncating; a Composer line is added for classical works | `fn_09977a` |

A related control, `SR_IT_SETUP_NP_TIMEOUT` ("Return to Now Playing when idle"),
drops the screen back to Now Playing after a period in the menus. The one-line /
two-line behaviour is the Text Size font swap, documented in
[MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md) section 1 and
[Firmware_Image_Format.md](Firmware_Image_Format.md).

## 3. The six visualizers (confirmed)

Each visualizer is its own class with a name/identifier accessor. The Visualizer
Settings menu (`fn_1a0dc6`) both chooses the active one (`SB_IT_VIZ_NAME`) and
sets its framing (`SB_IT_VIZ_BITS`).

| On-screen name | Resource token | Accessor | Address |
|---|---|---|---|
| Clock | `SR_VIZ_CLOCK` | `fn_05b37c` | `0x05b37c` |
| Frequency Analyzer (spectrum) | `SR_VIZ_FREQ` | `fn_08bcfa` | `0x08bcfa` |
| Horizontal VU-Meter | `SR_VIZ_HORIZ_VU` | `fn_090b88` | `0x090b88` |
| Oscilloscope | `SR_VIZ_SCOPE` | `fn_1596e6` | `0x1596e6` |
| Vertical VU-Meter | `SR_VIZ_VERT_VU` | `fn_19c4f6` | `0x19c4f6` |
| Voice Print | `SR_VIZ_VOICEPRINT` | `fn_1a1428` | `0x1a1428` |

The framing is chosen with `SR_IT_SETUP_NO_VIZ` ("No visualization"),
`SR_IT_SETUP_PARTIAL_VIZ` ("Partial-screen visualization"),
`SR_IT_SETUP_FULL_SCREEN_VIZ` ("Full-screen visualization") and
`SR_IT_SETUP_SELECT_VIZ` ("Select visualizer…"). The RCP command
`ListVisualizers` returns all six **(on the unit)**, matching this set
([Firmware_Notes.md](Firmware_Notes.md)). The visualizer draw code uses the
8-pixel font (around `0x159fa2`–`0x15b958`, beside the Oscilloscope).

## 4. The Settings menu (confirmed)

Built by `fn_09977a`. Besides the Visualizer and Elapsed-time submenus:

- `SR_IT_SETUP_NP_TIMEOUT` — "Return to Now Playing when idle"
- `SR_IT_SETUP_NP_SCROLL` — "Scroll long info in Now Playing"
- `SR_IT_SETUP_COMPOSER` — "Display Composer for Classical works"
- `SR_IT_SETUP_FIXED_VOL` — "Fixed volume output (line level)"
- `SR_IT_SETUP_USE_EMB_VOL` — "Use embedded volume adjustment"
- `SR_IT_SETUP_USE_EMB_START_END` — "Use embedded start & end times"
- `SR_IT_SETUP_SKIP_UNCHECKED` — "Skip items un-checked in iTunes"
- `SR_IT_SETUP_MULTICHANNEL` — "Pass multichannel audio"

The **Elapsed Time Display** submenu (`SR_IT_SETUP_ELAPSED_SUBMENU`) offers
`SR_IT_SETUP_ELAPSED_SHOW` ("Always show elapsed time"),
`SR_IT_SETUP_ELAPSED_AUTO` ("Hide elapsed time automatically") and
`SR_IT_SETUP_ELAPSED_HIDE` ("Never show elapsed time").

The **Display** settings (`SR_DS_*`) hold `SR_DS_BRIGHTNESS`, `SR_DS_CONTRAST`
and `SR_DS_TEXT_SIZE`; an ambient light sensor can nudge brightness
(`SR_DS_SENSOR_DARK` / `SR_DS_SENSOR_LIGHT`).

## 5. The Song Info screen (confirmed)

A scrollable detail screen, formatted by `fn_16fc30`, listing everything the
server reported about the current track. The `SR_IT_SONG_INFO_*` fields are:
Title, Artist, Composer, Album, Year, Duration, Genre, Rating, Track, Disc, Kind,
Description, Region, Language, Bitrate (kbps), Sample rate (kHz), Size
(bytes/KB/MB), BPM, Volume adjustment, Start & End times, and the source URL.
Missing values are omitted; `SR_IT_SONG_INFO_FAILED` ("Failed to load song
information.") is shown on failure.

## 6. Standby clock formats (confirmed)

In Standby mode the device shows a clock whose date/time format is cycled live
with the up/down keys — `SR_SM_INTRO` carries the note *"the up and down arrows
change display formats."* The formats are rendered by `fn_180e28` and `fn_1811fa`
from `SR_SM_DATE_FMT` and `SR_SM_TIME_FMT`, with day/month names from
`SR_SM_SHORT_DAY_TOKENS` and the related tokens. Left/right adjust brightness;
turning brightness fully down disables the clock.
