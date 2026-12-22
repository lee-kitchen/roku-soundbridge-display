"""Point the radio's presets (and the station list) at this service's relay instead of the Roku UI app's.

  python move_presets.py                     show what would change
  python move_presets.py --apply             save a backup, then change the radio
Short links (?s=) are looked up in --links (default ../app_config/shortlinks.json); --banks is the app's station list."""
import argparse
import json
import os
import time
import urllib.parse

from paths import DATA, HERE

import myradio


def original(url, links):
    """The stream address inside an old relay address; anything else unchanged."""
    u = urllib.parse.urlparse(url)
    if u.path != '/radio':
        return url
    q = urllib.parse.parse_qs(u.query)
    return (q.get('u') or [''])[0] or links.get((q.get('s') or [''])[0], '') or url


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--links', default=os.path.join(HERE, '..', 'app_config', 'shortlinks.json'))
    ap.add_argument('--banks', default=os.path.join(HERE, '..', 'app_config', 'presetbanks.json'))
    a = ap.parse_args()
    c = myradio.config()
    if not c or not c.get('relay'):
        raise SystemExit('Set unit_ip, mac and relay in ' + os.path.join(DATA, 'site.json'))
    try:
        with open(a.links, encoding='utf-8') as f:
            links = json.load(f)
    except OSError:
        links = {}

    old = myradio.unit_presets(c)
    plan = []
    for p in old:
        url = original(p['url'], links)
        new = p['url'] if url.startswith(c['relay'].split('?')[0]) else myradio.playable(c, url)
        print(p['slot'], p['name'], '->', new if new != p['url'] else '(unchanged)')
        if new != p['url']:
            plan.append((p['slot'], p['name'], new))
    if not a.apply:
        print(len(plan), 'to change. Nothing was changed: add --apply.')
        return
    backup = os.path.join(DATA, 'presets-before-move-%s.json' % time.strftime('%Y%m%d-%H%M%S'))
    with open(backup, 'w', encoding='utf-8') as f:
        json.dump(old, f, indent=1)
    print('Backup:', backup)
    for slot, name, url in plan:
        myradio.save_preset(c, slot, name, url)
        print('saved', slot, flush=True)
    if os.path.exists(a.banks):
        with open(a.banks, encoding='utf-8') as f:
            banks = json.load(f)
        for bank in banks.get('banks', []):
            for p in bank.get('presets', []):
                if p.get('url'):
                    p['url'] = myradio.playable(c, original(p['url'], links))
        with open(os.path.join(DATA, 'presetbanks.json'), 'w', encoding='utf-8') as f:
            json.dump(banks, f, indent=1)
        print('Station list written; restart the service to load it.')


if __name__ == '__main__':
    main()
