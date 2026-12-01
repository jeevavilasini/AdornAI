"""Download illustrative, openly licensed jewellery photos for AdornAI V5."""
import argparse, json, re, time, io, html
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urlparse
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
API = 'https://commons.wikimedia.org/w/api.php'

def fetch(url, limit=20_000_000):
    if urlparse(url).hostname not in ('commons.wikimedia.org','upload.wikimedia.org'):
        raise ValueError('Unexpected image host')
    with urlopen(Request(url, headers={'User-Agent':'AdornAI-StudentPortfolio/1.0 (educational jewellery image importer)'}), timeout=30) as r:
        data = r.read(limit+1)
    if len(data)>limit: raise ValueError('Response too large')
    return data

def clean(s):
    return html.unescape(re.sub('<[^>]+>', '', s or '')).strip()

def candidates(query):
    params=dict(action='query',format='json',generator='search',gsrsearch=query,gsrnamespace=6,gsrlimit=8,prop='imageinfo',iiprop='url|mime|extmetadata',iiurlwidth=960,iiextmetadatafilter='LicenseShortName|LicenseUrl|Artist|Credit')
    data=json.loads(fetch(API+'?'+urlencode(params)))
    if 'error' in data: raise RuntimeError(data['error'])
    for p in sorted(data.get('query',{}).get('pages',{}).values(),key=lambda p:p.get('index',999)):
        i=p.get('imageinfo',[{}])[0]; m=i.get('extmetadata',{})
        val=lambda k: clean(m.get(k,{}).get('value',''))
        license=val('LicenseShortName'); link=val('LicenseUrl'); author=val('Artist')
        if i.get('mime') not in ('image/jpeg','image/png','image/webp'): continue
        if not re.match(r'^(CC BY(?:-SA)? [1-4]\.\d|CC0|Public domain)',license,re.I): continue
        if not link or (license.upper().startswith('CC BY') and not author): continue
        yield dict(title=p['title'],url=i.get('thumburl',i.get('url')),source=i.get('descriptionurl'),license=license,license_url=link,author=author,credit=val('Credit'),query=query)

def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--limit',type=int); args=parser.parse_args()
    catalog=ROOT/'catalog.json'; products=json.loads(catalog.read_text(encoding='utf-8')); photos=ROOT/'photos'; photos.mkdir(exist_ok=True)
    static=ROOT/'static'/'products'; static.mkdir(parents=True,exist_ok=True)
    manifest=ROOT/'photo_credits.json'; credits=json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
    used={v['source'] for v in credits.values()}; count=0; failures=[]
    for p in products[:args.limit]:
        pid=p['id']; target=photos/f'{pid}.jpg'
        if target.exists(): print('Already exists:',pid); continue
        print('Searching:',pid,p['name'],flush=True)
        try:
            found=False
            for query in dict.fromkeys([p['name']+' jewellery',p['name'],p['metal']+' '+p['category']]):
                time.sleep(1)
                for c in candidates(query):
                    if c['source'] in used: continue
                    try:
                        with Image.open(io.BytesIO(fetch(c['url']))) as im:
                            im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((960,960)); im.save(target,quality=90)
                        (static/target.name).write_bytes(target.read_bytes()); p['image']='/static/products/'+target.name
                        c['note']='Illustrative photo; not an exact catalogue product. Resized and converted to JPEG.'
                        credits[pid]=c; used.add(c['source']); count+=1; found=True
                        manifest.write_text(json.dumps(credits,indent=2,ensure_ascii=False),encoding='utf-8')
                        catalog.write_text(json.dumps(products,indent=2,ensure_ascii=False),encoding='utf-8')
                        print('Saved:',target.name,flush=True); break
                    except Exception as exc: print('Image skipped:',exc)
                if found: break
            if not found: failures.append(pid); print('No suitable licensed result')
        except Exception as exc: failures.append(pid); print('Download failed:',exc)
    print(f'New photos: {count}; missing/failed: {len(failures)} {failures}')
    print('Review photos and photo_credits.json before publishing. Display credits and license links in your public app.')

if __name__=='__main__': main()
