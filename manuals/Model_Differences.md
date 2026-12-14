# Roku SoundBridge model differences

Sources: *SoundBridge Network Music Player User Guide, Software v2.1* (revised 20 January 2005), file `all_v2.1.pdf`, which covers the M500, M1000 and M2000; and the *User Guide, Software v2.5*, file `m1001-userguide-v2.5.pdf`, which is the M1001's guide. Both are in this folder.

**The M1000 and M1001 are the same as far as the display and text go.** The M1001 guide never uses the name "M1001": it calls the unit "M1000" throughout, and describes the same 1 or 2 line VFD and the same text size control. Nothing in either guide separates them on the display. The only documented differences are the Wi-Fi and the connector positions.

## Differences

| | M500 | M1000 | M1001 | M2000 |
|---|---|---|---|---|
| Display | 40 x 2 character LCD | 280 x 16 pixel VFD | 280 x 16 pixel VFD (same as M1000) | 512 x 32 pixel VFD |
| Display type | Text only | Graphical | Graphical | Graphical |
| Lines of text | 2 (fixed) | 1 or 2 | 1 or 2 | 1, 2 or 4 |
| Bright button, left/right | Brightness | Brightness | Brightness | Brightness |
| Bright button, up/down | Contrast | Text size | Text size | Text size |
| Wi-Fi | CompactFlash card (separate) | CompactFlash card (separate) | Built in, no card (v2.5 guide) | CompactFlash card (separate) |
| Connector position | Under the side end caps | Under the side end caps | Rear of the unit (v2.5 guide) | Under the side end caps |
| Dimensions | 10" wide x 2.37" diameter | 10" x 2.37" | not known | 17" x 2.75" |
| Weight | 1.5 lb | 1.5 lb | not known | 2.75 lb |
| Power supply output | 9 V, 1.3 A | 9 V, 1.3 A | not known | 24 V, 0.75 A |

The M1001 column comes from the v2.5 guide, which describes the M1001 under the name M1000. The display rows match the M1000 because the guide describes the same display. Dimensions, weight and power supply are not given in the v2.5 guide, so they are not known for the M1001.

## The same on the M500, M1000 and M2000 (from the guide)

- 10 Mbps wired Ethernet (RJ45) under the left end cap. (On the M1001 the Ethernet jack is on the right side of the rear of the unit and the audio connectors are on the back left.)
- CompactFlash slot for a Wi-Fi card (802.11b). (The M1001 has Wi-Fi built in instead: the v2.5 guide says no additional hardware is needed.) The v2.1 guide says the card is included with most models and may be sold separately.
- Removable end caps. The right one covers the audio and power connectors.
- Remote control, and the same supported audio formats and sample rates.
- Mains input 100-240 V, 50/60 Hz.

## Audio outputs

The guide lists these together under "Audio Output" and does not say which model has which: analog left/right, digital S/PDIF coax and digital TOSlink optical. The right end cap listing shows analog stereo, optical digital and coax digital connectors.

## What this means for this app

- The M500 has a text-only display, so the app's custom drawing (screens, icons, bars, images, sprites) cannot work on it. The app treats any model reported as text-only this way.
- The M1000 (and M1001) display is 280 x 16 and the M2000 is 512 x 32, so screens designed for the M2000 need a smaller layout on the others.

## M1001 (from the v2.5 guide)

The M1001 guide calls the unit "M1000", so the name alone cannot tell the two apart. What the guide shows:

- Wi-Fi is built into the unit, so there is no separate CompactFlash Wi-Fi card. The guide has no card slot and says no extra hardware is needed for wireless.
- The connectors are on the rear, not under the end caps at the sides. Ethernet is on the right side of the rear. Audio (analog, optical, coax) and the AC adapter are on the back left. There are no removable end caps in the guide.
- The display, the 1 or 2 line limit and the text size control are the same as the M1000. For this app, treat them as the same model: 280 x 16 pixels.

## Not in the guide

- Dimensions, weight and power supply for the M1001. The v2.5 guide does not give them.
- Anything added after software v2.1, such as WEP-only Wi-Fi security notes and the built-in web page described in the v2.5 guide.

## Fonts and text size

None of the guides name a typeface, or give a font height in pixels, or say what the default font size is. What they do say:

- **Text size control:** only the M1000 and M2000 can change it, with the Bright button. The v2.0 guide uses left/right for this. The v2.1 and later guides use up/down. The M500 has contrast instead.
- **Lines on screen:** the size choice sets how many lines show at once. The M2000 can show 1, 2 or 4 lines. The M1000 can show 1 or 2. The M500 always shows 2 lines of 40 characters.
- **Largest size:** the guides say that with the largest font size, the main menu shows one line at a time (M1000 and M2000).
- **Long text:** if artist and album text is too long for the display, it may be shortened or shown one line at a time.
- **Standby clock:** in standby (v2.5 guide, M1000), up/down changes the clock between large or small fonts, time only, or time and date. These settings apply only to the standby clock.
- **Derived, not from the guides:** with four lines on the M2000 (512 x 32), each line is 8 pixels high. Two lines are 16 pixels each, one line is 32. The M1000 (280 x 16) fits two 8 pixel lines or one 16 pixel line. The app's layouts use these sizes.

## Behaviours (v2.0 and v2.1 guides)

- **Standby and the music server:** pressing Standby logs the unit out of the music server. Unplugging it without Standby five times can lock you out of iTunes, which allows at most five connections. This matches the "AlreadyConnected" problem seen in this app.
- **Safe Mode:** entered automatically if the software is corrupted, or by powering on while holding any remote button. "Safe Mode" shows on the right of the display. The menu offers only software update, network setup and factory defaults.
- **Factory reset:** Menu, "Change Library or Configuration", System Configuration, "Reset to Factory Defaults".
- **Settings menu:** visualizer settings, "return to Now Playing when idle", "scroll long info in Now Playing", "display composer for classical works", and "skip items unchecked in iTunes".
- **Command line:** the early software had a telnet command line on port 4444 (type ? for commands). This app uses port 5555, which belongs to a later interface.
- **Wi-Fi:** the CompactFlash card goes in the left side. Use Wi-Fi or Ethernet, never both at once. Up to five SoundBridges can share one iTunes library.

## Differences between the guide versions

- **Bright button:** v2.0 uses up/down for brightness and left/right for contrast or text size. v2.1 swaps these: left/right for brightness, up/down for contrast or text size.
- **Audio formats:** v2.1 adds Rhapsody, WMA Lossless (through Windows Media Connect) and LPCM.
- **Power supply:** v2.0 lists one 9 V, 1.3 A supply for all models. v2.1 lists 24 V, 0.75 A for the M2000. v2.0 may simply not list it.
- **Models covered:** v2.0 covers the M1000 and M2000. v2.1 adds the M500. The v2.5 guide is the M1001's, and it labels the unit M1000.
