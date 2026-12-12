"""Run from a regular Python 3 interpreter. Uses disposable Blender preferences."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from build_addon import build

if __name__ == '__main__':
    archive = build()
    with tempfile.TemporaryDirectory() as tmp:
        env = os.environ.copy()
        for directory in ('CONFIG', 'SCRIPTS', 'DATAFILES', 'EXTENSIONS'):
            folder = Path(tmp) / directory
            folder.mkdir()
            env['BLENDER_USER_' + directory] = str(folder)
        subprocess.run([
            os.environ.get('BLENDER', 'blender'), '--background', '--factory-startup',
            '--threads', '2', '--python-exit-code', '1', '--python',
            str(ROOT / 'tests' / 'roundtrip.py'), '--', str(archive), tmp,
        ], cwd=tmp, check=True, env=env)
