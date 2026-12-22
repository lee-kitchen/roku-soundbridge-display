# Objective: a public replacement for the Radio Roku website

## Goal
A public web page, under our own name and branding, where people can find internet radio stations, play them in the browser and, once signed in, manage the favourites and presets of their SoundBridge.

## Decisions
| Topic | Decision |
|---|---|
| Station data | [radio-browser.info](https://www.radio-browser.info), about 70,000 stations. The old site's list (6,444 in late 2007) cannot be recovered: the Internet Archive holds only 35 list pages. |
| Branding | Our own. The "Radio Roku" name and logo are not used. |
| Stack | Python, Flask, SQLite, plain HTML and JavaScript, Docker. |
| Domain | Not chosen yet. The site name is a setting (`SITE_NAME`). |
| Hosting | Local network only for now (22 December 2026). Public hosting (phase 4) is on hold. |

## Phases
| Phase | Contents | State |
|---|---|---|
| 1 | Search, browse by genre, country and language, play in the browser. No login. Code in `radiosite/`. | Built |
| 2 | Favourites and presets for one radio on the home network, no login (`radiosite/myradio.py`). Accounts later, if it goes public. | Built; to try on the radio |
| 3 | Claim a SoundBridge by MAC and share data with `bin/py/roku_radio.py`. | Data sharing built; claiming waits for accounts |
| 4 | Public hardening and deployment: HTTPS, domain, backups, privacy notice. | To do |
| 5 | Optional: live control of the SoundBridge (see below). | To test first |

## Standalone (22 December 2026)
The site no longer depends on the Roku UI app: `radiosite/` has its own stream relay, radio service and DNS, made from the shared modules in `bin/py`, and a password for use from other devices. To deploy on the NAS see `radiosite/README.md`.

## Points to settle
- **Station ids (phase 3).** The device service and this site must agree on how a directory station is identified and offered to the unit, including which formats the unit can play.
- **Registration (phase 2).** Open sign-up, or invite only.
- **Plain http streams.** Many stations have no https address. A browser on an https page may refuse them, although a SoundBridge can still play them. Relaying them through our server would fix this but costs bandwidth and needs protection against misuse.
- **Live control (phase 5).** The old site's script posted commands from the visitor's browser to `http://<SoundBridge IP>/RCP`, so its server never reached into the home network. Modern browsers restrict a public page from calling a local device. Test this on a real unit before offering it.
