"""Build the installable Blender add-on without caches, logs or development files."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / 'dist' / 'm3addon-0.6.0-Blender-4.3.zip'


def build():
    files = [ROOT / name for name in (
        '__init__.py', 'common.py', 'm3.py', 'm3import.py', 'm3export.py',
        'shared.py', 'structures.xml', 'LICENSE', 'README.md',
    )]
    for folder in ('cm', 'im', 'ui'):
        files.extend(sorted((ROOT / folder).glob('*.py')))
    ARCHIVE.parent.mkdir(exist_ok=True)
    with ZipFile(ARCHIVE, 'w', ZIP_DEFLATED, compresslevel=9) as archive:
        for source in files:
            archive.write(source, 'm3addon/' + source.relative_to(ROOT).as_posix())
    print(ARCHIVE)
    return ARCHIVE


if __name__ == '__main__':
    build()
