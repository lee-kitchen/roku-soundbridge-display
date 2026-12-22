# Radio station guide

A website to find and play internet radio and control a Roku SoundBridge, plus what the SoundBridge needs from a
server: a stream relay, the replacement Roku Radio service and (optionally) DNS. It does not need the Roku UI app.
Station data: [radio-browser.info](https://www.radio-browser.info). Plan: [objective](../documentation/radio-site-objective.md).

## Settings: `data/site.json`
    {"unit_ip": "192.168.1.149", "mac": "00:0D:4B:03:A5:6F", "relay": "http://192.168.1.162:8096/radio?u="}

`relay` names the machine this service runs on. Without the file the site only searches and plays in the browser.

## Run on a PC
`Start-RadioSite.cmd`, or `pip install -r requirements.txt` then `python serve.py`, and open http://127.0.0.1:8095.

## Run on the Synology (PC not needed)
1. Put `SITE_PASSWORD=something-long` in `radiosite/.env`, and `site.json` in `radiosite/data/`.
2. From the repo root: `docker compose -f radiosite/docker-compose.yml up -d --build`
   (stop the older `rokuradio` container first: both use port 8080).
3. DSM Control Panel -> Login Portal -> Advanced -> Reverse Proxy: source HTTP `www.radioroku.com` port 80,
   destination `http://localhost:8080`. Add `services1.radioroku.com` the same way.
4. Open http://192.168.1.162:8095 (any user name, your password).
5. Move the presets from the old relay. On a PC, with `data/site.json` naming the NAS:
   `python move_presets.py` to look, then `python move_presets.py --apply`.
   Then restart the container so the radio's menus load the new station list.
6. On the radio's shell (`ipset`), set DNS Server 1 to the NAS, then restart the radio.

The password crosses your home network unencrypted. Do not forward any of these ports from your router.
If DSM's DNS Server package already uses port 53, add the `radioroku.com` names there and remove `DNS_IP`.
