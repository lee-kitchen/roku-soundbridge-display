"""Run the whole radio service: the website, the stream relay and the Roku Radio replacement."""
import os

from waitress import serve

import app
import device

if __name__ == '__main__':
    device.start()
    # without a password the website answers this computer only
    host = '0.0.0.0' if app.PASSWORD else '127.0.0.1'
    port = int(os.environ.get('PORT', 8095))
    print('Website on http://%s:%d' % (host, port), flush=True)
    serve(app.app, host=host, port=port, threads=16)
