# Roku SoundBridge remote keys and the `irman` command

Reference for the shell command `irman` and the 74 remote-key names (`CK_...`) the firmware accepts. Compiled 21 December 2026 from the unit's own `irman list` and help text (M2000, firmware 3.0.44), the firmware's string table, and how this app and the Lyrion guide use the keys.

Companion pages: [Roku-RCP-commands.md](Roku-RCP-commands.md) (the network control commands, including the one that sends keys), [Firmware_Menus.md](../firmware/Firmware_Menus.md) (what the keys do in each menu), [Connect-Roku-SoundBridge-to-LMS.md](../guides/Connect-Roku-SoundBridge-to-LMS.md) (a worked example).

**How sure this is.** The syntax and the key names are exact: they come from the unit. The *meaning* of a key is taken from its name unless the "Seen" column says it was used on the unit or by the app. Many keys belong to other models that share this firmware (AM/FM, alarm clocks, rotary dial) and were not tried on the M2000.

## 1. The `irman` command

Open the shell with telnet to the unit on **port 4444** (prompt `SoundBridge>`). There is no login. `help irman` is one of only two commands with help text (the other is `sketch`).

| Command | What it does |
|---|---|
| `irman dispatch <key> [up\|down]` | Sends the key to the system **as if it had been pressed on the remote**. The optional `up` or `down` sends only the key-release or key-press event, so a *held* key can be made from many `down`s and one `up` |
| `irman echo [updown]` | Prints every key pressed on the real remote to the shell. The key is **still dispatched** to the unit. `updown` gives separate lines for press and release |
| `irman intercept [updown]` | Like `echo`, but the key is **not** dispatched to the unit: the shell takes the key instead |
| `irman off` | Cancels `echo` or `intercept` |
| `irman list` | Lists the known key names (74 on this unit) |

`echo` prints lines like `irman: CK_PLAY`. Related: **`irwait {any|all} <CK_KEY> [<CK_KEY>] ...`** is a separate shell command that waits for one or all of the named keys (for scripts); it is listed as "wait for a specific IR command". It has not been tried.

### Over the network without telnet

The RCP command **`IrDispatchCommand <key>`** (port 5555) does the same job as `irman dispatch` and is what this app's Remote uses for every button. **`IrDemodSubscribe`**, which should report keys pressed on the real remote, does **not** work on the M2000 (see the RCP reference), so `irman echo` over telnet is the only way to watch the real remote.

### Behaviour worth knowing (seen on the unit)

- **Spacing.** The firmware ignores key presses that arrive too fast. Leave about **0.2 s** between menu keys; the Lyrion guide sends the revision keys that far apart.
- **A held key is a run of `down` events.** The "Software Update / press and hold BRIGHTNESS" gate needs about 25 `irman dispatch CK_BRIGHTNESS down` at ~70 ms, then one `up`. A single press does not pass it.
- **Wrapping.** In the app's source-switching code, `CK_NORTH` from the top of the Main Menu wraps to the last item (**Change Library or Configuration**), while the top of the server list inside it does **not** wrap.

## 2. Key names

74 names, grouped. **Seen**: *unit* = tried with `irman` or RCP on the M2000; *app* = sent by this app's Remote; blank = name only.

### Navigation

| Key | Remote button | Seen |
|---|---|---|
| `CK_NORTH` | Up | unit, app |
| `CK_SOUTH` | Down | unit, app |
| `CK_WEST` | Left | app |
| `CK_EAST` | Right | app |
| `CK_SELECT` | Select | unit, app |
| `CK_MENU` | Menu | app |
| `CK_EXIT` | Exit / back | app |
| `CK_SEARCH` | Search (in the Slim update screen: enter a revision manually) | unit, app |
| `CK_ADD` | Add (to the song queue) | app |
| `CK_BROWSE` | Browse | |

### Transport and volume

| Key | Remote button | Seen |
|---|---|---|
| `CK_PLAY` | Play (in the Slim update screen: accept the revision) | unit, app |
| `CK_PAUSE` | Pause | app |
| `CK_STOP` | Stop | app |
| `CK_NEXT` | Next track | app |
| `CK_PREVIOUS` | Previous track | app |
| `CK_SHUFFLE` | Shuffle | app |
| `CK_REPEAT` | Repeat | app |
| `CK_VOLUME_UP`, `CK_VOLUME_DOWN` | Volume | app |
| `CK_VOLUME_50` | Set volume to 50 % | |

### Power and display

| Key | Remote button | Seen |
|---|---|---|
| `CK_POWER` | Power (standby toggle) | app |
| `CK_POWER_ON`, `CK_POWER_OFF` | Discrete on and off | |
| `CK_BRIGHTNESS` | Brightness. Opens the display menu; **held** it passes the Slim "Software Update" gate. In the display menu `NORTH`/`SOUTH` change the font (or contrast on text models), `WEST`/`EAST` dim and brighten, `SELECT` accepts, `EXIT` cancels | unit, app |

### Sources and browsing

| Key | Remote button | Seen |
|---|---|---|
| `CK_SOURCE` | Source | app |
| `CK_PLAYLISTS` | Playlists | app |
| `CK_LAST_MUSIC_SERVER` | Jump to the last music server used | app |
| `CK_INTERNET_RADIO` | Internet Radio (needs the retired Roku Radio service for its lists) | app |
| `CK_FM_RADIO`, `CK_AM_RADIO` | Tuner (tuner models only) | |
| `CK_BROWSE_ARTISTS`, `CK_BROWSE_ALBUMS`, `CK_BROWSE_SONGS`, `CK_BROWSE_GENRES`, `CK_BROWSE_COMPOSERS` | One-touch browse of that kind | |
| `CK_GROUP` | Group (change the grouping) | |

### Presets

| Key | Remote button | Seen |
|---|---|---|
| `CK_PRESET1` to `CK_PRESET6` | Presets 1 to 6 of the current bank | |
| `CK_PRESET_A1` to `A6`, `CK_PRESET_B1` to `B6`, `CK_PRESET_C1` to `C6` | The 18 presets by bank (A, B, C) | |
| `CK_PRESET1_IR` to `CK_PRESET6_IR` | The same six, as the infrared remote sends them | |

### Alarm, tuner and dial (other models)

| Key | Remote button | Seen |
|---|---|---|
| `CK_ALARM`, `CK_SNOOZE` | Alarm clock keys | |
| `CK_SCAN_UP`, `CK_SCAN_DOWN` | Tuner scan | |
| `CK_ROTARY_CLOCKWISE`, `CK_ROTARY_COUNTERCLOCKWISE`, `CK_ROTARY_SWITCH` | The rotary dial and its push | |
| `CK_PURPLE` | A coloured key on an OEM remote (not identified) | |

## 3. Recipes

```
# Wake and play
irman dispatch CK_POWER
irman dispatch CK_PLAY

# Open the source list (Menu, up wraps to "Change Library or Configuration", select)
irman dispatch CK_MENU
irman dispatch CK_NORTH
irman dispatch CK_SELECT

# Clear the Lyrion "Software Update" loop (see the Lyrion guide for the full steps)
irman dispatch CK_BRIGHTNESS down     (about 25 times, 70 ms apart)
irman dispatch CK_BRIGHTNESS up
irman dispatch CK_SELECT
irman dispatch CK_SEARCH
irman dispatch CK_NORTH / CK_SOUTH    (0.2 s apart, to revision 40)
irman dispatch CK_PLAY

# Watch the real remote
irman echo updown
irman off
```

## 4. Not known

- Which of the 74 names each model's own remote actually sends; the M2000's remote has no AM/FM, alarm or dial keys.
- Whether `CK_VOLUME_50`, `CK_PURPLE` and the `_IR` presets do anything on the M2000.
- What `irwait` returns and whether it times out.
