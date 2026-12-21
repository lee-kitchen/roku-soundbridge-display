# SoundBridge demo mode: how it starts

How the 3.0.44 firmware decides to run its built-in retail demo, what the demo does, and what is still unknown. Compiled 21 December 2026 from the code and strings (`disasm/main-annotated.txt`, `IDR_DEMO_SCRIPT`). **Read from the file only: no unit was put into demo mode, and no demo file was created.** Earlier notes: [LANGUAGES-AND-FONTS.md](LANGUAGES-AND-FONTS.md) ("Demo-mode script") and [Firmware_Notes.md](Firmware_Notes.md) (the NAND/juicer strings).

## Short answer

Demo mode is **not a setting you switch on from a menu**. It is a retail feature: the firmware looks, at start-up, for a **demo library file called `rokudemo.lib`** on removable or internal storage. If it finds one, the unit runs the automated demo from the script beside it (or the script built into the firmware). With no such file the demo object is created but stays idle, which is why an ordinary unit never shows it.

## 1. Start-up sequence (what the code does)

1. **A demo object is built at boot.** `fn_06f294` (`0x6f294`) is its constructor; its log tag is the string **`DemoMode`**. It sets up the object's fields and then calls the library search and the script reader below. It is called from two creators, `fn_06f49a` and `fn_06f534`, which are reached indirectly (not by a plain call), so *which boot step creates it* is not traced.
2. **The library search, `fn_06d320` (`0x6d320`).** It runs once (a flag at `0x204728` stops it repeating). It first reads `SB_SETTINGS`, then tries to open, in this order:
   - `cf:/rokudemo.lib` (CompactFlash card),
   - `sd:/rokudemo.lib` (SD card),
   - `nand:/rokudemo.lib` (the unit's **internal NAND**, only on units that have one; a settings check gates this step).

   The first one that opens sets the global "demo prefix" to `cf:/`, `sd:/` or `nand:/`. If none opens, the prefix stays empty and demo mode is off.
3. **The prefix is the switch.** `fn_06da00` returns whether the prefix is non-zero, and other code asks it. For example the Main Menu builder shows **Return to demo** (`SR_IT_DEMO_RETURN`) instead of **Change Library or Configuration** when the demo flag is set, and the preset code refuses with "Preset tuning disabled in demo mode", "Source selection disabled in demo mode" and "Preset saving disabled in demo mode".
4. **The script is read.** `fn_06e178` first tries `<prefix>demo-script.txt` (for example `cf:/demo-script.txt`). If that does not open, it uses the copy **built into the firmware**, resource `IDR_DEMO_SCRIPT` (6,755 bytes). Lines starting `#` are comments.

The Wi-Fi/language side: a `DemoLanguage` setting exists (read next to `Language`, `TimeZone` and `Region`) and the script has per-language blocks (`begin lang eng`, `que`, `jpn` ...).

## 2. What the script controls

| Setting | Meaning |
|---|---|
| `demoVolume=N`, `minDemoVolume`, `maxDemoVolume` | fixed demo volume, or a range so each unit can pick its own |
| `interactiveTimeoutSeconds=N` | seconds after the last key press before the automatic demo restarts (at least 15) |
| `allowInternetRadio=0/1` | whether internet-radio presets work in demo mode |
| `allowAMFMRadio=0/1` | whether the tuner works |
| `returnToDemoMenuItem=0/1` | adds the **Return to demo** menu item |

Commands: `text "..."`, `center "..."`, `attract` (sliding Roku logos), `bootSplash`, `nowPlaying`, `viz "<name>"` (full-screen visualizer), `partialViz <name>`. Sections are wrapped in `begin <model> ... end <model>` for M500, M1000, M1000-A, M1001, M2000 and R1000. The built-in M500/M2000 script runs: attract, boot splash, three marketing lines, now playing, three more, now playing, three more, four visualizers (Oscilloscope, Voice Print, Horizontal VU-Meter, Frequency Analyzer), "www.rokulabs.com", and a closing line. The M1000/M1001 script is the same with shorter lines, repeated in several languages.

## 3. The internal-NAND route (retail units only)

Strings around the search describe loading demo content into the unit's internal NAND: `sd:/demojuicer.bin`, `sd:/Roku Update Authorization.txt`, "Beginning Internal Nand Flash Update...", "Updating internal demo nand...", "juicer file too small / too large", "Remove Card and Re-Power.". So the factory path is: put the juicer file on an SD card, power the unit, and it copies the demo library to NAND. Hidden shell commands `idnand`, `nandimage` and `nandverify` also exist. This is a flashing route: **it was not tried and should be left alone.** On the M2000 tested, the other hidden commands answered "command not found", so these probably do too (not checked).

## 4. What is not known

- Which boot step creates the demo object, and what exactly makes it *run* rather than sit idle. The traced path shows the prefix is set by finding `rokudemo.lib`, and the script cannot enable demo mode on its own.
- The contents and format of `rokudemo.lib`, and whether an empty or arbitrary file with that name is enough. **Do not create one to test**: the flow also touches the demo NAND.
- Whether a Safe Mode or button-held boot starts the demo (no string says so).
- What `SB_SETTINGS` check gates the NAND step.

## 5. For this app

The app's own Demo (`bin/py/demo.py`) is unrelated: it simulates songs and screens for the display. The unit's demo mode only matters if a unit was ever a retail demo: its menu would show "Return to demo", and preset and source changes would be blocked.
