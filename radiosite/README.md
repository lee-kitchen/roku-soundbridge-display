# Radio station guide

A website to find and play internet radio and control a Roku SoundBridge, plus what the SoundBridge needs from a
server: a stream relay, the replacement Roku Radio service and (optionally) DNS. It does not need the Roku UI app.
Station data: [radio-browser.info](https://www.radio-browser.info). Plan: [objective](../documentation/radio-site-objective.md).

## What the site does
- Search by name, genre, country and language; play in the browser. **Plays direct** marks streams the unit should
  manage without the relay, and can be used as a filter.
- **My SoundBridges:** what is playing, play/pause, volume, presets, favourites, "On radio" and saving presets.
- Light or dark theme; two-tone or full-colour station logos.

## More than one radio
Pick the radio from the list at the top of "My SoundBridges"; each browser remembers its own choice. The **i** button beside the list shows its
model, unit name, address, MAC address and software version. **Manage devices** finds SoundBridges on the network, adds
one by address, renames or removes them. The list is saved in `data/radios.json`; favourites are kept per radio.
In Docker without host networking, set `ROKU_SCAN_NETS=192.168.1.0/24` so that "Find radios" looks in the right place.
**Shared with Roku UI:** while Roku UI is running the two have one device list and one set of names, so "Office" or
"Bedroom" set in either shows in both. Remove a shared device in Roku UI. A change made here while Roku UI is off is sent
to it when it is next running. `ROKU_UI_URL` gives Roku UI's address (default `http://127.0.0.1:8090`; empty turns this off).

**Preset banks** (all 18 presets under a name) can be saved, loaded, edited and filled with random stations. While Roku
UI is running its banks are used, so both apps have the same ones; while it is not, shared banks can be loaded but not
changed. Without Roku UI they are kept in `data/presetbanks.json`.

`move_presets.py` moves the presets of the first radio in the list only.

## Settings: `data/site.json`
    {"unit_ip": "192.168.1.149", "mac": "00:0D:4B:03:A5:6F", "relay": "http://192.168.1.162:8096/radio?u="}

`relay` names the machine this service runs on. Without the file the site only searches and plays in the browser.

## Run on a PC
`Start-RadioSite.cmd`, or `pip install -r requirements.txt` then `python serve.py`, and open http://127.0.0.1:8095.

## Run on the Synology (PC not needed)
1. No password is needed: `LAN_OPEN=1` in the compose file lets the home network in (do not open port 8095 to the
   internet; to require a password anyway, put `SITE_PASSWORD=...` in `radiosite/.env`). Put `site.json` in `radiosite/data/`, with `relay` set to
   the NAS (`http://192.168.1.162:8096/radio?u=`). The radio's DNS server must be the NAS too.
2. From the repo root: `docker compose -f radiosite/docker-compose.yml up -d --build`
   (it uses port 8085 on the NAS, as 8080 is often taken).
3. DSM Control Panel -> Login Portal -> Advanced -> Reverse Proxy: source HTTP `www.radioroku.com` port 80,
   destination `http://localhost:8085`. Add `services1.radioroku.com` the same way.
4. Open http://192.168.1.162:8095.
5. Move the presets from the old relay. On a PC, with `data/site.json` naming the NAS:
   `python move_presets.py` to look, then `python move_presets.py --apply`.
   Then restart the container so the radio's menus load the new station list.
6. On the radio's shell (`ipset`), set DNS Server 1 to the NAS, then restart the radio.

The password crosses your home network unencrypted. Do not forward any of these ports from your router.
If DSM's DNS Server package already uses port 53, add the `radioroku.com` names there and remove `DNS_IP`.
