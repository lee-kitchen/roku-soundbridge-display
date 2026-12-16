"""Draw Japanese, Chinese and Korean text on a SoundBridge with its own fonts and read the screen back (RCP GetDisplayData).
Usage: python cjk_display_test.py <roku-ip>   -> writes cjk_test.png. Only changes what the display shows; nothing is written to the unit.
Needs Pillow."""
import socket,time,re
from PIL import Image
import sys
IP=sys.argv[1] if len(sys.argv)>1 else input('Roku address: ')
def rd(s,until,t=4):
    s.settimeout(0.5); b=b''; e=time.time()+t
    while time.time()<e and until not in b:
        try:
            d=s.recv(4096)
            if not d: break
            b+=d
        except Exception: pass
    return b
def grab():
    s=socket.create_connection((IP,5555),4); s.settimeout(3); buf=b''
    while b'roku: ready' not in buf: buf+=s.recv(4096)
    s.sendall(b'GetDisplayData\r\n'); buf=b''
    while True:
        d=s.recv(65536)
        if not d: break
        buf+=d
        m=re.search(rb'data bytes: (\d+)\r\n',buf)
        if m and len(buf)-m.end()>=int(m.group(1))*2: break
    s.close(); m=re.search(rb'data bytes: (\d+)\r\n',buf); n=int(m.group(1))
    return bytes.fromhex(buf[m.end():m.end()+n*2].decode())
def img(raw):
    im=Image.new('1',(512,32))
    for x in range(512):
        v=int.from_bytes(raw[x*4:x*4+4],'big')
        for y in range(32):
            if v>>(31-y)&1: im.putpixel((x,y),1)
    return im
sh=socket.create_connection((IP,4444),5); rd(sh,b'SoundBridge>')
sh.sendall(b'sketch\r\n'); rd(sh,b'sketch>'); sh.sendall(b'encoding utf8\r\n'); rd(sh,b'sketch>')
rows=[]
for f in [1,2,3,11,12,14]:
    cmds=['clear',f'font {f}','text 0 0 "A \u65e5\u672c\u8a9e \u4e2d\u6587 \u6f22\u5b57 \ud55c"']
    for c in cmds: sh.sendall(c.encode('utf-8')+b'\r\n'); rd(sh,b'sketch>',2)
    time.sleep(0.8); rows.append((f,img(grab())))
sh.sendall(b'clear\r\n'); rd(sh,b'sketch>',2); sh.sendall(b'exit\r\n'); time.sleep(.5); sh.close()
out=Image.new('1',(512,34*len(rows)))
for i,(f,im) in enumerate(rows): out.paste(im,(0,i*34))
out=out.resize((1024,68*len(rows)),Image.NEAREST); out.save('cjk_test.png'); print('saved',[f for f,_ in rows])
