"""Where the shared modules and this site's own files are. Import this before anything from bin/py."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHARED = os.path.normpath(os.path.join(HERE, '..', 'bin', 'py'))      # in Docker the shared modules sit beside this file
if os.path.isdir(SHARED):
    sys.path.append(SHARED)
DATA = os.environ.get('RADIO_DATA') or os.path.join(HERE, 'data')
os.makedirs(DATA, exist_ok=True)

import shortlinks  # noqa: E402

shortlinks.PATH = os.path.join(DATA, 'shortlinks.json')
