# Radio station guide (website)

Search, browse and play internet radio. Station data: [radio-browser.info](https://www.radio-browser.info). Plan: [objective](../documentation/radio-site-objective.md).

## Run on a PC
    pip install -r requirements.txt
    python app.py
Then open http://127.0.0.1:8095

## My radio (presets and favourites)
Works only on the PC running the site, with the Roku UI app's "Roku Radio service" on.

1. Create `app_config/radio/site.json`: `{"unit_ip": "192.168.1.149", "mac": "00:0D:4B:..", "relay": "http://<pc>:8090/radio?u="}`
2. On the radio, turn **Settings > Data Upload** on, and set its DNS 1 to the PC.
3. Save a preset on the page. The radio collects the list at its next check (up to 10 minutes).

Saving replaces the radio's whole preset list. Presets saved this way carry no station id.

## Run on the Synology
1. Copy this folder to the NAS and run `docker compose up -d --build` in it.
2. DSM: Control Panel -> Login Portal -> Advanced -> Reverse Proxy: your hostname, HTTPS 443, to `http://localhost:8095`.
3. Add a certificate for the hostname.

Not ready to open to the internet yet: see phase 4 of the objective.
