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
The NAS builds this from GitHub. Full steps: [Radio Guide on a NAS](../bin/guide/synology-setup.html).

- No password is needed: `LAN_OPEN=1` in the compose file lets the home network in. To require one, put
  `SITE_PASSWORD=...` in `radiosite/.env`. It crosses your network unencrypted.
- Do not forward ports 8095, 8096 or 8085 from your router.
- If DSM's DNS Server package already uses port 53, add the `radioroku.com` names there and leave `DNS_IP` out.
