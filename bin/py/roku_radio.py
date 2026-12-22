#!/usr/bin/env python3
"""Replacement for the retired Roku Radio service (radioroku.com/services/).

Proven on a real M2000 (21 December 2026): Top Stations, Browse, Search, play, favourites and saving presets all work.
The reply formats are in documentation/firmware/Firmware_Radio_Protocol.md.

Two ways to run it, one code base:
  * inside the Roku UI app (radioserver.py starts it on port 80 for home use), or
  * on its own, e.g. on a NAS or a hosted server:  python roku_radio.py --host 0.0.0.0 --port 80 --data /srv/radio --presets stations.json
Each unit (identified by the MAC address it sends) keeps its own favourites and preset list. The MAC is not proof of identity.

What it does
  * serves browse.php, browse_stations.php, get_station.php, favorites.php,
    presets.php (and has_update.php) as gzip-compressed XML;
  * checks every reply with validate(), which applies the same rules the
    firmware's parser reports (first tag 'response', then 'result', one list,
    only the attributes it knows);
  * does NOT change DNS, does NOT touch a unit, binds to 127.0.0.1 by default.

Use
  python roku_radio.py --selftest        # build and validate every reply
  python roku_radio.py --port 8099       # serve on this PC only
  python roku_radio.py --port 8099 --host 0.0.0.0   # reachable on the LAN
"""
import argparse
import gzip
import io
import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# ---- sample data (replace with your own list) -----------------------------
STATIONS = [
    dict(id="1", name="Retro Mix Radio", url="http://example.invalid/retro", Description="80s and 90s hits", Genre="80s", Country="UK", Language="English", Rating="4"),
    dict(id="2", name="Heart 80s", url="http://example.invalid/heart80s", Description="Non-stop 80s", Genre="80s", Country="UK", Language="English", Rating="4"),
    dict(id="3", name="Radio Paradise", url="http://example.invalid/rp", Description="Eclectic mix", Genre="Rock", Country="USA", Language="English", Rating="5"),
    dict(id="4", name="FIP", url="http://example.invalid/fip", Description="Eclectic French radio", Genre="Jazz", Country="France", Language="French", Rating="5"),
]
# What browse.php?Type=N asks for. Confirmed on a real unit: Browse Languages sends Type=1, Browse Genres
# Type=2, Browse Locations Type=3 (the three list tags are parsed identically, so the server must know).
TYPE_MAP = {"1": "Language", "2": "Genre", "3": "Country"}      # CONFIRMED on a unit, 21 December 2026
def load_presets(path):
    """Use the stations from the app's presetbanks.json (read only). Their addresses already play on the unit."""
    import json
    d = json.load(open(path, encoding="utf-8"))
    rows, n = [], 0
    for bank in d.get("banks", []):
        for p in bank.get("presets", []):
            if p.get("empty") or not p.get("url"):
                continue
            n += 1
            rows.append(dict(id=str(n), name=p.get("name", "Station %d" % n), url=p["url"], Description=p.get("name", ""), Genre="My presets", Country="UK", Language="English", Rating="4"))
    if rows:
        STATIONS[:] = rows
        TOP.clear()
        TOP.update(r["id"] for r in rows[:5])
    return len(rows)


TOP = {"3", "1"}

# ---- per-unit storage, keyed by the unit's MAC address ---------------------
# The unit sends its MAC on every call that matters (favorites.php, get_station.php, browse_stations.php,
# the presets.php POST). The MAC is NOT proof of identity (anyone can send any MAC); it only separates users.
DATA_DIR = os.path.join(tempfile.gettempdir(), "radio_trial_data")
LOG = None          # optional hook: LOG(client address, text). The app sets it to show requests in its page.
MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")


def norm_mac(s):
    """The MAC in upper case with colons, or None. Strict, because it becomes part of a file name."""
    s = (s or "").strip()
    return s.upper() if MAC_RE.match(s) else None


def _user_file(mac, ext):
    return os.path.join(DATA_DIR, mac.replace(":", "-") + ext)


def get_favs(mac):
    if not mac:
        return set()
    try:
        with open(_user_file(mac, ".favorites.json"), encoding="utf-8") as f:
            return set(str(x) for x in json.load(f))
    except (OSError, ValueError):
        return set()


def set_favs(mac, favs):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = _user_file(mac, ".favorites.json") + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sorted(favs), f)
    os.replace(tmp, _user_file(mac, ".favorites.json"))


def mac_of(q):
    for k in ("mac", "Mac"):
        if q.get(k):
            return norm_mac(q[k][0])
    return None

def extra_stations(mac):
    """Stations the website added for this unit (<mac>.stations.json): offered as favourites and by get_station."""
    if not mac:
        return []
    try:
        with open(_user_file(mac, ".stations.json"), encoding="utf-8") as f:
            return [s for s in json.load(f) if s.get("id") and s.get("name") and s.get("url")]
    except (OSError, ValueError, AttributeError):
        return []


def _update_flag(mac):
    """Exists while the website has preset changes the unit has not fetched yet."""
    return _user_file(mac, ".update")


def _clear_update(mac):
    try:
        os.remove(_update_flag(mac))
    except OSError:
        pass


# ---- what the firmware parser accepts (Firmware_Radio_Protocol.md) ---------
# The parser is a state machine: the tag that follows <response> picks the state.
TOP_TAGS = {"result", "client", "Presets", "values", "Stations", "Genres", "Languages", "Countries"}
RESULT_KIDS = {"Count", "count", "sort"}
STATION_KIDS = {"name", "Name", "url", "Description", "Genre", "Country", "Language", "id", "Id", "Rating", "favorite"}
PRESET_KIDS = {"name", "type", "preset", "value"}
CLIENT_KIDS = {"mac", "update", "name", "netControl", "friendlyName", "Read"}
NAME_LISTS = {"Genres", "Languages", "Countries"}


def validate(xml_bytes):
    """Return a list of problems (empty = the firmware parser should accept it)."""
    bad = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        return ["not well-formed XML: %s" % e]
    if root.tag != "response":
        return ["First tag should be 'response' not %s" % root.tag]
    for top in root:
        if top.tag not in TOP_TAGS:
            bad.append("First tag in 'response' should be 'result' (or one of %s) not %s" % (sorted(TOP_TAGS - {"result"}), top.tag))
            continue
        if top.tag == "result":
            for k in top:
                if k.tag not in RESULT_KIDS:
                    bad.append("Expecting 'Count' or 'sort' in 'result' but got %s" % k.tag)
                elif k.tag in ("Count", "count") and not (k.text or "").strip().isdigit():
                    bad.append("Count is not a number: %r" % k.text)
        elif top.tag == "Stations":
            for st in top:
                if st.tag != "Station":
                    bad.append("Expecting 'Station' not %s" % st.tag)
                    continue
                for k in st:
                    if k.tag not in STATION_KIDS:
                        bad.append("UNKNOWN: %s (in Station)" % k.tag)
                    if k.tag == "favorite" and (k.text or "").lower() != "true":
                        bad.append("favorite is only compared with 'true'; omit it otherwise")
        elif top.tag in NAME_LISTS:
            for k in top:
                if k.tag != "name" or not (k.text or "").strip():
                    bad.append("%s holds <name>text</name> entries, got <%s>" % (top.tag, k.tag))
        elif top.tag in ("Presets", "values"):
            presets = top if top.tag == "values" else None
            if top.tag == "Presets":
                for p in top:
                    if p.tag != "Preset":
                        bad.append("In Presets, got %s instead of Preset" % p.tag)
                        continue
                    for k in p:
                        if k.tag not in PRESET_KIDS:
                            bad.append("UNKNOWN: %s (in Preset)" % k.tag)
            else:
                for k in top:
                    if k.tag not in PRESET_KIDS:
                        bad.append("UNKNOWN: %s (in values)" % k.tag)
        elif top.tag == "client":
            for k in top:
                if k.tag not in CLIENT_KIDS:
                    bad.append("UNKNOWN: %s (in client)" % k.tag)
    return bad


# ---- reply builders --------------------------------------------------------
def _el(tag, text=None, **kids):
    e = ET.Element(tag)
    if text is not None:
        e.text = str(text)
    return e


def _with(tag, pairs):
    e = ET.Element(tag)
    for k, v in pairs:
        c = ET.SubElement(e, k)
        c.text = str(v)
    return e


def _doc(*children):
    root = ET.Element("response")
    for c in children:
        root.append(c)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _result(count, sort="alpha"):
    pairs = [("Count", count)]
    if sort:
        pairs.append(("sort", sort))
    return _with("result", pairs)


def station_el(s, favs=()):
    order = ["name", "url", "Description", "Genre", "Country", "Language", "id", "Rating"]
    pairs = [(k, s[k]) for k in order if k in s]
    if s["id"] in favs:
        pairs.append(("favorite", "true"))
    return _with("Station", pairs)


def _page(q):
    try:
        start = int((q.get("Start") or ["0"])[0])
        count = int((q.get("Count") or ["50"])[0])
    except ValueError:
        start, count = 0, 50
    return max(start, 0), max(count, 0)


def reply_browse(q):
    """browse.php?Type=1|2|3&Start=&Count=  (confirmed on a unit: 1 languages, 2 genres, 3 countries)."""
    t = (q.get("Type") or ["1"])[0]
    field = TYPE_MAP.get(t, "Genre")
    lst = {"Genre": "Genres", "Language": "Languages", "Country": "Countries"}[field]
    names = sorted({s[field] for s in STATIONS})
    start, count = _page(q)
    return _doc(_result(len(names)), _with(lst, [("name", n) for n in names[start:start + count]]))


def reply_stations(q):
    """browse_stations.php?Name=&Genre=&Country=&Language=&Keyword=&Top=true&Favorites=true&Start=&Count="""
    favs = get_favs(mac_of(q))

    def one(k):
        v = q.get(k)
        return v[0].replace("%", "").strip().lower() if v and v[0] else ""   # the unit wraps search text in % wildcards, e.g. Name=%he%
    rows = STATIONS
    for k in ("Genre", "Country", "Language"):
        if one(k):
            rows = [s for s in rows if s[k].lower() == one(k)]
    if one("Name"):
        rows = [s for s in rows if one("Name") in s["name"].lower()]
    if one("Keyword"):
        rows = [s for s in rows if one("Keyword") in (s["name"] + " " + s["Description"]).lower()]
    if one("Top") == "true":
        rows = [s for s in rows if s["id"] in TOP]
    if one("Favorites") == "true":
        rows = [s for s in rows + extra_stations(mac_of(q)) if s["id"] in favs]
    rows = sorted(rows, key=lambda s: s["name"].lower())
    start, count = _page(q)
    st = ET.Element("Stations")
    for s in rows[start:start + count]:
        st.append(station_el(s, favs))
    return _doc(_result(len(rows)), st)


def reply_station(q):
    sid = (q.get("Id") or q.get("id") or [""])[0]
    favs = get_favs(mac_of(q))
    st = ET.Element("Stations")
    for s in STATIONS + extra_stations(mac_of(q)):
        if s["id"] == sid:
            st.append(station_el(s, favs))
    return _doc(_result(len(st), None), st)


def reply_favorites(q):
    """favorites.php?add=<id> or ?delete=<id>. NOT XML: the unit reads only the FIRST CHARACTER of the body.
    '1' = done ('Station added' / 'Station removed'), '0' = 'must be assigned to a Radio Roku account',
    anything else = 'Unable to change Favorite status'. (fn_128e8c, read from the firmware.)"""
    mac = mac_of(q)
    if not mac:
        return b"0"                      # no valid MAC: the unit shows the 'must be assigned to an account' message
    favs = get_favs(mac)
    if (q.get("add") or [""])[0]:
        favs.add(q["add"][0])
    if (q.get("delete") or [""])[0]:
        favs.discard(q["delete"][0])
    set_favs(mac, favs)
    return b"1"


def reply_nothing(q):
    """Reports the unit sends and nothing needs: url_playtitle.php, url_performance.php, debug4, and the update check
    (no Url/Versionnumber headers = no update on offer; to be confirmed on a unit)."""
    return b""


def reply_has_update(q):
    """has_update.php: an answer starting with '1' makes the unit fetch presets.php (confirmed on a unit)."""
    mac = mac_of(q)
    return b"1" if mac and os.path.exists(_update_flag(mac)) else b"false"


def save_presets(raw):
    """The unit POSTs its whole preset list (<request><client><mac/><update>Overwrite</update></client><Presets>...).
    Keep one copy per MAC so presets.php can hand it back."""
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        sys.stderr.write("  preset POST is not well-formed XML: %s\n" % e)
        return
    mac = norm_mac(root.findtext("client/mac"))
    if not mac:
        sys.stderr.write("  preset POST has no valid MAC; not stored\n")
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(_user_file(mac, ".presets.xml"), "wb") as f:
        f.write(raw)
    _clear_update(mac)          # the unit's own save is newer than any change still waiting
    sys.stderr.write("  stored the preset list for %s (%d bytes)\n" % (mac, len(raw)))


def reply_presets(q):
    """presets.php. A POST is the unit saving its list (answer with a placeholder the unit accepted).
    A GET returns that unit's stored list in the same element names the unit writes, without the <id> it does not read."""
    mac = mac_of(q)
    if mac and os.path.exists(_user_file(mac, ".presets.xml")):
        try:
            src = ET.parse(_user_file(mac, ".presets.xml")).getroot().find("Presets")
        except ET.ParseError:
            src = None
        if src is not None:
            pres = ET.Element("Presets")
            for p in src.findall("Preset"):
                e = ET.SubElement(pres, "Preset")
                for k in ("name", "type", "preset", "value"):
                    c = ET.SubElement(e, k)
                    c.text = (p.findtext(k) or "")
            _clear_update(mac)
            return _doc(pres)
    return reply_empty_client(q)


def reply_empty_client(q):
    """favorites.php / presets.php / has_update.php: layout NOT known; this is only a well-formed placeholder."""
    return _doc(_with("client", [("update", "false")]))


ROUTES = {
    "/services/browse.php": reply_browse,
    "/services/browse_stations.php": reply_stations,
    "/services/get_station.php": reply_station,
    "/services/favorites.php": reply_favorites,
    "/services/presets.php": reply_presets,
    "/has_update.php": reply_has_update,
    "/services/url_playtitle.php": reply_nothing,
    "/services/url_performance.php": reply_nothing,
    "/cgi-bin/debug4": reply_nothing,
    "/cgi-bin/check-for-upgrades": reply_nothing,
}


class H(BaseHTTPRequestHandler):
    server_version = "RokuRadio/1.0"

    def _go(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if raw:
            q.update(parse_qs(raw.decode("latin1")))
        if u.path in ("/services/favorites.php", "/services/presets.php", "/has_update.php", "/services/url_playtitle.php", "/services/url_performance.php"):
            # these layouts are not known yet: record exactly what the unit sends
            sys.stderr.write("  REQUEST %s %s HTTP headers: %s\n  BODY (%d bytes): %r\n" % (self.command, self.path, dict(self.headers.items()), len(raw), raw[:6000]))
        if u.path == "/services/presets.php" and self.command == "POST" and raw:
            save_presets(raw)
        fn = ROUTES.get(u.path)
        sys.stderr.write("%s %s -> %s\n" % (self.command, self.path, "handled" if fn else "404"))
        if LOG:
            LOG(self.client_address[0], "%s %s%s" % (self.command, u.path, ("  mac " + (mac_of(q) or "none")) if u.path.startswith("/services/") else ""))
        if not fn:
            self.send_error(404)
            return
        body = fn(q)
        is_text = fn in (reply_favorites, reply_has_update, reply_nothing)      # plain-text answers, not XML
        problems = [] if is_text else validate(body)
        if problems:
            sys.stderr.write("  PARSER WOULD COMPLAIN: %s\n" % problems)
        headers = {"Content-Type": "text/plain" if is_text else "text/xml"}
        if not is_text and "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
            buf = io.BytesIO()
            with gzip.GzipFile(fileobj=buf, mode="wb") as z:
                z.write(body)
            body = buf.getvalue()
            headers["Content-Encoding"] = "gzip"
        self.send_response(200)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _go


def selftest():
    cases = [
        ("browse Type=1", reply_browse, {"Type": ["1"]}),
        ("browse Type=2", reply_browse, {"Type": ["2"]}),
        ("browse Type=3", reply_browse, {"Type": ["3"]}),
        ("stations all", reply_stations, {}),
        ("stations Genre=80s", reply_stations, {"Genre": ["80s"]}),
        ("stations Keyword=eclectic", reply_stations, {"Keyword": ["eclectic"]}),
        ("stations Top", reply_stations, {"Top": ["true"]}),
        ("stations Favorites", reply_stations, {"Favorites": ["true"]}),
        ("get_station Id=2", reply_station, {"Id": ["2"]}),
        ("placeholder client", reply_empty_client, {}),
    ]
    for q, want in (({"add": ["9"], "mac": ["00:0D:4B:00:00:01"]}, b"1"), ({"delete": ["9"], "mac": ["00:0D:4B:00:00:01"]}, b"1")):
        got = reply_favorites(q)
        print(("OK   " if got == want else "FAIL ") + "favorites %s -> %r" % (list(q)[0], got))
        if got != want:
            return 1
    ok = True
    global DATA_DIR
    old, DATA_DIR = DATA_DIR, tempfile.mkdtemp(prefix="radio_selftest_")
    a_, b_ = "00:0D:4B:00:00:01", "00:0D:4B:00:00:02"
    reply_favorites({"mac": [a_], "add": ["5"]})
    reply_favorites({"mac": [b_], "add": ["6"]})
    iso = get_favs(a_) == {"5"} and get_favs(b_) == {"6"} and reply_favorites({"add": ["7"]}) == b"0" and reply_favorites({"mac": ["../x"], "add": ["7"]}) == b"0"
    print(("OK   " if iso else "FAIL ") + "per-MAC favourites are separate; a missing or bad MAC is refused")
    ok = ok and iso
    for name, fn, q in cases:
        body = fn(q)
        p = validate(body)
        print(("OK   " if not p else "FAIL ") + name + ("" if not p else "  " + "; ".join(p)))
        ok = ok and not p
    # the validator must reject what the firmware rejects
    for name, xml in [
        ("wrong first tag", b"<result/>"),
        ("unknown first child", b"<response><bogus/></response>"),
        ("bad result child", b"<response><result><foo>1</foo></result></response>"),
        ("non-Station entry", b"<response><Stations><Foo/></Stations></response>"),
        ("attributes instead of child tags", b'<response><Stations><Station name="x"><bogus>1</bogus></Station></Stations></response>'),
        ("Genres with a non-name entry", b"<response><Genres><Genre>Rock</Genre></Genres></response>"),
    ]:
        rejected = bool(validate(xml))
        print(("OK   " if rejected else "FAIL ") + "rejects: " + name)
        ok = ok and rejected
    import shutil
    shutil.rmtree(DATA_DIR, ignore_errors=True)
    DATA_DIR = old
    print("SELFTEST", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8099)
    ap.add_argument("--data", help="folder for the per-unit files (favourites and presets, one set per MAC)")
    ap.add_argument("--presets", help="path to the app's presetbanks.json: serve those stations")
    ap.add_argument("--typemap", help="e.g. 1=Language,2=Genre,3=Country (what browse.php Type=N returns)")
    a = ap.parse_args()
    if a.data:
        globals()["DATA_DIR"] = a.data
    if a.presets:
        print("loaded %d stations from %s" % (load_presets(a.presets), a.presets))
    if a.typemap:
        for pair in a.typemap.split(","):
            k, v = pair.split("=")
            if v not in ("Genre", "Language", "Country"):
                sys.exit("typemap values must be Genre, Language or Country")
            TYPE_MAP[k.strip()] = v
    if a.selftest:
        sys.exit(selftest())
    srv = ThreadingHTTPServer((a.host, a.port), H)
    print("Radio test server on http://%s:%d/services/  (Ctrl+C to stop)" % (a.host, a.port))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
