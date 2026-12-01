import re, html as H, time, gzip, urllib.request, urllib.parse
from html.parser import HTMLParser

class ProductImageParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.image=None
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="img" and "s-image" in attrs.get("class","").split():
            src=attrs.get("src") or attrs.get("data-src","")
            parsed=urllib.parse.urlparse(src)
            if parsed.scheme=="https" and parsed.hostname and (parsed.hostname.endswith(".media-amazon.com") or parsed.hostname.endswith(".ssl-images-amazon.com")):
                self.image=src


UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/124.0 Safari/537.36')
HEADERS = {
    'User-Agent': UA,
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
    'Accept-Language': 'en-IN,en;q=0.9',
    'Accept-Encoding': 'gzip, deflate',
    'Upgrade-Insecure-Requests': '1',
    'sec-ch-ua': '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"macOS"',
    'Sec-Fetch-Dest': 'document',
    'Sec-Fetch-Mode': 'navigate',
    'Sec-Fetch-Site': 'none',
    'Sec-Fetch-User': '?1',
}
CACHE = {}
TTL = 900


def parse(page, limit=8):
    out, seen = [], set()
    for b in re.split(r'(?=data-component-type="s-search-result")', page)[1:]:
        if 'Sponsored' in b[:1600]:
            continue
        m = re.search(r'<h2[^>]*>(.*?)</h2>', b, re.S)
        if not m:
            continue
        title = H.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip()
        if len(title) < 6:
            continue
        a = re.search(r'href="((?:https://www\.amazon\.in)?/[^"]*?\bdp/[A-Z0-9]{10}[^"]*)"', b)
        parser=ProductImageParser(); parser.feed(b); img=parser.image
        if not (a and img):
            continue
        href = a.group(1).split('?')[0]
        asin = re.search(r'/dp/([A-Z0-9]{10})', href)
        if not asin or asin.group(1) in seen:
            continue
        seen.add(asin.group(1))
        pr = re.search(r'<span class="a-price[^"]*"[^>]*>.*?<span class="a-offscreen">([^<]+)</span>', b, re.S)
        out.append({'title': title[:150], 'image': H.unescape(img),
                    'url': 'https://www.amazon.in/dp/' + asin.group(1),
                    'price': pr.group(1).strip() if pr else '', 'asin': asin.group(1)})
        if len(out) >= limit:
            break
    return out


def search(query, limit=8, budget=None):
    'Live Amazon.in listings for a query, cached for 15 minutes.'
    query = (query or '').strip()[:120]
    if not query:
        return []
    key = (query.lower(), budget)
    hit = CACHE.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1][:limit]
    params={'k': query}
    if budget is not None: params['rh']=f'p_36:0-{budget*100}'
    url = 'https://www.amazon.in/s?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            data = r.read()
            if r.headers.get('Content-Encoding') == 'gzip':
                data = gzip.decompress(data)
            page = data.decode('utf-8', 'ignore')
        items = parse(page, limit*3)
        if budget is not None:
            items=[it for it in items if it['price'] and float(re.sub(r'[^0-9.]','',it['price']) or 'inf')<=budget]
        items=items[:limit]
    except Exception:
        items = []
    if items:
        CACHE[key] = (time.time(), items)
    else:
        CACHE[key] = (time.time(), [])
    return items


def for_outfit(queries, per=5, total=10):
    'Fetch a few outfit-specific queries, dedup by ASIN, cap the list.'
    out, seen = [], set()
    for q in queries:
        for it in search(q, per):
            if it['asin'] in seen:
                continue
            seen.add(it['asin'])
            out.append(it)
            if len(out) >= total:
                return out
    return out
