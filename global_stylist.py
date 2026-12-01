"""Image-conditioned shopping briefs; no local catalogue or training-image dependency."""
import base64
import io
import json
import os
import urllib.parse
import urllib.request
from PIL import Image, ImageOps

CATEGORIES={'Necklace','Earrings','Ring','Bracelet'}
STORES=(('Amazon India','https://www.amazon.in/s?k={q}'),
        ('Etsy','https://www.etsy.com/search?q={q}'),
        ('GIVA','https://www.giva.co/search?q={q}'),
        ('CaratLane','https://www.caratlane.com/search/?q={q}'))

def store_links(query,budget):
    links=[{'name':name,'url':template.format(q=urllib.parse.quote_plus(query))} for name,template in STORES]
    links[0]['url']+='&'+urllib.parse.urlencode({'rh':f'p_36:0-{budget*100}'})
    return links

def validate_brief(raw,profile,budget):
    from engine import style_compatible
    result=[]; seen=set()
    entries=raw.get('suggestions',[]) if isinstance(raw,dict) else []
    if not isinstance(entries,list):return []
    for entry in entries[:12]:
        if not isinstance(entry,dict):continue
        category=entry.get('category');query=entry.get('query');reason=entry.get('reason')
        if category not in CATEGORIES or category in seen:continue
        if not isinstance(query,str) or not isinstance(reason,str):continue
        query=' '.join(query.split())[:140];reason=' '.join(reason.split())[:350]
        if len(query)<8 or not reason or '://' in query:continue
        if profile.get('style') in ('modern','minimal') and not style_compatible({'title':query},profile['style']):continue
        seen.add(category)
        links=store_links(query,budget)
        result.append(dict(category=category,query=query,reason=reason,url=links[0]['url'],stores=links,budget=budget,style=profile.get('style','unknown'),source='vision'))
    return result

def image_brief(data,profile,colors,budget):
    key=os.getenv('GEMINI_API_KEY')
    if not key:return [],'needs_configuration'
    model=os.getenv('GEMINI_MODEL','gemini-2.5-flash')
    try:
        im=ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert('RGB');im.thumbnail((1200,1200))
        buf=io.BytesIO();im.save(buf,format='JPEG')
        prompt=(
            'Act as a jewellery stylist. Examine the actual clothing in this image: garment silhouette, neckline, '
            'fabric, visible pattern, embellishment and colours. Ignore background, skin and existing jewellery. '
            'Respect the confirmed preferences below; unknown values are unspecified. Do not infer personal traits. Return a JSON object with '
            'suggestions: four objects with category (Necklace, Earrings, Ring, Bracelet), query, reason. '
            'Queries must describe suitable jewellery for shopping across stores, with concrete shape, material/finish '
            'and scale. Explain the connection to a visible garment detail; admit uncertainty when obscured. '
            'Do not invent product names, listings, URLs, availability, prices, brands or numerical match scores. '
            'Avoid traditional jewellery for modern/minimal preferences. Do not repeat a universal jewellery set. '
            'The total budget is INR '+str(budget)+'. Preferences: '+json.dumps(profile)+'. '
            'Sampled colours (may include background): '+json.dumps(colors))
        body={'contents':[{'parts':[{'text':prompt},{'inline_data':{'mime_type':'image/jpeg','data':base64.b64encode(buf.getvalue()).decode()}}]}],
              'generationConfig':{'responseMimeType':'application/json','temperature':.2}}
        req=urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/'+urllib.parse.quote(model,safe='')+':generateContent',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','x-goog-api-key':key})
        with urllib.request.urlopen(req,timeout=35) as response:raw=json.load(response)
        brief=json.loads(raw['candidates'][0]['content']['parts'][0]['text'])
        result=validate_brief(brief,profile,budget)
        return result,'vision' if result else 'unavailable'
    except Exception:
        return [],'unavailable'
