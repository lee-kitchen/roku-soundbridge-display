#!/usr/bin/env python3
"""Radio endpoint TRIAL: lets a real SoundBridge talk to radio_test_server.py.

What it starts (and stops when it ends or after --minutes):
  * a DNS server on UDP 53 (bin/py/fwdns.py) that answers ONLY the Roku Radio names
    (www.radioroku.com, radioroku.com, services1.radioroku.com) with this PC's address and passes every other
    question to your router, so the unit keeps working;
  * the test web server (radio_test_server.py) on TCP 80.
It only answers read-style requests, never writes to the unit, and never touches firmware.

The unit must use this PC as DNS 1 (shell: ipset; it was set this way for the update trial, see Firmware_Notes.md).
Undo on the unit: ipset, choose A (automatic), reboot.

  python radio_trial.py --check       # test the DNS and web parts from this PC only; nothing involves the unit
  python radio_trial.py               # run for 15 minutes (or Ctrl+C)
  python radio_trial.py --typemap 1=Language,2=Genre,3=Country
"""
import argparse
import os
import socket
import struct
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "bin", "py")))
sys.path.insert(0, HERE)
import fwdns  # noqa: E402
import radio_test_server as rts  # noqa: E402

NAMES = {"www.radioroku.com", "radioroku.com", "services1.radioroku.com"}


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))          # no packet is sent; this only picks the outgoing interface
        return s.getsockname()[0]
    finally:
        s.close()


def log(who, what):
    print("[%s] %s  %s" % (time.strftime("%H:%M:%S"), who, what), flush=True)


def ask_dns(server, name):
    q = struct.pack("!HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0)
    for part in name.split("."):
        q += bytes([len(part)]) + part.encode()
    q += b"\0" + struct.pack("!HH", 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(3)
    try:
        s.sendto(q, (server, 53))
        r = s.recvfrom(512)[0]
        n = struct.unpack("!H", r[6:8])[0]
        return socket.inet_ntoa(r[-4:]) if n else None
    except OSError as e:
        return "error: %s" % e
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="test from this PC only, then stop")
    ap.add_argument("--minutes", type=float, default=15)
    ap.add_argument("--upstream", default=os.environ.get("ROKU_DNS_UPSTREAM", "192.168.1.1"))
    ap.add_argument("--typemap", help="e.g. 1=Language,2=Genre,3=Country")
    ap.add_argument("--presets", help="path to the app's presetbanks.json: serve those stations (they already play on the unit)")
    a = ap.parse_args()
    if a.typemap:
        for pair in a.typemap.split(","):
            k, v = pair.split("=")
            rts.TYPE_MAP[k.strip()] = v
    if a.presets:
        print("loaded %d stations from %s" % (rts.load_presets(a.presets), a.presets))
    ip = lan_ip()
    fwdns.EXTRA = set(NAMES)
    err = fwdns.start(ip, a.upstream, log)
    if err:
        sys.exit(err)
    try:
        httpd = ThreadingHTTPServer(("0.0.0.0", 80), rts.H)
    except OSError as e:
        fwdns.stop()
        sys.exit("Could not listen on port 80: %s" % (e.strerror or e))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print("Radio trial on %s: DNS answers %s; web server on port 80." % (ip, ", ".join(sorted(NAMES))), flush=True)
    try:
        if a.check:
            ok = True
            for n in sorted(NAMES):
                got = ask_dns(ip, n)
                print("DNS %-26s -> %s %s" % (n, got, "OK" if got == ip else "FAIL"))
                ok = ok and got == ip
            other = ask_dns(ip, "example.com")
            print("DNS %-26s -> %s (forwarded to %s)" % ("example.com", other, a.upstream))
            r = urllib.request.urlopen(urllib.request.Request("http://%s/services/browse_stations.php?Genre=80s" % ip, headers={"Host": "www.radioroku.com"}), timeout=5)
            print("HTTP browse_stations ->", r.status, r.headers.get("Content-Type"))
            ok = ok and r.status == 200
            print("CHECK", "PASSED" if ok else "FAILED")
            return 0 if ok else 1
        print("Now use the unit: Internet Radio > Browse (Genres, Locations, Languages), Search, Top Stations. Ctrl+C to stop.", flush=True)
        end = time.time() + a.minutes * 60
        while time.time() < end:
            time.sleep(0.5)
        print("Time is up; stopping.")
    except KeyboardInterrupt:
        print("Stopping.")
    finally:
        httpd.shutdown()
        fwdns.stop()


if __name__ == "__main__":
    sys.exit(main() or 0)
