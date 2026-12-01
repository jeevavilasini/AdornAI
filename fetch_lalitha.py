"""Fetch featured jewellery from Sri Lalitha Jewellers (lalitha.co.in) for AdornAI.

Collects product name, price, photo and live product-page URL, saves the photos
under static/lalitha, records source credits, and writes lalitha.json which the
app serves at /api/lalitha. Clicking a card opens the shop's own product page.
Images stay the property of the shop and are used for this non-commercial demo only.
"""
import json, re, time, io
from pathlib import Path
from datetime import date
from urllib.request import Request, urlopen
from urllib.parse import urljoin
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
BASE = 'https://lalitha.co.in'
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
PAGES = [
    '/',
    '/jewellery/necklace22516', '/jewellery/necklace22516?p=2',
    '/jewellery/earrings23020', '/jewellery/earrings23020?p=2',
    '/jewellery/rings22519', '/jewellery/rings22519?p=2',
    '/jewellery/bangles22709', '/jewellery/bangles22709?p=2',
    '/jewellery/pendants22715', '/jewellery/pendants22715?p=2',
    '/jewellery/bracelets22679', '/jewellery/bracelets22679?p=2',
    '/jewellery/jhumkas22518', '/jewellery/jhumkas22518?p=2',
    '/jewellery/long-haar24420', '/jewellery/long-haar24420?p=2',
    '/jewellery/black-beeds-chains22718', '/jewellery/black-beeds-chains22718?p=2',
]
TARGET = 48
PER_CATEGORY = 5


ALLOWED_HOSTS = ('lalitha.co.in', 'img.jewelflix.com')


def get(url, limit=8_000_000, binary=False):
    host = (url.split('/')[2]).lower()
    if host not in ALLOWED_HOSTS:
        raise ValueError('Unexpected host ' + host)
    with urlopen(Request(url, headers={'User-Agent': UA}), timeout=30) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Response too large')
    return data if binary else data.decode('utf-8', 'replace')


def parse_cards(page_html):
    cards = []
    for chunk in page_html.split('<div class="product-miniature"')[1:]:
        url = re.search(r'href="(/jewellery/[^"]+)"', chunk)
        img = re.search(r'data-src="(https://img\.jewelflix\.com[^"]+)"', chunk)
        name = re.search(r'product-item-link"[^>]*>([^<]+)</a>', chunk)
        price = re.search(r'₹\s?([\d,]+)', chunk)
        if not (url and img and name):
            continue
        cards.append({
            'url': url.group(1),
            'image': img.group(1),
            'name': name.group(1).strip(),
            'price': int(price.group(1).replace(',', '')) if price else None,
        })
    return cards


def label(slug):
    slug = re.sub(r'\d+$', '', slug)
    return slug.replace('+', ' ').replace('-', ' ').title()


def to_jpeg(data, target):
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        bg = Image.new('RGB', im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert('RGB')
    im.thumbnail((800, 800))
    im.save(target, format='JPEG', quality=88)
    return im.size


def main():
    (ROOT / 'static' / 'lalitha').mkdir(parents=True, exist_ok=True)
    credits_file = ROOT / 'photo_credits.json'
    credits = json.loads(credits_file.read_text(encoding='utf-8')) if credits_file.exists() else {}

    seen, all_cards = set(), []
    for path in PAGES:
        url = urljoin(BASE, path)
        print('Page:', url, flush=True)
        try:
            for c in parse_cards(get(url)):
                pid = c['url'].rsplit('/', 1)[-1]
                if pid in seen:
                    continue
                seen.add(pid)
                c['pid'] = pid
                c['category'] = label(c['url'].split('/')[2])
                all_cards.append(c)
        except Exception as exc:
            print('  failed:', exc, flush=True)
        time.sleep(0.4)
    print('Collected', len(all_cards), 'products', flush=True)

    by_cat = {}
    for c in all_cards:
        by_cat.setdefault(c['category'], []).append(c)
    picked, i = [], 0
    while len(picked) < TARGET and any(by_cat.values()):
        for cat in list(by_cat):
            if by_cat[cat] and len([p for p in picked if p['category'] == cat]) < PER_CATEGORY:
                picked.append(by_cat[cat].pop(0))
                if len(picked) >= TARGET:
                    break
        i += 1
        if i > TARGET * 4:
            break

    items, failures = [], []
    for c in picked:
        pid = c['pid']
        try:
            data = get(c['image'], binary=True)
            size = to_jpeg(data, ROOT / 'static' / 'lalitha' / f'{pid}.jpg')
            page = BASE + c['url']
            credits[f'lalitha:{pid}'] = {
                'shop': 'Sri Lalitha Jewellers',
                'title': c['name'],
                'source': page,
                'image': c['image'],
                'author': 'Sri Lalitha Jewellers (product photograph)',
                'license': 'Shop product image — publicly accessible, used for a non-commercial demo',
                'license_url': page,
                'size': f'{size[0]}x{size[1]}',
                'retrieved': date.today().isoformat(),
                'note': 'Live listing; price shown on the shop page may differ.',
            }
            items.append({
                'id': pid,
                'name': c['name'],
                'price': c['price'],
                'category': c['category'],
                'image': f'/static/lalitha/{pid}.jpg',
                'url': page,
            })
            credits_file.write_text(json.dumps(credits, indent=2, ensure_ascii=False), encoding='utf-8')
            print('Saved', pid, c['name'], flush=True)
        except Exception as exc:
            failures.append(pid)
            print('  failed', pid, exc, flush=True)
        time.sleep(0.3)

    (ROOT / 'lalitha.json').write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'Done: {len(items)} items, failed={failures}')


if __name__ == '__main__':
    main()
