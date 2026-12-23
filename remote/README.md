# Roku Remote

A phone-friendly remote control for a Roku SoundBridge: power, menus, playback, volume, presets and what is playing.
It looks like the built-in remote in Roku UI. It has the unit's keys, volume and mute, presets (**radio**), the play
queue and a sleep timer. **search** opens the unit's own search menu, as the handset does. To look for a new station online, use **radio**, then
**Find a station online**.

It talks straight to the unit, so it needs neither the Roku UI app nor the Radio Guide.

## Run on a PC
Set the unit's address in `data/remote.json`:

    {"unit_ip": "192.168.1.149"}

Then run `Start-RokuRemote.cmd` (or `pip install -r requirements.txt` and `python app.py`) and open
http://127.0.0.1:8094. Without a password it answers that computer only.

## The display and Roku UI
While the Roku UI app is drawing on the display, the unit ignores its menu keys. When you press one, Roku Remote asks
the app to let go of the display; it takes it back two minutes after your last press. The remote looks for the app at
`http://127.0.0.1:8090`; set `ROKU_UI_URL` if it runs elsewhere. Volume, playback and presets do not need this.

## Source
**source** is the unit's own source key. On a unit without a tuner that key still offers AM and FM, so Roku Remote
reads the screen and presses again to step past them. A SoundBridge Radio (R1000) keeps them.

## Station search and the relay
The unit cannot play https, HLS or AAC streams itself. To play those, give Roku Remote a relay in `data/remote.json`
(or `RELAY`): the Radio Guide's `http://<server>:8096/radio?u=`, or Roku UI's `http://<computer>:8090/radio?u=`.

    {"unit_ip": "192.168.1.149", "relay": "http://192.168.1.97:8096/radio?u="}

Without a relay, the online finder shows only stations the unit can play by itself.

## Use it from a phone
Set `REMOTE_PASSWORD` before starting, then open `http://<computer>:8094` (any user name, your password).
On a phone, "Add to Home Screen" makes it look like an app. The password crosses your network unencrypted:
do not forward the port from your router.

## Run on a NAS with Docker
Set your unit's address in `docker-compose.yml`, put `REMOTE_PASSWORD=something-long` in `remote/.env`, then from the
repo root: `docker compose -f remote/docker-compose.yml up -d --build`.

## With the Roku UI app
When the app finds Roku Remote running, its **Remote** button opens it in a small window. Otherwise it shows its own
built-in remote. The app looks at `http://127.0.0.1:8094`; set `ROKU_REMOTE_URL` if the remote runs elsewhere, for
example `ROKU_REMOTE_URL=http://192.168.1.162:8094`.

Roku Remote does not have the built-in remote's extras: screen switching, the live display, and choosing a music
source or playlist from a list.
