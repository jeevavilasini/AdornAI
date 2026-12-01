"""Fetch real jewellery product photos from Bluestone's public catalogue for AdornAI.

Downloads the shop's product sitemap, matches each catalog item to a product page,
saves the published product image, records source/credit, and updates catalog.json.
Images remain the property of the shop and are used for this non-commercial demo only.
"""
import json, re, time, io, html
from pathlib import Path
from datetime import date
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
SITEMAP = 'https://www.bluestone.com/products-sitemap.xml'
CATEGORY_POOLS = {
    'necklace': ('necklaces', 'pendants', 'chains'),
    'earrings': ('earrings',),
    'bracelet': ('bracelets', 'bangles'),
    'ring': ('rings',),
}
NOISE = ('kids', 'couple', 'baby', 'coin', 'chain-for-men')


def get(url, limit=8_000_000):
    host = urlparse(url).hostname or ''
    if not host.endswith('bluestone.com'):
        raise ValueError('Unexpected host ' + host)
    req = Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    with urlopen(req, timeout=30) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Response too large')
    return data


def product_urls():
    xml = get(SITEMAP, 30_000_000).decode('utf-8', 'replace')
    out = {}
    for url in re.findall(r'<loc>([^<]+)</loc>', xml):
        parts = urlparse(url).path.strip('/').split('/')
        if len(parts) == 2 and '~' in parts[1]:
            out.setdefault(parts[0], []).append(url)
    return out


def score(product, candidate):
    slug = candidate.lower()
    words = set(re.findall(r'[a-z]+', product['name'].lower())) | set(product['metal'].split('_'))
    tokens = set(re.findall(r'[a-z]+', slug))
    hits = len(words & tokens)
    if product['metal'] in slug or product['metal'].replace('_', ' ') in slug:
        hits += 2
    return hits


def candidates_for(product, all_urls, used):
    segs = CATEGORY_POOLS.get(product['category'], ())
    pool = [u for s in segs for u in all_urls.get(s, [])]
    pool = [u for u in pool if not any(n in u.lower() for n in NOISE)]
    seen, uniq = set(), []
    for u in pool:
        if u not in seen:
            seen.add(u)
            uniq.append(u)
    ranked = sorted(uniq, key=lambda u: (-score(product, u), u))
    fresh = [u for u in ranked if u not in used]
    return (fresh or ranked)[:6]


def page_image(url):
    html_text = get(url, 4_000_000).decode('utf-8', 'replace')
    m = re.search(r'property="og:image"\s+content="([^"]+)"', html_text)
    if not m:
        m = re.search(r'content="([^"]+)"\s+property="og:image"', html_text)
    if not m:
        m = re.search(r'https://kinclimg\d*\.bluestone\.com/[^"\']+giproduct[^"\']+', html_text)
    if not m:
        raise ValueError('No product image found')
    return html.unescape(m.group(1))


def to_jpeg(data, target):
    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        bg = Image.new('RGB', im.size, (240, 240, 240))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert('RGB')
    im.thumbnail((900, 900))
    im.save(target, format='JPEG', quality=88)
    return im.size


def main():
    products = json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8'))
    (ROOT / 'static' / 'products').mkdir(parents=True, exist_ok=True)
    (ROOT / 'photos').mkdir(exist_ok=True)
    credits_file = ROOT / 'photo_credits.json'
    credits = json.loads(credits_file.read_text(encoding='utf-8')) if credits_file.exists() else {}

    print('Loading shop sitemap…', flush=True)
    all_urls = product_urls()
    print({k: len(v) for k, v in all_urls.items()}, flush=True)

    used = set()
    failures = []
    for p in products:
        pid = p['id']
        done = False
        for url in candidates_for(p, all_urls, used):
            try:
                img = page_image(url)
                time.sleep(0.2)
                data = get(img)
                size = to_jpeg(data, ROOT / 'static' / 'products' / f'{pid}.jpg')
                (ROOT / 'photos' / f'{pid}.jpg').write_bytes((ROOT / 'static' / 'products' / f'{pid}.jpg').read_bytes())
                used.add(url)
                credits[pid] = {
                    'shop': 'Bluestone',
                    'title': p['name'],
                    'source': url,
                    'image': img,
                    'author': 'Bluestone (product photograph)',
                    'license': 'Shop product image — publicly accessible, used for a non-commercial demo',
                    'license_url': url,
                    'size': f'{size[0]}x{size[1]}',
                    'retrieved': date.today().isoformat(),
                    'note': 'Illustrative match to the catalogue item; not the exact product.',
                }
                credits_file.write_text(json.dumps(credits, indent=2, ensure_ascii=False), encoding='utf-8')
                p['image'] = f'/static/products/{pid}.jpg'
                print('Saved', pid, p['name'], '->', url, flush=True)
                done = True
                break
            except Exception as exc:
                print('  skipped', url, exc, flush=True)
            time.sleep(0.2)
        if not done:
            failures.append(pid)
            print('FAILED', pid, p['name'], flush=True)

    (ROOT / 'catalog.json').write_text(json.dumps(products, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'Done. updated={len(products) - len(failures)} failed={failures}')
    if not failures:
        for svg in (ROOT / 'static' / 'products').glob('*.svg'):
            svg.unlink()
        print('Removed sample SVG illustrations.')
    else:
        print('Kept sample SVGs for failed items.')


if __name__ == '__main__':
    main()
