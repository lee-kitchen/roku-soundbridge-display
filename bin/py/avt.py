"""The Roku as a UPnP renderer: tell it which song to play and which comes next (AVTransport).

The SoundBridge plays one address and then stops, but it also accepts a "next" address (SetNextAVTransportURI) and moves on to it by
itself when the song ends. Found on the M2000 (3.0.44), 2026-12-17: SetAVTransportURI, Play, SetNextAVTransportURI and Stop work;
Seek does not (error 710). Always send the song's details (DIDL-Lite with a protocolInfo): without them the Roku plays the song but
reports itself as stopped over RCP, with no address, so the rest of the app could not see what is playing."""
import html
import re
import urllib.error
import urllib.request

AVT = 'urn:schemas-upnp-org:service:AVTransport:1'
_CTL = {}                                   # Roku address -> AVTransport control path, read from its description once


def _control(ip):
    if ip not in _CTL:
        path = '/UD/?2'                     # what the M2000 uses, if the description cannot be read
        try:
            with urllib.request.urlopen(f'http://{ip}/DeviceDescription.xml', timeout=4) as r:
                d = r.read(200_000).decode('utf-8', 'replace')
            for blk in re.findall(r'<service>(.*?)</service>', d, re.S):
                if AVT in blk:
                    m = re.search(r'<controlURL>\s*(.*?)\s*</controlURL>', blk, re.S)
                    if m:
                        path = m.group(1) if m.group(1).startswith('/') else '/' + m.group(1)
        except (OSError, ValueError):
            return path                     # not remembered: try the description again next time
        _CTL[ip] = path
    return _CTL[ip]


def call(ip, action, args=(), timeout=8):
    """Send one AVTransport action. Returns the reply's text; raises ValueError if the Roku refused it or did not answer."""
    body = ''.join(f'<{k}>{v}</{k}>' for k, v in [('InstanceID', 0)] + list(args))
    env = ('<?xml version="1.0" encoding="utf-8"?>'
           '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
           f'<s:Body><u:{action} xmlns:u="{AVT}">{body}</u:{action}></s:Body></s:Envelope>')
    req = urllib.request.Request(f'http://{ip}{_control(ip)}', env.encode('utf-8'),
                                 {'Content-Type': 'text/xml; charset="utf-8"', 'SOAPACTION': f'"{AVT}#{action}"'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(100_000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        txt = e.read(20_000).decode('utf-8', 'replace')
        m = re.search(r'<errorDescription>(.*?)</errorDescription>', txt, re.S)
        raise ValueError(f'{action}: ' + (m.group(1).strip() if m else f'HTTP {e.code}')) from None
    except OSError as e:
        raise ValueError(f'{action}: {e}') from None


def didl(item):
    """The song's details as the escaped DIDL-Lite text the Roku wants. item: {'url','title','artist','album','mime'}."""
    e = lambda s: html.escape(str(s or ''), quote=False)
    x = ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" xmlns:dc="http://purl.org/dc/elements/1.1/" '
         'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/"><item id="lyr" parentID="0" restricted="1">'
         f'<dc:title>{e(item.get("title") or "Track")}</dc:title>'
         + (f'<dc:creator>{e(item["artist"])}</dc:creator><upnp:artist>{e(item["artist"])}</upnp:artist>' if item.get('artist') else '')
         + (f'<upnp:album>{e(item["album"])}</upnp:album>' if item.get('album') else '')
         + '<upnp:class>object.item.audioItem.musicTrack</upnp:class>'
         f'<res protocolInfo="http-get:*:{e(item.get("mime") or "audio/mpeg")}:*">{e(item["url"])}</res></item></DIDL-Lite>')
    return html.escape(x, quote=False)


def play_now(ip, item):
    """Play this song now."""
    call(ip, 'SetAVTransportURI', [('CurrentURI', html.escape(item['url'], quote=False)), ('CurrentURIMetaData', didl(item))])
    call(ip, 'Play', [('Speed', 1)])


def set_next(ip, item):
    """The song to move on to when the current one ends."""
    call(ip, 'SetNextAVTransportURI', [('NextURI', html.escape(item['url'], quote=False)), ('NextURIMetaData', didl(item))])


def stop(ip):
    call(ip, 'Stop')
