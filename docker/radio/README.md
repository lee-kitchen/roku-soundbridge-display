# Roku Radio service on a Synology (Docker)

> **Most people should use Radio Guide instead**, which includes this service: see
> [Radio Guide on a NAS](../../bin/guide/synology-setup.html). This folder runs the service on its own.

> Radio Guide (`radiosite/`) now includes this service together with the website, relay and DNS. Use this folder only
> if you want the radio service on its own; do not run both (they use the same port).

Runs `bin/py/roku_radio.py` in a container on port 8080. The Roku always asks on port 80, so DSM's reverse proxy passes `www.radioroku.com` to it.

## 1. Start the container
1. Copy this repo (or `bin/py/roku_radio.py` plus this `docker/radio` folder) to the NAS.
2. Put your `presetbanks.json` (the app's `app_config/presetbanks.json`) in `docker/radio/data/`. It lists the stations offered.
3. In Container Manager, create a Project from `docker/radio/docker-compose.yml` (or run `docker compose -f docker/radio/docker-compose.yml up -d --build` over SSH).
4. Check it: `http://<NAS address>:8080/services/browse_stations.php?Top=true&Count=2` should return data (gzip XML).

## 2. Let port 80 reach it (DSM reverse proxy)
Control Panel -> Login Portal -> Advanced -> Reverse Proxy -> Create:
- Source: protocol HTTP, hostname `www.radioroku.com`, port 80
- Destination: protocol HTTP, hostname `localhost`, port 8080

Repeat for `radioroku.com` and `services1.radioroku.com` if wanted. DSM's own pages are unaffected: only requests carrying those host names are passed on.

## 3. Make the Roku find it
The name `www.radioroku.com` must resolve to the NAS address. Easiest: add it in your router's DNS or host list. Otherwise set the Roku's DNS 1 to a DNS server that answers it (the Roku UI app can do this, see its "Roku Radio service" card, DNS option; DSM's DNS Server package can too).

On the Roku shell: `ipset`, answer `M`, keep its IP, mask and gateway, set DNS Server 1, restart. To undo: `ipset`, answer `A`, restart.

## Notes
- Each Roku is told apart by its MAC address, with no password, so on a shared public server anyone who knew a MAC could change that unit's favourites.
- Only one copy should answer the names at a time: switch off the app's own radio service while the container is in use.
