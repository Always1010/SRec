"""Collect license metadata and bundled notices for the published .NET dependency graph."""
import json
import shutil
import sys
from pathlib import Path
from xml.etree import ElementTree

output, cache = map(Path, sys.argv[1:])
manifest = json.loads((output / 'BililiveRecorder.Cli.deps.json').read_text())
inventory = {}
for name, library in manifest['libraries'].items():
    if library['type'] == 'runtimepack':
        package = name.removeprefix('runtimepack.').lower()
    elif library['type'] == 'package':
        package = library['path']
    else:
        continue
    folder = cache / package
    metadata = ElementTree.parse(next(folder.glob('*.nuspec'))).find('{*}metadata')
    fields = {key: metadata.findtext('{*}' + key) for key in
              ['authors', 'copyright', 'license', 'licenseUrl', 'projectUrl']}
    notices = []
    for file in sorted(folder.iterdir()):
        if file.is_file() and (file.name.lower().startswith(('license', 'third-party', 'thirdparty', 'notice', 'copying'))
                               or file.name == fields['license']):
            dest = output / 'licenses' / 'nuget' / package / file.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, dest)
            notices.append(str(dest.relative_to(output)))
    inventory[name] = {**fields, 'notices': notices}

(output / 'licenses' / 'nuget.json').write_text(json.dumps(inventory, indent=2, ensure_ascii=False) + '\n')
