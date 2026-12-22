# Radio station guide (website)

Search, browse and play internet radio. Station data: [radio-browser.info](https://www.radio-browser.info). Plan: [objective](../documentation/radio-site-objective.md).

## Run on a PC
    pip install -r requirements.txt
    python app.py
Then open http://127.0.0.1:8095

## Run on the Synology
1. Copy this folder to the NAS and run `docker compose up -d --build` in it.
2. DSM: Control Panel -> Login Portal -> Advanced -> Reverse Proxy: your hostname, HTTPS 443, to `http://localhost:8095`.
3. Add a certificate for the hostname.

Not ready to open to the internet yet: see phase 4 of the objective.
