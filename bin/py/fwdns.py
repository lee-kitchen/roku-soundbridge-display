"""A tiny DNS server for the software-update trial (see fwserver.py).

Roku's update site (soundbridgeupgrade.rokulabs.com) no longer exists, and most home routers cannot invent a name. So this answers that ONE name with this PC's
address, and passes every other question on, unchanged, to the real DNS server (the router), so the Roku keeps working if it is pointed at this PC.
It only reads and relays plain UDP DNS on port 53. It never changes anything on the Roku."""
import socket
import struct
import threading

HOST = 'soundbridgeupgrade.rokulabs.com'
_s = {'sock': None, 'run': False}
EXTRA = set()          # more names to answer with this PC's address (used by the radio trial in documentation/firmware/radio_trial.py)


def _qname(pkt):
    """(name, end of question, qtype) from a query packet, or None."""
    try:
        if len(pkt) < 17 or (pkt[2] & 0x80) or struct.unpack('!H', pkt[4:6])[0] != 1:
            return None
        i, parts = 12, []
        while pkt[i]:
            n = pkt[i]
            if n & 0xC0:
                return None
            parts.append(pkt[i + 1:i + 1 + n].decode('ascii', 'replace').lower())
            i += n + 1
        qtype, qclass = struct.unpack('!HH', pkt[i + 1:i + 5])
        return '.'.join(parts), i + 5, qtype, qclass
    except (IndexError, struct.error):
        return None


def _answer(pkt, end, qtype, ip):
    """A reply for HOST: the address for an A question, an empty 'no such type' reply for anything else (AAAA and so on)."""
    flags = 0x8080 | ((pkt[2] & 0x01) << 8)                  # a reply, recursion available, and the query's own 'recursion desired' bit
    head = pkt[:2] + struct.pack('!HHHHH', flags, 1, 1 if qtype == 1 else 0, 0, 0)
    body = pkt[12:end]
    if qtype != 1:
        return head + body
    return head + body + b'\xc0\x0c' + struct.pack('!HHIH', 1, 1, 60, 4) + socket.inet_aton(ip)


def _forward(pkt, upstream):
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.settimeout(3)
    try:
        u.sendto(pkt, (upstream, 53))
        return u.recvfrom(4096)[0]
    except OSError:
        return None
    finally:
        u.close()


def start(ip, upstream, log):
    """Listen on UDP 53. ip: the address to give for HOST. upstream: the real DNS server. log(who, what). Returns '' or an error text."""
    if _s['sock']:
        return ''
    sk = None
    e = None
    for where in ((ip, 53), ('0.0.0.0', 53)):      # this PC's own address first: Windows Internet Connection Sharing (SharedAccess) can hold 0.0.0.0:53, but a specific address still binds
        try:
            sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sk.bind(where)
            e = None
            break
        except OSError as err:
            e = err
            sk.close()
            sk = None
    if sk is None:
        return f'Could not listen on port 53 for the name lookups: {e.strerror or e}.'
    sk.settimeout(0.5)
    _s.update(sock=sk, run=True)
    count = {'fwd': 0}

    def one(pkt, addr):
        q = _qname(pkt)
        if q and (q[0] == HOST or q[0] in EXTRA):
            sk.sendto(_answer(pkt, q[1], q[2], ip), addr)
            log(addr[0], f'asked where {q[0]} is (type {q[2]}): answered {ip if q[2] == 1 else "nothing for that type"}')
            return
        r = _forward(pkt, upstream)
        count['fwd'] += 1
        if r:
            sk.sendto(r, addr)

    def loop():
        while _s['run']:
            try:
                pkt, addr = sk.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=one, args=(pkt, addr), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    return ''


def stop():
    _s['run'] = False
    sk, _s['sock'] = _s['sock'], None
    if sk:
        try:
            sk.close()
        except OSError:
            pass
