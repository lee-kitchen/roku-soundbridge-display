# Connecting a Roku SoundBridge to Lyrion Music Server (LMS)

A guide for Roku SoundBridge owners who want the unit to play from **Lyrion Music
Server** (formerly Logitech Media Server / SlimServer) **natively** — i.e. the
SoundBridge connects to the server itself, instead of being driven by a bridge app.

Tested on an M2000 running firmware 3.0.44 with Lyrion 9.1.1.

---

## The symptom

You add your LMS/Lyrion server as a music source on the SoundBridge, choose it, and
the unit shows:

```
Software Update
Press and hold BRIGHTNESS to begin.
```

…and goes no further. If you press Exit it just comes back. The unit never reaches
the server's menus.

## Why it happens

The SoundBridge talks to LMS by pretending to be an original **Squeezebox (SB1)**.
When it connects, LMS checks the firmware revision the unit reports and decides it
needs a firmware upgrade. The SoundBridge is not a real Squeezebox and can never
complete that upgrade, so it drops into its "Software Update" screen and loops.

LMS treats this player as up to date **only when it reports slim revision exactly
`40`** (this comes from LMS's own `Firmware/squeezebox.version` rule `* 40`).
Reporting anything else — even a higher number — makes LMS ask for the upgrade again.

**The fix: make the SoundBridge report revision 40.** You set this once; it is saved
in the unit and survives a reboot.

---

## Method A — using the SoundBridge remote (easiest)

No computer needed. Watch the unit's display and follow its prompts.

1. On the SoundBridge, choose your **LMS / Lyrion** server as the music source.
2. When it shows **"Software Update – Press and hold BRIGHTNESS to begin"**, press
   and **hold the Brightness button** on the remote until the screen changes to:
   *"If the Slim Server is requiring a software upgrade, press SELECT now."*
3. Press **SELECT**.
4. The screen offers: *"Press PLAY to start an automatic upgrade or SEARCH to enter
   a revision manually."* Press **SEARCH**.  
   *(Do not press PLAY here — the automatic upgrade contacts a Roku server that no
   longer exists and just fails.)*
5. Now you see **"revision: N (arrow keys to change)"**. Use the **up / down arrows**
   to set the number to exactly **40**.
6. Press **PLAY** ("Press PLAY to use this revision").

The unit shows *"Re-connecting at revision 40"* and then connects to the server
normally — you get the server's menus and can browse and play. You only do this once.

---

## Method B — no remote, over the network (advanced)

The SoundBridge has a built-in shell you can reach with telnet, and an `irman`
command that injects remote-key presses. This lets you do Method A without the
physical remote. You need the unit's IP address.

1. Telnet to the SoundBridge on **port 4444** (the "SoundBridge Shell"). You should
   get a `SoundBridge>` prompt.
2. List the key names if you like: `irman list`
3. Pass the brightness-hold gate. A single key press is not enough — the gate wants a
   *held* key, so send many key-down events then release:
   ```
   irman dispatch CK_BRIGHTNESS down     (repeat ~25 times, ~70 ms apart)
   irman dispatch CK_BRIGHTNESS up
   ```
   The display should change to "…press SELECT now."
4. `irman dispatch CK_SELECT`   → the PLAY/SEARCH screen
5. `irman dispatch CK_SEARCH`   → the revision screen
6. Set the revision to 40 with `irman dispatch CK_NORTH` (up / +1) and
   `irman dispatch CK_SOUTH` (down / −1). The firmware ignores presses that arrive
   too fast, so space them ~0.2 s apart. To land on an exact number, floor it first
   (send plenty of `CK_SOUTH` — it stops at 0) then step up with `CK_NORTH`.
7. `irman dispatch CK_PLAY`     → "Re-connecting at revision 40".

**Tip — confirm the exact value from the server.** In LMS, the player's reported
revision is the `firmware` field (e.g. in a `serverstatus` query, or on the player's
settings page). Use it as a gauge while you adjust, and check that the
"needs upgrade" state clears once you reach 40.

---

## Method C — on the LMS server instead (permanent, affects all SB1-type players)

If you'd rather fix it once on the server so you never touch the unit's revision:

1. On the computer running LMS, open the firmware folder, e.g.
   `…/server/Firmware/squeezebox.version`.
2. Make a backup copy, then comment out (put `#` in front of) the three rule lines
   so the file has no active rules and no `* 40` default:
   ```
   # 1..8    10
   # 10..39  40
   # *       40
   ```
   With no matching rule and no default, LMS's upgrade check returns "no upgrade"
   for this model and stops asking.
3. Restart the LMS service.

This needs administrator/root rights on the server and affects every original-
Squeezebox-type player, so use it only if that's acceptable. For most people
**Method A is simpler.**

---

## It connects and browses, but songs won't play

That is almost always a **server-side music-path problem**, not the SoundBridge:

- If you can browse your library but pressing SELECT / PLAY on a track does nothing
  and the player stays "stopped", LMS probably can't read the audio files (the music
  folder moved, a drive letter changed, or the files aren't readable by the account
  LMS runs under). LMS keeps the old metadata so browsing still works, but every
  stream fails to open.
- Check the LMS server log for lines like *"could not open … No such file or
  directory"* or *"stream failed to open"*.
- Fix: point LMS's **Media Folder** at the current, readable location and rescan.
- On Windows, LMS installed as a service often runs as **LocalSystem**, which
  **cannot see mapped network drives** (only local disks). If your music is on a
  NAS, either put it on a local disk or run the LMS service as a user account that
  has network access and point it at the share's UNC path (`\\server\share\...`).

---

## Known limitations (found in use, December 2026)

Once connected, the SoundBridge plays from LMS, but it is a second-class Squeezebox:

- **Plain display.** You can pick songs in LMS (or the app) and send them to the SoundBridge, but the on-unit display is basic. There is no native Roku Now Playing layout for this source.
- **Does not fit the screen.** The server draws its own display frames (`vfdc`), which are laid out for a smaller Squeezebox screen, so they do not fill the M2000's full-width display.
- **Shown as a radio stream by the unit.** The SoundBridge reports its own LMS playback as an internet radio stream. The app now asks Lyrion directly (the SoundBridge is one of its players, found by its IP address) and shows the real artist, title, album, cover, elapsed and total time. When Lyrion has no cover, an LMS mark (a ring round an L) is drawn instead. The Format and bit rate and Lyrion's comment tag are available as extra facts in the Cycling details layout. This needs the Lyrion address to be set under Connections, and has **not yet been checked on a real unit**.
- **"Connection to Server Failed".** Playing straight from the LMS source in the app sometimes fails with this message. Make the SoundBridge connect first: on the unit, Menu, **Change Library or Configuration**, then choose the LMS server, and only then start playback.
- **Changing source while LMS is connected can reboot the unit.** Starting playback from another source (for example from the app) while the LMS source is connected has caused a reboot. Change source with the remote instead (in Roku mode): Menu, **Change Library or Configuration**, then pick the new source.

See [Firmware_Menus.md](../firmware/Firmware_Menus.md) for the menu names.

## Notes

- The revision set in Method A/B is stored in the unit and **survives a power cycle**.
- The value **40** is what current LMS expects for the original-Squeezebox model. If a
  future LMS release changes `Firmware/squeezebox.version`, set the revision to match
  the target in that file (the value on the `* <n>` line, or whatever matches the
  unit's reported revision exactly).
- This makes the SoundBridge a *controllable, streaming* Lyrion player. It still
  cannot perform a real firmware upgrade — that part of the Squeezebox protocol is
  only emulated — but normal playback works.
