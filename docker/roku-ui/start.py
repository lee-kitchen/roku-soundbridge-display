"""Container start: give an empty data folder its starter fonts, sprites and screens, then run Roku UI."""
import os
import shutil
import sys

data = os.environ.get('ROKU_DATA', '/data')
for name in ('fonts', 'sprites', 'screens'):
    target = os.path.join(data, name)
    if not os.path.exists(target):                      # yours from then on: never overwritten by a new build
        shutil.copytree(os.path.join('/app/starter', name), target)

os.execv(sys.executable, [sys.executable, '/app/bin/py/roku_ui.py', '--no-browser', '--lan',
                          '--port', os.environ.get('ROKU_PORT', '8090')])
