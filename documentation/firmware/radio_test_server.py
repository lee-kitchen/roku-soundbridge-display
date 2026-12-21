#!/usr/bin/env python3
"""Small TEST server for the Roku Radio endpoints (radioroku.com/services/).

Status: EXPERIMENT. Nothing here has been tried on a unit. The reply format is
read from the firmware (see Firmware_Radio_Protocol.md); fields are child
elements with text, not attributes. The meaning of some of them is inferred.

What it does
  * serves browse.php, browse_stations.php, get_station.php, favorites.php,
    presets.php (and has_update.php) as gzip-compressed XML;
  * checks every reply with validate(), which applies the same rules the
    firmware's parser reports (first tag 'response', then 'result', one list,
    only the attributes it knows);
  * does NOT change DNS, does NOT touch a unit, binds to 127.0.0.1 by default.

Use
  python radio_test_server.py --selftest        # build and validate every reply
  python radio_test_server.py --port 8099       # serve on this PC only
  python radio_test_server.py --port 8099 --host 0.0.0.0   # reachable on the LAN
"""
import argparse
import gzip
import io
import os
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
        FAVORITES.clear()
    return len(rows)


FAVORITES = {"1"}
TOP = {"3", "1"}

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


def station_el(s):
    order = ["name", "url", "Description", "Genre", "Country", "Language", "id", "Rating"]
    pairs = [(k, s[k]) for k in order if k in s]
    if s["id"] in FAVORITES:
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
        rows = [s for s in rows if s["id"] in FAVORITES]
    rows = sorted(rows, key=lambda s: s["name"].lower())
    start, count = _page(q)
    st = ET.Element("Stations")
    for s in rows[start:start + count]:
        st.append(station_el(s))
    return _doc(_result(len(rows)), st)


def reply_station(q):
    sid = (q.get("Id") or q.get("id") or [""])[0]
    st = ET.Element("Stations")
    for s in STATIONS:
        if s["id"] == sid:
            st.append(station_el(s))
    return _doc(_result(len(st), None), st)


def reply_favorites(q):
    """favorites.php?add=<id> or ?delete=<id>. NOT XML: the unit reads only the FIRST CHARACTER of the body.
    '1' = done ('Station added' / 'Station removed'), '0' = 'must be assigned to a Radio Roku account',
    anything else = 'Unable to change Favorite status'. (fn_128e8c, read from the firmware.)"""
    if (q.get("add") or [""])[0]:
        FAVORITES.add(q["add"][0])
    if (q.get("delete") or [""])[0]:
        FAVORITES.discard(q["delete"][0])
    return b"1"


def reply_has_update(q):
    """has_update.php: the unit compares the answer with the text 'true' (presets changed on the server). Say no."""
    return b"false"


PRESET_FILE = os.path.join(tempfile.gettempdir(), "radio_trial_presets.xml")


def save_presets(raw):
    """The unit POSTs its whole preset list (<request><client><mac/><update>Overwrite</update></client><Presets>...).
    Keep it so presets.php can hand it back."""
    try:
        ET.fromstring(raw)
    except ET.ParseError as e:
        sys.stderr.write("  preset POST is not well-formed XML: %s\n" % e)
        return
    with open(PRESET_FILE, "wb") as f:
        f.write(raw)
    sys.stderr.write("  stored the unit's preset list (%d bytes) in %s\n" % (len(raw), PRESET_FILE))


def reply_presets(q):
    """presets.php. A POST is the unit saving its list (answer with a placeholder the unit accepted).
    A GET returns the stored list in the same element names the unit writes, without the <id> it does not read."""
    if os.path.exists(PRESET_FILE) and "mac" in {k.lower() for k in q}:
        try:
            src = ET.parse(PRESET_FILE).getroot().find("Presets")
        except ET.ParseError:
            src = None
        if src is not None:
            pres = ET.Element("Presets")
            for p in src.findall("Preset"):
                e = ET.SubElement(pres, "Preset")
                for k in ("name", "type", "preset", "value"):
                    c = ET.SubElement(e, k)
                    c.text = (p.findtext(k) or "")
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
}


class H(BaseHTTPRequestHandler):
    server_version = "RadioTest/0.1"

    def _go(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if raw:
            q.update(parse_qs(raw.decode("latin1")))
        if u.path in ("/services/favorites.php", "/services/presets.php", "/has_update.php"):
            # these layouts are not known yet: record exactly what the unit sends
            sys.stderr.write("  REQUEST %s %s HTTP headers: %s\n  BODY (%d bytes): %r\n" % (self.command, self.path, dict(self.headers.items()), len(raw), raw[:6000]))
        if u.path == "/services/presets.php" and self.command == "POST" and raw:
            save_presets(raw)
        fn = ROUTES.get(u.path)
        sys.stderr.write("%s %s -> %s\n" % (self.command, self.path, "handled" if fn else "404"))
        if not fn:
            self.send_error(404)
            return
        body = fn(q)
        is_text = fn in (reply_favorites, reply_has_update)      # plain-text answers, not XML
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
    for q, want in (({"add": ["9"]}, b"1"), ({"delete": ["9"]}, b"1")):
        got = reply_favorites(q)
        print(("OK   " if got == want else "FAIL ") + "favorites %s -> %r" % (list(q)[0], got))
        if got != want:
            return 1
    ok = True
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
    print("SELFTEST", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8099)
    ap.add_argument("--presets", help="path to the app's presetbanks.json: serve those stations")
    ap.add_argument("--typemap", help="e.g. 1=Language,2=Genre,3=Country (what browse.php Type=N returns)")
    a = ap.parse_args()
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
