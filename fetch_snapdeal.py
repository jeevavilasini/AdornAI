"""Fetch real jewellery product photos from Snapdeal's public search listings for AdornAI.

Collects product pages from keyword searches, downloads the published product photo,
records source/credit, and appends items to catalog.json. Images remain the property
of the shop and are used for this non-commercial demo only.
"""
import json, re, time, io, html
from pathlib import Path
from datetime import date
from urllib.request import Request, urlopen
from urllib.parse import quote
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
SEARCH = 'https://www.snapdeal.com/search?keyword={q}&sort={s}'
QUERIES = [
    'gold necklace', 'jhumka earrings', 'gold ring', 'gold bracelet', 'gold bangles',
    'pendant gold', 'temple necklace', 'choker necklace', 'silver earrings',
    'stud earrings', 'gold chain', 'wedding necklace', 'party wear earrings',
    'kada bracelet', 'diamond ring', 'mangalsutra', 'long haar', 'pearl necklace',
]
SORTS = ['Relevance', 'PriceLowToHigh', 'Rating']
TARGET = 130

GEMS = {
    'ruby': '#9c1f2e', 'emerald': '#1f7a4d', 'sapphire': '#1f4fa3', 'pearl': '#f3ecdc',
    'diamond': '#dff0f5', 'topaz': '#e0a030', 'amethyst': '#7b4fa0', 'turquoise': '#3ab5b0',
    'coral': '#e8613c', 'onyx': '#262626', 'kundan': '#e8dcc0', 'polki': '#e8dcc0',
    'tanzanite': '#5b4b8a', 'morganite': '#e8b4b8', 'cubic': '#e8e8e8', 'zircon': '#dfe8ee',
}


def get(url, limit=8_000_000):
    req = Request(url, headers={'User-Agent': UA, 'Accept': '*/*', 'Referer': 'https://www.snapdeal.com/'})
    with urlopen(req, timeout=30) as r:
        data = read_all(r, limit)
    return data


def read_all(r, limit):
    chunks, total = [], 0
    while True:
        c = r.read(65536)
        if not c:
            break
        total += len(c)
        if total > limit:
            raise ValueError('Response too large')
        chunks.append(c)
    return b''.join(chunks)


def search_tiles(query, sort):
    url = SEARCH.format(q=quote(query), s=sort)
    page = get(url).decode('utf-8', 'replace')
    out = []
    for block in page.split('product-tuple-listing')[1:]:
        m = re.search(r'id="(\d+)"', block[:200])
        u = re.search(r'href="(https://www\.snapdeal\.com/product/[^"]+)"', block)
        if not (m and u):
            continue
        out.append({'id': m.group(1), 'url': html.unescape(u.group(1))})
    return out


def pdp_info(url):
    page = get(url, 4_000_000).decode('utf-8', 'replace')
    title = re.search(r'property="og:title"\s+content="([^"]+)"', page)
    img = re.search(r'property="og:image"\s+content="([^"]+)"', page)
    price = re.search(r'"price"\s*:\s*"?([\d,]+)', page) or re.search(r'₹\s?([\d,]+)', page)
    if not (title and img):
        raise ValueError('Incomplete PDP')
    image = img.group(1)
    if image.startswith('https:/') and not image.startswith('https://'):
        image = 'https:/' + image[6:]
    elif image.startswith('http:/') and not image.startswith('http://'):
        image = 'http:/' + image[5:]
    image = image.replace('/large/', '/')
    if 'sharp=' not in image:
        image += ('&' if '?' in image else '?') + 'w=800&h=800&sharp=7'
    name = html.unescape(title.group(1)).strip()
    name = re.sub(r'\s*\|\s*Snapdeal.*$', '', name, flags=re.I)
    name = re.sub(r'\s{2,}', ' ', name)[:90]
    return name, image, int(price.group(1).replace(',', '')) if price else None


def classify(name):
    n = name.lower()
    if re.search(r'\bring(s)?\b|finger\s*r', n):
        return 'ring'
    if re.search(r'\bearring|\bjhumka|\bstud\b|\bhoop|\bdangler|\btops\b', n):
        return 'earrings'
    if re.search(r'\bbracelet|\bbangle|\bkada\b|\bclutch\b|\bchain\s*brace', n):
        return 'bracelet'
    if re.search(r'\bnecklace|\bhaar\b|\bchoker\b|\bmangalsutra\b|\bpendant|\bchain\b|\bset\b|\bmalai\b|\btan\-', n):
        return 'necklace'
    return None


def metal_of(n):
    if 'rose gold' in n or 'rose-gold' in n:
        return 'rose_gold'
    if 'silver' in n or 'platinum' in n or 'white gold' in n:
        return 'silver'
    if 'gold' in n or 'kundan' in n or 'polki' in n:
        return 'gold'
    return 'gold'


def gem_of(n):
    for g in GEMS:
        if g in n:
            return g
    return None


def style_of(n, category):
    if re.search(r'temple|kundan|traditional|antique|mangalsutra|ethnic|bridal|haar|polki|nakshi|nakash', n):
        return 'traditional'
    if re.search(r'stud|solitaire|daily|office|minimal|plain|simple|band\b', n):
        return 'minimal'
    return 'modern'


def occasions_of(n, style):
    occ = []
    if re.search(r'wedding|bridal|marriage|shaadi', n):
        occ.append('wedding')
    if re.search(r'party|celebrat|evening|cocktail', n):
        occ.append('party')
    if style == 'traditional':
        occ += ['festive', 'wedding']
    elif style == 'minimal':
        occ += ['office', 'casual']
    else:
        occ += ['festive', 'party']
    seen, out = set(), []
    for o in occ:
        if o not in seen:
            seen.add(o)
            out.append(o)
    return out


def necklines_of(n, category):
    if category != 'necklace':
        return []
    if re.search(r'choker|collar|close\s*neck', n):
        return ['high', 'round']
    if re.search(r'long|haar|mangalsutra|layered|rani\s*haar', n):
        return ['v_neck', 'round', 'square']
    return ['round', 'square', 'v_neck']


def weight_of(n, category):
    if category != 'necklace':
        return 'medium'
    if re.search(r'choker|temple|bridal|wedding|kundan|heavy|set\b|haar', n):
        return 'heavy'
    if re.search(r'pendant|chain|light|small', n):
        return 'light'
    return 'medium'


def to_jpeg(data, target):
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        bg = Image.new('RGB', im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert('RGB')
    im.thumbnail((900, 900))
    im.save(target, format='JPEG', quality=88)
    return im.size


def main():
    catalog = json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8'))
    have = {p['id'] for p in catalog}
    (ROOT / 'static' / 'products').mkdir(parents=True, exist_ok=True)
    credits_file = ROOT / 'photo_credits.json'
    credits = json.loads(credits_file.read_text(encoding='utf-8')) if credits_file.exists() else {}

    seen, queue = set(), []
    for q in QUERIES:
        for sort in SORTS:
            try:
                for t in search_tiles(q, sort):
                    if t['id'] not in seen and t['id'] not in have:
                        seen.add(t['id'])
                        queue.append(t)
            except Exception as exc:
                print('search failed', q, sort, exc, flush=True)
            time.sleep(0.15)
        if len(queue) >= TARGET * 2:
            break
    print('queue', len(queue), flush=True)

    added, failures = [], []
    for t in queue:
        if len(added) >= TARGET:
            break
        pid = 'SD' + t['id']
        try:
            name, image, price = pdp_info(t['url'])
            category = classify(name)
            if not category:
                continue
            data = get(image, 6_000_000)
            size = to_jpeg(data, ROOT / 'static' / 'products' / f'{pid}.jpg')
            style = style_of(name.lower(), category)
            gem = gem_of(name.lower())
            item = {
                'id': pid,
                'name': name,
                'category': category,
                'metal': metal_of(name.lower()),
                'style': style,
                'price': price if price and 99 <= price <= 200000 else 1299,
                'occasions': occasions_of(name.lower(), style),
                'necklines': necklines_of(name.lower(), category),
                'weight': weight_of(name.lower(), category),
                'design': 'gemstone' if gem else 'plain',
                'image': f'/static/products/{pid}.jpg',
            }
            if gem:
                item['gem'] = gem
            catalog.append(item)
            have.add(pid)
            added.append(pid)
            credits[pid] = {
                'shop': 'Snapdeal',
                'title': name,
                'source': t['url'],
                'image': image,
                'author': 'Seller listing photograph (Snapdeal)',
                'license': 'Shop product image — publicly accessible, used for a non-commercial demo',
                'license_url': t['url'],
                'size': f'{size[0]}x{size[1]}',
                'retrieved': date.today().isoformat(),
                'note': 'Live listing; price shown on the shop page may differ.',
            }
            credits_file.write_text(json.dumps(credits, indent=2, ensure_ascii=False), encoding='utf-8')
            (ROOT / 'catalog.json').write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding='utf-8')
            print('Saved', pid, name[:60], price, flush=True)
        except Exception as exc:
            failures.append(t['id'])
            print('  failed', t['id'], exc, flush=True)
        time.sleep(0.18)

    print(f'Done: added={len(added)} failed={len(failures)} total={len(catalog)}')


if __name__ == '__main__':
    main()
