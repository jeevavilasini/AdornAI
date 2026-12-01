"""Import your own licensed photos, named by catalogue ID (J001.jpg etc.)."""
import argparse,json
from pathlib import Path
from PIL import Image,ImageOps
root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('folder',type=Path);args=parser.parse_args()
ids={p['id'] for p in json.loads((root/'catalog.json').read_text())}
for path in sorted(args.folder.iterdir()):
    if path.stem.upper() not in ids or path.suffix.lower() not in ('.jpg','.jpeg','.png','.webp'):continue
    with Image.open(path) as im:
        im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1200,1200));im.save(root/'static/products'/f'{path.stem.upper()}.jpg',quality=92)
    print('Imported',path.name)
