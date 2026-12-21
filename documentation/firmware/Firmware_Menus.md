# SoundBridge on-screen menus: navigation, wording and what still works

Every menu the 3.0.44 firmware shows on the unit's own display, with the exact English text, how you get to it, and whether it still works now that Roku's servers are gone. Compiled 21 December 2026 from the English column of the string table (`IDR_SOUNDBRIDGE_STRINGS_table.tsv`, 764 strings) and the menu-building code (`fn_0993c6`, `fn_09977a` in `disasm/main-annotated.txt`).

The [firmware emulator](Firmware_Emulator.html) uses this page as its data: its menus, wording and "does it work" notes are the ones below.

Related: [Firmware_Display_Layouts.md](Firmware_Display_Layouts.md) (Now Playing, visualizers, Settings detail), [Firmware_Servers_and_Presets.md](Firmware_Servers_and_Presets.md) (the outside addresses this page refers to as "dead"), [Connect-Roku-SoundBridge-to-LMS.md](../guides/Connect-Roku-SoundBridge-to-LMS.md).

**How sure this is.** The wording is read straight from the string table, so it is exact. The *shape* of each menu (which items appear for which source) is read from the code and is solid for what is listed; where the order or the exact condition was not traced it says **inferred**. The "Works?" column is a reading of the URLs in [Firmware_Servers_and_Presets.md](Firmware_Servers_and_Presets.md): nothing was contacted, except where marked **(on the unit)**.

## 1. Keys and moving around

| Key | In a menu |
|---|---|
| **MENU** | opens the Main Menu of the current source (from Now Playing) |
| **Up / Down** | move through the items (on the 280×16 models one item shows at a time with ◀ ▶ markers; on the M2000 two lines show, the selected one inverted) |
| **Right / SELECT** | open the item, or accept |
| **Left / EXIT** | go back one level; EXIT cancels a dialog (`SR_DS_VFD_INST`: "SELECT to accept, EXIT to cancel.") |
| **PLAY** | plays the highlighted song, station or preset |
| **Item pop-ups** | the firmware has per-item pop-up menus (section 5); the key that opens them was not traced |

Text entry (search, names, passwords) uses the on-screen letter picker: *"Up and down arrows for OK, shift, delete. Left and right arrows choose letters. Select enters current letter."* (`SR_IT_TE_HELP_TEXT`). Searches need at least two characters (`SR_IT_2_CHAR_MIN`: "Please enter at least 2 characters").

An empty list says `<0 items. Press EXIT to go back>`.

## 2. Main Menu

The title is "Main Menu" (`SR_IT_MAIN_MENU`). The firmware has **no fixed top level**: the Main Menu is built for whichever *source* is active (a music library, internet radio, tuner, line-in), and the same routine adds the items below depending on the source type. Source type is a field the code compares against 5, 6 and 7, and against a second kind code (2 and 3) for Browse. Reading of the code:

| Item (exact text) | Token | Shown when |
|---|---|---|
| **My Favorites** | `SR_IT_MY_FAVORITES` | internet radio source (type 5) |
| **Top Stations** | `SR_IT_TOP_STATIONS` | internet radio source (type 5) |
| **Select Station** | `SR_IT_SEL_STATION` | station-list sources (types 6 and 7: tuner style, **inferred**) |
| **Playlists** | `SR_IT_PLAYLISTS` | music libraries that offer playlists |
| **Browse** / **Select Track** | `SR_IT_BROWSE`, `SR_IT_SEL_TRACK` | depends on the server's capability (**inferred**) |
| **Search** | `SR_IT_SEARCH` | all sources that support search |
| **Play Preset** | `SR_IT_PRESETS` | always |
| **Show Song Queue** | `SR_IT_SONG_QUEUE` | music libraries (not types 6 and 7) |
| **Show Now Playing** | `SR_IT_NOW_PLAYING` | always |
| **Settings** | `SR_IT_SETTINGS` | always |
| **Change Library or Configuration** | `SR_IT_SEL_SERVER` | normally; replaced by **Return to demo** (`SR_IT_DEMO_RETURN`) in demo mode |

The exact on-screen order was not traced; the emulator uses the order of this table. A server that does not support search shows "This server does not support search." (`SR_IT_NO_SEARCH`).

### 2a. Change Library or Configuration

This is the *source switcher*, and the way to everything else. It lists:

- every music server found on the network (UPnP, iTunes/DAAP, and SlimServer/Lyrion as `SlimServer %s`), each as **Play %s** (`SR_CZ_PLAYLIB_PREFIX`);
- the built-in sources: **Internet Radio** (`SR_RF_RADIO_TITLE`), **FM Radio** and **AM Radio** (tuner models only), **Line In**, **Flash Card Library**, **Internal Flash Library**;
- **System Configuration** (`SR_CZ_MENU_SETTINGS`), section 4;
- when nothing is found: **No music libraries found (why?)** and **Incompatible servers found (more)**.

While it connects the unit says "Looking for", "Connecting to", "Connected to"; on failure "Connection to server failed", "Too many users already connected", "Connection to server refused", "Incorrect password", or for a Lyrion/Slim server "Trying to contact %s" / "Couldn't connect to %s!" / "Lost connection to %s" / "Verify server is version 5 or greater.".

> Changing source while a Lyrion/Slim source is connected can reboot the unit. Change source from this menu, with the remote, rather than by starting other playback.

## 3. The submenus

### Browse (music library)

`Browse Menu` (`SR_IT_BROWSE_MENU`): **Browse Artists**, **Browse Albums**, **Browse Composers**, **Browse Genres**, **Browse Songs**, **Browse Server Containers**. Playlists is a separate Main Menu item. Choosing an artist or album offers `<Show all matching albums>` / `<Show all matching songs>`; a long list offers `<Refine This List>`.

### Search (music library)

`Search Menu` (`SR_IT_SEARCH_MENU`): **Search for Albums**, **Search for Artists**, **Search for Composers**, **Search for Titles**, **Search Keywords**. Each asks for text ("Album title:", "Artist:", "Composer:", "Song title:", "Keyword:").

### Internet Radio source

- **My Favorites**, **Top Stations**.
- **Browse**: **Browse Names**, **Browse Genres**, **Browse Locations**, **Browse Languages**.
- **Search**: **Search by Name**, **Search Station Info**.
- Refine a station list: **Specify Genre**, **Specify Country**, **Specify Language**, **Show Only Favorites**, **Show Only Top Stations**.

### Play Preset

Lists the 18 local presets (banks A, B, C of six, see Firmware_Servers_and_Presets.md section 4; alarm text names them `Preset A1`). Empty ones say "Empty Preset"; broken ones "Invalid Preset" or "Preset playback failed."; one that needs the network says "Preset requires an active network connection". Saving: **Save Preset: %s…**, then "Preset saved".

### Settings (`SR_IT_SETUP_MENU`, "Settings Menu")

In the order the code adds them:

1. **Visualizer Settings…**: **No visualization**, **Partial-screen visualization**, **Full-screen visualization**, **Select visualizer…** (Clock, Frequency Analyzer, Horizontal VU-Meter, Oscilloscope, Vertical VU-Meter, Voice Print).
2. **Elapsed Time Display Settings…**: **Always show elapsed time**, **Hide elapsed time automatically**, **Never show elapsed time**.
3. **Return to Now Playing when idle**
4. **Scroll long info in Now Playing**
5. **Display Composer for Classical works**
6. **Fixed volume output (line level)**
7. **Use embedded volume adjustment**
8. **Use embedded start & end times**
9. **Skip items un-checked in iTunes**
10. **Pass multichannel audio**

**Display** (brightness, contrast, **Text Size**) is a separate group (`SR_DS_*`): reached with the BRIGHTNESS key; the instruction is "SELECT to accept, EXIT to cancel." ([Firmware_Display_Layouts.md](Firmware_Display_Layouts.md) section 2 lists Text Size under Settings → Display).

## 4. System Configuration

Under Change Library or Configuration. Wording (`SR_CZ_*`):

| Item | What it does | Works? |
|---|---|---|
| **Software Version** | shows `Version: 3.0.44` | Yes |
| **Software Upgrade** → **Check for software upgrade** | asks `soundbridgeupgrade.rokulabs.com`; also offers "Upgrade from SD card?" (local) | **Internet check fails.** The host does not exist: the unit shows "Contacting Server" then "Failed to contact server" **(on the unit)**. The local-card route is untested |
| **Network Configuration** | Wired Ethernet Status, Wi-Fi Status, **Select Wi-Fi SSID & Password** | Yes (local) |
| **Network Control** | **Enable** / **Disable** UPnP and web-browser control ("Network control is now enabled") | Yes. Needed for the app and the web UI |
| **Data Upload** | opt out of the usage report to Roku ("Data upload is now disabled") | Harmless; the report goes to a dead host. Safe to disable |
| **Restart $product** | "Restarting SoundBridge…" | Yes |
| **Reset to Factory Defaults** | "This will clear stored preferences. Do you wish to continue?" | Yes |
| **Exit** | back | Yes |

## 5. Pop-up item menus

Opened from a highlighted item or the playing song: **Play %s**, **Add %s to Song Queue**, **Insert %s next in Song Queue**, **Get %s info**, **Skip to "%s"**, **Play %s next**, **Remove %s from Song Queue**, **Stop**, **Stop and Clear Song Queue**, **Tune to %s**, **Play Preset…**, **Save Preset: %s…**, **Turn Screen Off** ("Press any key to restore screen."), and for radio **Add station to My Favorites** / **Remove station from My Favorites**.

## 6. What works and what does not

The unit's *local* functions are untouched by the missing servers. What breaks is everything that asked a Roku-run web service for data. The addresses are in [Firmware_Servers_and_Presets.md](Firmware_Servers_and_Presets.md) section 1; the missing-name status of the update host is confirmed, the rest are **inferred** from the services being retired.

| Menu / feature | Needs | Works? | What you see |
|---|---|---|---|
| Music library: Browse, Search, Playlists, Song Queue, Now Playing (iTunes/DAAP, UPnP) | your own server | **Yes** | normal |
| Lyrion / LMS (SlimServer) | your LMS, revision set to 40 | **Yes** (**on the unit**) | normal once the update loop is cleared ([guide](../guides/Connect-Roku-SoundBridge-to-LMS.md)); display is basic, with a "Software Update" loop until revision 40 is set |
| Play Preset (stored on the unit) | the stream itself | **Yes** | plays if the stream URL is plain HTTP MP3/AAC/WMA that still exists. HTTPS streams are not supported by this firmware (**inferred**; see the nginx proxy note in Firmware_Notes.md) |
| Internet Radio → **Top Stations** | `radioroku.com/services/` | **No** | "Failed to load stations." |
| Internet Radio → **Browse** Names / Genres / Locations / Languages | `browse.php`, `browse_stations.php` | **No** | "Failed to load browse data." |
| Internet Radio → **Search Station Info**, **Search by Name** | `radioroku.com/services/` | **No** | "Search failed." |
| Specify Genre / Country / Language, Show Only Favorites / Top | same | **No** | the refine list never fills |
| Internet Radio → **My Favorites**, Add / Remove station | `favorites.php`, a Radio Roku account | **No** | "To edit My Favorites, your SoundBridge must be assigned to a Radio Roku account. See http://www.radioroku.com for details." / "Unable to change Favorite status because an error occurred." |
| Preset sync with the Roku Radio account | `presets.php`, `has_update.php` | **No** | nothing; local presets are unaffected |
| Software Upgrade → Check for software upgrade | `soundbridgeupgrade.rokulabs.com` | **No** (confirmed) | "Failed to contact server" |
| Terms-of-service prompt before an upgrade | `rokulabs.com/tos` | Not reached | only appears after a successful check |
| Time set at start-up ("Trying to set time…") | `time.rokulabs.com` | **Unknown** | not tested; the clock can also be set by hand (RCP `SetTime`) |
| Data Upload, "now playing" and stream reports | `radioroku.com/services/url_*.php`, `debug4` | **No**, and nothing is lost | silent |
| "Visit http://radioroku.com to get the most from Internet radio!" message | none | Message still appears | the link is dead |
| Help links on the unit's web pages | `rokulabs.com/redirects/...` | **Unknown** | not tested |
| Settings, Display, Visualizers, Standby clock, Alarms | local | **Yes** | normal |

**To make the menus honest.** Two options are open: hide the Roku Radio entries in the firmware builder, or supply replacement endpoints for `radioroku.com/services/` (browse, favourites, presets). Neither is done; the endpoint request and reply formats are not known (Firmware_Servers_and_Presets.md section 8).

## 7. Where each part is in the emulator

[Firmware_Emulator.html](Firmware_Emulator.html) has a **source** switch (Music server / Internet Radio), the Main Menu above, all submenus in sections 3 and 4 with the firmware's own text, and a status line under the display for every item: working, needs a retired server, or unknown. Choosing an item that needs a retired server shows the firmware's real error text. The status line also names the Roku address each failing item asks (for example `www.radioroku.com/services/favorites.php`). The **Pop-up menu** button opens the section 5 item menu for the chosen source: for a station, *Add station to My Favorites* and *Remove station from My Favorites* show the Radio Roku account error. Which entries appear for a song versus a station is inferred.
