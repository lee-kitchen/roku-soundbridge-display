# SoundBridge firmware text and languages

The message file in the 3.0.44 image: its format, its 11 languages, the groups of messages, and where the full text is kept.

Part of the firmware documentation: [Firmware_Image_Format.md](Firmware_Image_Format.md) (the file layout and overview), [Firmware_Fonts.md](Firmware_Fonts.md) (the fonts that draw these languages) and [Firmware_Graphics.md](Firmware_Graphics.md). Written 15 December 2026, from reading `firmware/update.rok` only; no unit was involved. **Confirmed** means checked against the file; **inferred** means a reading of the evidence that has not been proved.

## Languages and text

`IDR_SOUNDBRIDGE_STRINGS` is a plain-text file (UTF-8 with a byte-order mark, Windows line endings, 392,362 bytes inflated, MD5 `b46eb4339eae3b621e7eb2d544a31018`). It was extracted whole from the image.

**Format.** A message key on a line by itself (`SR_WELCOME_MESSAGE`), then one indented line per language: a tab, a three-letter language code, a space and the text in double quotes. Lines starting with `#` are comments.

```
SR_WELCOME_MESSAGE
	eng "Let the music play"
	ger "Lass die Musik spielen"
	...
```

**764 message keys, each with 11 translations** (no key is missing a language):

| Code | Language |
|---|---|
| `eng` | English |
| `ger` | German |
| `spa` | Spanish |
| `fre` | French |
| `que` | French (Quebec; the entry I checked was the same as English) |
| `ita` | Italian |
| `dut` | Dutch |
| `swe` | Swedish |
| `jpn` | Japanese |
| `cht` | Traditional Chinese |
| `chs` | Simplified Chinese |

The text uses 1,275 distinct non-ASCII characters. **This is what the CJK fonts are for:** the Japanese and both Chinese menu languages need them, apart from showing song titles. There is no Korean menu language and no Korean font.

**What the comments say.** The file starts "Keep small. See Docs.", and it has these other notes, which are the authors' own:

- Four more languages are listed but commented out, so they were planned or dropped: Danish (`dan`), Norwegian (`nor`), Portuguese (`por`) and Finnish (`fin`).
- `SR_PRODUCT_NAME` and `SR_MODEL_NAME` are "programmatically generated at runtime", so they are not in the file.
- "NOTE: slim strings 40 chars max!". The `SR_SLIM_*` messages are limited to 40 characters (likely because of the two-line display, **inferred**).
- Notes on placeholders: for song details, `%1` is genre, 2 is album, 3 is artist, 4 is composer; `SR_AL_CONTINUE_INSTR` takes a bell icon then an alarm name; `SR_AL_PRESET_FORMAT` takes `%c` as A, B or C and `%d` as 1 to 6.
- 92 of the 764 English messages contain a `%` placeholder such as `%s` or `%d`, which the firmware fills in at run time.

**Groups of keys** (by prefix; the meanings are **inferred** from the names and the text):

| Prefix | Keys | Probably |
|---|---|---|
| `SR_IT_` | 302 | Browsing and playing a music library (iTunes), radio stations, favourites |
| `SR_CZ_` | 120 | Settings and configuration screens (network, wireless, passwords) |
| `SR_WP_` | 116 | The unit's built-in web pages |
| `SR_SOFTUP_` | 47 | Software update messages, including the terms-of-service prompt |
| `SR_PS_` | 33 | **Presets** (identified 19 December 2026): preset names and banks ("Unnamed Preset", "AM Radio", "Preset Bank"), errors ("Cannot save this as a Preset", "Preset tuning disabled in demo mode") and the descriptions of saved library searches ("Tracks on %2 by %3"). Used by the preset code at `0x10ab00`–`0x10ff5e` |
| `SR_AL_` | 31 | Alarms (the comments name a bell icon and alarm names) |
| `SR_SLIM_` | 17 | The Slim (Squeezebox-style) server mode, 40 characters at most |
| `SR_UP_` | 13 | **The format line of a track's details** ("MPEG audio file", "Protected WMA audio [not authorized to play]"). Used by the Roku Server (RSP) client at `0x12d198`–`0x12d2a2` and the UPnP media-server client at `0x19566e`–`0x1972cc` |
| `SR_SW_` | 11 | **The first-run setup wizard** (`SetupWizzerApp`, `0x161da6`–`0x162976`): country, time zone, terms of service, "Initial setup is complete" |
| `SR_SM_` | 10 | **Standby mode**, the clock shown when the unit is off: date and time formats, day and month names, "Trying to set time…" (`0x1800d2`–`0x1811fa`) |
| `SR_DS_` | 10 | Display text (`SR_DS_LCD_INST_1` is "SELECT accepts") |
| `SR_RESETFD_` | 10 | Probably reset to factory defaults |
| `SR_MODEL_`, `SR_PRODUCT_`, `SR_TU_`, `SR_WC_`, `SR_VIZ_` | 8, 6, 7, 6, 6 | Product and model names, tuner, wireless, visualisers |
| the rest | 11 | Welcome message, byline, location, server and so on |

**Quality notes.** In 57 keys the German text is identical to the English, which suggests those were left untranslated (names, short labels, or not yet done). The Quebec French entry for the welcome message is also just the English text. The few web addresses in the text are `radioroku.com` and `rokulabs.com/tos`, which are gone or unreliable now.

**A few examples**, to show how a key looks in four of the languages (quoted from the file):

| Key | English | German | Japanese | Simplified Chinese |
|---|---|---|---|---|
| `SR_WELCOME_MESSAGE` | Let the music play | Lass die Musik spielen | (same as English) | (same as English) |
| `SR_CZ_NETSTAT_WIFI_ERR` | No wireless card detected. | Keine WLAN Karte gefunden. | ワイヤレスカード以外を認識 | 找不到无线网络卡 |
| `SR_IT_CONNECTED` | Connected to | Verbunden mit | 接続しました | 已连接到 |
| `SR_DS_LCD_INST_1` | SELECT accepts | SELECT übernimmt | SELECTで決定 | 按SELECT 同意 |
| `SR_SOFTUP_TITLE_TOS_FORMAT` | Please review the terms of service before proceeding: %s | Bitte lesen Sie die Servicebedingungen noch einmal, bevor Sie fortfahren: %s | 続行する前にサービスの条件を確認してください。 %s | 在继续之前，请先查看服务条款：%s |

**Why the full text is not in this document.** All 764 messages in 11 languages come to about 390 KB, which is far too long for a reference page, and the text is Roku's own. The complete extraction is in the `documentation/firmware/` folder:

- `documentation/firmware/rom-map/resources/IDR_SOUNDBRIDGE_STRINGS.txt`: the file exactly as it is in the image.
- `documentation/firmware/IDR_SOUNDBRIDGE_STRINGS_table.tsv`: the same text as a table, one row per key, with a column for each of the 11 languages (open it in a spreadsheet).
