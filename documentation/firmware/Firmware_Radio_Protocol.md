# Roku Radio service: what the unit expects back

Goal: work out the reply format of the retired Roku Radio endpoints (`radioroku.com`) so they can be replaced by our own server. This page is read from the main program (`disasm/main-annotated.txt`, function names are `fn_xxxxxx`). Nothing here has been tested against a unit yet.

Related: [Firmware_Servers_and_Presets.md](Firmware_Servers_and_Presets.md) (the addresses), [Firmware_Menus.md](Firmware_Menus.md) (which menu items need them).

**How sure this is.** The tag names below are **confirmed**: they are string compares in the parser, and the unit prints an error naming the tag it wanted if the reply is wrong. The state table in section 1 is read from the code. The meaning of each field is **inferred** from which handler checks which name. The request method (GET or POST) and the values of `Type` are **not yet read**.

## 1. Shape of a reply

The reply is **XML**, sent gzip-compressed (the unit asks with `accept-encoding: gzip` and checks `content-encoding`). The parser is a state machine: two tables of handlers, one for start tags (at 0x25a900) and one for end tags (at 0x25a968), indexed by a state number kept in the request object (offset 0x67c). The handlers are `fn_12a6b0` to `fn_12b156`.

**Fields are child elements with text, not attributes.** (Corrected 21 December 2026; the first version of this page said attributes.) The start-tag handler for `result` rejects anything but `Count` or `sort` *as a tag*, and the end-tag handlers read each tag's text. For example a genre is `<name>Rock</name>`.

### The states (read from the start-tag handlers)

| State | Reached by | Accepts next |
|---|---|---|
| 0 | start | `response` (state 1) |
| 1 | inside `response` | `result` (3), `client` (2), `Presets` (6), `values` (8), `Stations` (4), `Genres` / `Languages` / `Countries` (10) |
| 3 | inside `result` | `Count`, `count` or `sort` |
| 4 | inside `Stations` | `Station` only (state 5) |
| 5 | inside `Station` | any tag; each closing tag with its text is read by `fn_12a072` |
| 6 | inside `Presets` | `Preset` only (state 7) |
| 7, 8 | inside `Preset`, `values` | any tag; read by `fn_12a2a0` |
| 2 | inside `client` | any tag; read by `fn_12aeb8` |
| 10 | inside `Genres`, `Languages`, `Countries` | any tag; only `name` is kept (`fn_12aaa4`) |

### Messages the unit prints (confirmed strings)

| Message | Meaning |
|---|---|
| `First tag should be 'response' not %s` | the document must start with `<response>` |
| `First tag in 'response' should be 'result' not %s` | the tag after `<response>` is not one of the seven in state 1 (the message names only `result`) |
| `Expecting 'Count' or 'sort' in 'result' but got %s` | something else inside `<result>` |
| `In Presets, got %s instead of Preset` | a `<Presets>` list holds only `<Preset>` |
| `Expecting 'Station' not %s` | a `<Stations>` list holds only `<Station>` |
| `Finished, but got %s` | extra content after the end |
| `Looking for 'response' not closing %s` | the last closing tag must be `</response>` |
| `UNKNOWN: %s = %s` | a tag it does not know inside a Station or Preset (logged, then ignored) |
| `%d items of %d received` / `%d items received` | logged after a list is read; the second number is `Count` |

## 2. Skeleton (inferred)

```xml
<response>
  <result><Count>2</Count><sort>alpha</sort></result>
  <Stations>
    <Station>
      <name>Retro Mix Radio</name>
      <url>http://example/stream</url>
      <Description>80s and 90s hits</Description>
      <Genre>80s</Genre><Country>UK</Country><Language>English</Language>
      <id>1234</id><Rating>4</Rating><favorite>true</favorite>
    </Station>
  </Stations>
</response>
```

Not known: whether `result` must come first or may follow the list, and whether the total `Count` is read from `<result>` only. The server puts `result` first.

## 3. Pieces

| Element | Children the unit reads | Where |
|---|---|---|
| `result` | `Count` or `count` (a number, read with `atoi`), `sort` (only the value `alpha` is compared) | `fn_12a760`, `fn_12ae02` |
| `Station` | `name` or `Name`, `url`, `Description`, `Genre`, `Country`, `Language`, `id` or `Id`, `Rating`, `favorite` (only the value `true` is compared) | `fn_12a072`, called from `fn_12ac18` |
| `Genres`, `Languages`, `Countries` | `<name>text</name>` entries | `fn_12aaa4` |
| `Presets` | `Preset` entries; their children are `name`, `type`, `preset` (a number) and `value`; `type` and `value` are compared with `Version1EncodedPreset` | `fn_12ab96`, `fn_12a2a0` |
| `values` | the same four children (a top-level form of one preset) | `fn_12ab6a`, `fn_12a2a0` |
| `client` | `mac`, `update`, `name`, `netControl`, `friendlyName`, `Read` | `fn_12aeb8` |

`client` looks like the reply to the presets and favourites sync: it carries the unit's friendly name and whether network control is on, and `update` is the flag `has_update.php` answers.

## 4. Requests (partly read)

**Method (inferred, 21 December 2026).** The firmware has three HTTP wrappers: `fn_042918` (PUT), `fn_04293a` (POST) and `fn_042960` (the default). The POST wrapper is called only by the usage-report and `has_update.php` code. The browse, station, favourites and presets code uses a different path (`fn_042c7c`), so those are most likely **plain GET requests with the parameters in the query string**. The helper that adds each parameter (`fn_04f48e`) URL-encodes it. Not yet confirmed on the wire.

- `browse.php`: sends `Type` (the values 1, 2 and 3 appear in the code), `Start` and `Count` (both `%d`), plus the unit's MAC (`%02X:%02X:%02X:%02X:%02X:%02X`). Built in `fn_1290d6`.
- `browse_stations.php`: sends `Name`, `Genre`, `Country`, `Language`, `Keyword`, `Start`, `Count`, and the flags `Top` and `Favorites` (value `true`). Built in `fn_1294ba`.
- `get_station.php`: fetches one station (`Id`). Built in `fn_129aae`.
- `favorites.php`: sends `delete` to remove a favourite. Built in `fn_128e8c`.

## 5. Read on 21 December 2026 (second pass)

- **`Type` in `browse.php`** is one of the strings `"1"`, `"2"`, `"3"` (set in `fn_1290d6`). It comes from an internal browse kind: kind 5 sends `1`, kind 0 sends `2`, kind 4 sends `3`. Kinds 1, 2 and 3 send no request at all (the code jumps straight to the end), so they are probably served from a cached list. Which kind is Genres, Languages or Locations was **not** traced. The reply tag does not tell the unit anything: `Genres`, `Languages` and `Countries` are parsed identically, so the server has to know what each `Type` means. The test server has a `--typemap` option for this.
- **Every station field is optional.** When `</Station>` arrives the unit builds the station from whatever it collected; a missing field becomes an empty string (`fn_12ac18`). So a reply with only `<name>` and `<url>` is valid.
- **`get_station.php`** sends `Id` and the unit's `mac` (`fn_129aae`) and its reply goes through the same parser as the others, so it should return a `<Stations>` list with one `<Station>`.
- **Paging:** `Start` and `Count` are sent as decimal numbers (`%d`). The unit logs `%d items of %d received`, so the total `Count` matters for long lists.

## 5b. Confirmed on a real unit (21 December 2026)

The test server ([roku_radio.py](../../bin/py/roku_radio.py)) was run on a PC, with the unit's DNS 1 set to that PC (`ipset`, then a reboot) and [radio_trial.py](radio_trial.py) answering only the `radioroku.com` names. **The unit accepted the XML replies and showed the stations and lists.** What the unit sent (from the server log):

| On the unit | Request (HTTP/1.0 GET, plain `http://`) |
|---|---|
| Top Stations | `/services/browse_stations.php?Top=true&Start=0&Count=25&lang=eng&loc=GB&Mac=00:0D:4B:03:A5:6F` |
| Browse Names | `/services/browse_stations.php?lang=eng&loc=GB&Mac=...` (no `Start` or `Count`) |
| Browse Languages | `/services/browse.php?Type=1&lang=eng&loc=GB` |
| Browse Genres | `/services/browse.php?Type=2&lang=eng&loc=GB` |
| Browse Locations | `/services/browse.php?Type=3&lang=eng&loc=GB` |
| Search by Name | `/services/browse_stations.php?Name=%25he%25&lang=eng&loc=GB&Mac=...` (the text `he`, wrapped in `%` wildcards) |

What this settles:

- **Method:** plain GET with a query string, HTTP/1.0. This was inferred before; it is now confirmed.
- **`Type`:** 1 = languages, 2 = genres, 3 = locations (countries). (The first guess had 1 and 2 swapped; the unit showed genres under Languages until the mapping was corrected.)
- **Extra parameters:** the unit also sends `lang` (here `eng`), `loc` (here `GB`) and, for station requests, `Mac`. They come from the unit's own settings; the test server ignores them.
- **Search text** arrives wrapped in `%` characters, SQL style, so a server must strip them before matching.
- **The skeleton in section 2 works:** `<response>`, `<result><Count>..</Count><sort>..</sort></result>`, then the list. `result` first was accepted.
- **Names** were resolved through the unit's DNS: it asked only for `www.radioroku.com` (and the update host), not `services1.radioroku.com`, during these tests.
- **Display:** the M2000 shows two lines at a time, so a list of 4 stations shows as 2 until you scroll.

**Playing a station works (confirmed).** Choosing a station makes the unit call `/services/get_station.php?Id=<id>&lang=eng&loc=GB&mac=<MAC>` (note the lower-case `mac`), then play the `<url>` from the reply. With a fake address the unit repeated `get_station.php` about 28 times (it retries when the stream fails); with a real, playable address it asked once or twice and played. Both searches work: **Search by Name** sends `Name=%text%`, **Search Station Info** sends `Keyword=%text%`.

**Favourites: adding works (confirmed).** The unit sends `GET /services/favorites.php?lang=eng&loc=GB&add=<station id>&mac=<MAC>` (a removal uses `delete=<id>` in place of `add`). The reply is **not XML**: the unit reads only the **first character** of the body (`fn_128e8c`). `1` shows "Station added to My Favorites" (or "Station removed from My Favorites"); `0` shows the "must be assigned to a Radio Roku account" message; anything else shows "Unable to change Favorite status because an error occurred." With an XML placeholder the unit did not report success; with a plain `1` it did.

**`has_update.php`** (read from `fn_12722a`, not yet seen on the wire): the unit sends the request with its MAC and compares the answer with the text `true`, which would mean the presets changed on the server. The test server answers `false`.

**My Favorites list and removing: confirmed.** The My Favorites menu sends `browse_stations.php?Favorites=true`, and the stations returned in the normal `<Stations>` list appear (BBC R2 showed after being added). Removing sends `favorites.php?delete=<id>`, answered with `1`, and the unit shows "Station removed from My Favorites". The test server keeps the favourites in memory only, so they are lost when it stops.

**Saving a preset: confirmed.** Saving a station to a preset slot makes the unit **POST its whole preset list** to `/services/presets.php` (`Content-Type: text/xml`, about 3.4 KB for 18 presets). The body is XML of a different shape from the replies, and it shows the element names the unit uses for presets:

```xml
<request>
  <client><mac>00:0D:4B:03:A5:6F</mac><update>Overwrite</update></client>
  <Presets>
    <Preset><name>BBC R2</name><type>Url</type><id>2</id><preset>A1</preset><value>http://.../radio?u=...</value></Preset>
    <Preset><name>Heart 80s</name><type>Url</type><id></id><preset>A2</preset><value>http://...</value></Preset>
    ...
  </Presets>
</request>
```

`<id>` is the station's id when the preset was saved from a station list, and empty for presets that were not. The unit carried on normally after a placeholder reply, so the exact answer to the POST does not matter for saving. The test server stores the posted list (in the temp folder) and returns it for a later `GET presets.php?mac=...` using the element names the unit's reader knows (`name`, `type`, `preset`, `value`; it does not read `<id>`). That GET reply is **not yet seen on the wire**: it is the reader-side format from the code, and should be checked by restarting the unit with a stored list.

**What the unit asks at start-up (confirmed, 21 December 2026).** After a reboot with the test server running the unit asked for: `GET /cgi-bin/debug4?...` (the usage report) and `GET /cgi-bin/check-for-upgrades?mymac=...&myver=3.0.44` (both for `soundbridgeupgrade.rokulabs.com`, answered 404 by the radio server), and `GET /services/get_station.php?Id=<last station>&mac=...`, which is how it resumed the radio station that was playing. It made **no** `presets.php` or `has_update.php` request. So the unit does not pull presets from the server at start-up; it only sends them (the POST above) when a preset is saved. The consequence for a permanent server: it must keep answering `get_station.php` for every station id it has ever given out, because the unit remembers the id, not the address.

Not yet seen on the wire: a `GET presets.php` and `has_update.php` (they may only be used when an account is assigned).

## 5c. Server-to-unit preset sync (confirmed on the M2000, 22 December 2026)

A server can change a unit's presets. Seen on the wire:

1. Every 10 minutes: `GET http://services1.radioroku.com/has_update.php?mac=<MAC>&clear=true`.
2. The reply must start with `1` (`fn_12722a` compares the first byte). `true` is ignored; it is the value of the `clear` parameter, not the expected answer (correcting section 5).
3. The unit at once sends `GET http://www.radioroku.com/services/presets.php?mac=<MAC>&loc=GB`.
4. It applies the gzip XML `<response><Presets><Preset><name/><type>Url</type><preset>A1</preset><value/></Preset>...`. Renaming C6 on the server renamed it on the unit.

- The check only runs when **Data Upload** (`netControl` / `urlLoggingEnable`) is on. With all 18 slots empty, the code goes straight to the sync (`fn_126ff6`; read from the code, not tried).
- Side effect: the reply carries no station id, and preset A1 lost its `id` and `filter exactMatch` went from 1 to 0. The other 16 unchanged presets compared identical.
- Data Upload also makes the unit POST each title change to `url_playtitle.php` (URL, title, previous title; no MAC).

## 5d. Remote control over port 80 (checked on the M2000, 22 December 2026)

`/RCP` answers `command=<name>` by POST or GET with plain text, without a password (tried: `GetVolume`, `GetCurrentSongInfo`, `GetPowerState`). It sends no CORS headers and answers `OPTIONS` with 405, so a page from another site cannot read the replies.

## 6. Not known yet

- Whether requests are GET or POST, and how the parameters are encoded (the helper that adds each one is `fn_04f48e`).
- How the unit gets a station's stream address: `Station` has a `url` child, but the unit may call `get_station.php` for the real one.
- The `Presets` layout in full, and what `favorites.php` returns after an add or delete.
- Anything about HTTPS: all addresses are plain `http://`.

## 7. Test server (built, not yet used on a unit)

[roku_radio.py](../../bin/py/roku_radio.py) serves `browse.php`, `browse_stations.php`, `get_station.php`, `favorites.php`, `presets.php` and `has_update.php` as gzip XML on this PC (127.0.0.1, port 8099 by default). The Roku UI app can run the same code from its Roku settings ("Roku Radio service", [radioserver.py](../../bin/py/radioserver.py)), keeping favourites and the saved preset list per MAC address. For a public or NAS service run it alone: `python roku_radio.py --host 0.0.0.0 --port 80 --data <folder> --presets <file>`. Quiet endpoints (url_playtitle, url_performance, check-for-upgrades, debug4) get an empty 200 reply; an empty 200 from check-for-upgrades makes `softwareupgrade checknet` answer `NoUpgradeAvailable` (confirmed on a unit). It checks every reply against the rules in section 1 before sending, and `--selftest` builds and checks each reply and confirms the checker rejects bad ones. It does not change DNS and does not touch a unit.

Guesses in it: `Type` 1, 2 and 3 return genres, languages and countries; entries in those lists are `<name>text</name>`; `Count` is the total number of matches. `favorites.php`, `presets.php` and `has_update.php` return only a placeholder, because their layouts are not known.

## 8. Next steps

1. Run the unit's own parser against a reply (the only real test of the guesses above); this needs the DNS redirect the update trial uses, so it is a separate decision.
2. Read how `Type`, the `Genres` entries and `get_station.php` are used, to replace the guesses.
3. Work out `favorites.php`, `presets.php` and `has_update.php`.
