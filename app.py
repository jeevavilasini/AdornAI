from pathlib import Path
import os, json, io, base64, urllib.request, urllib.parse
from PIL import Image, ImageOps
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from engine import rank, sets, diverse, complete_set, palette_metal, photo_accents, colour_direction, style_compatible
import amazon as amz
from global_stylist import image_brief, store_links
ROOT=Path(__file__).parent
app=FastAPI(title='AdornAI V5')
PRODUCTS=json.loads((ROOT/'catalog.json').read_text())
for p in PRODUCTS:
    for ext in ('jpg','png','webp'):
        photo=ROOT/'static'/'products'/f"{p['id']}.{ext}"
        if photo.is_file():
            p['image']='/static/products/'+photo.name
            try: p['visual_colors']=photo_accents(photo)
            except (OSError,ValueError): p['visual_colors']=[]
            break
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
@app.get('/')
def home(): return FileResponse(ROOT/'static/index.html')
@app.get('/api/catalog')
def catalog(): return PRODUCTS
@app.get('/api/config')
def config(): return {'vision':bool(os.getenv('GEMINI_API_KEY')),'note':'Gemini vision is on.' if os.getenv('GEMINI_API_KEY') else 'On-device colour analysis in use · set GEMINI_API_KEY for full AI vision.'}
def palette(data,focus="outfit"):
    im=ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert('RGB'); w,h=im.size
    boxes={'outfit':(.25,.4,.75,.92),'top':(.25,.38,.75,.65),'bottom':(.25,.65,.75,.95),'whole':(0,0,1,1)}
    box=boxes[focus]
    im=im.crop(tuple(int(n*d) for n,d in zip(box,(w,h,w,h)))) if min(w,h)>10 else im
    im.thumbnail((160,160)); q=im.quantize(colors=5); p=q.getpalette()
    return [{'hex':'#%02x%02x%02x'%tuple(p[i*3:i*3+3]),'share':round(n/(im.width*im.height)*100)} for n,i in sorted(q.getcolors(),reverse=True)]
async def read_image(image,focus="outfit"):
    data=await image.read(8*1024*1024+1)
    if len(data)>8*1024*1024: raise HTTPException(413,'Maximum image size is 8 MB')
    if focus not in ("outfit","top","bottom","whole"): raise HTTPException(422,"Invalid image focus")
    try: return data,palette(data,focus)
    except Exception: raise HTTPException(400,'Invalid image')
def vision(data):
    key=os.getenv('GEMINI_API_KEY'); model=os.getenv('GEMINI_MODEL','gemini-2.5-flash')
    if not key: return {},'Manual mode: no API key configured.'
    im=Image.open(io.BytesIO(data)).convert('RGB'); im.thumbnail((1000,1000)); buf=io.BytesIO(); im.save(buf,format='JPEG')
    prompt='Analyze garment only. Return JSON object with outfit_type (short string), style (traditional, modern, minimal, unknown), neckline (round, square, high, v_neck, unknown), embellishment (light, medium, heavy, unknown). Do not infer occasion or personal traits. Use unknown if unclear.'
    body={'contents':[{'parts':[{'text':prompt},{'inline_data':{'mime_type':'image/jpeg','data':base64.b64encode(buf.getvalue()).decode()}}]}],'generationConfig':{'responseMimeType':'application/json'}}
    try:
        req=urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/'+urllib.parse.quote(model,safe='')+':generateContent',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','x-goog-api-key':key})
        with urllib.request.urlopen(req,timeout=35) as r: raw=json.load(r)
        d=json.loads(raw['candidates'][0]['content']['parts'][0]['text']); out={}
        for k,vals in {'style':['traditional','modern','minimal','unknown'],'neckline':['round','square','high','v_neck','unknown'],'embellishment':['light','medium','heavy','unknown']}.items(): out[k]=d.get(k) if d.get(k) in vals else 'unknown'
        out['outfit_type']=str(d.get('outfit_type','unknown'))[:80]; return out,'AI analysis — verify detected attributes.'
    except Exception: return {},'Vision request failed; use manual attributes or check API configuration.'
def offline_profile(colors):
    'In-device outfit reading used when no AI key is configured or a vision call fails.'
    import colorsys
    if not colors: return {'style':'unknown','occasion':'casual','neckline':'unknown','embellishment':'unknown','outfit_type':'Unreadable outfit'}
    def hsv_of(hx):
        r,g,b=(int(hx[i:i+2],16)/255 for i in (1,3,5)); return colorsys.rgb_to_hsv(r,g,b)
    tot=sum(c['share'] for c in colors) or 1
    dom=colors[0]['hex']; h,s,v=hsv_of(dom)
    sat=sum(hsv_of(c['hex'])[1]*(c['share']/tot) for c in colors)
    vivid=sum(1 for c in colors if c['share']>=8 and hsv_of(c['hex'])[1]>=.35)
    hue=h*360
    if sat<.16: colour='Ivory' if v>.75 else ('Charcoal' if v<.3 else 'Neutral')
    elif hue<15 or hue>=340: colour='Crimson'
    elif hue<45: colour='Amber'
    elif hue<70: colour='Saffron'
    elif hue<160: colour='Emerald'
    elif hue<255: colour='Indigo'
    elif hue<290: colour='Violet'
    else: colour='Rose'
    style='unknown'
    occasion='casual'
    embellishment='unknown'
    return {'style':style,'occasion':occasion,'neckline':'unknown','embellishment':embellishment,'outfit_type':f'{colour} outfit'}

def analyse(data, colours):
    profile,status=vision(data)
    if not profile: return offline_profile(colours),status+' Colours cannot identify garment style. Choose Western / modern or Traditional to guide the matches.'
    profile.setdefault('occasion','casual')
    return profile,status

@app.post('/api/analyze')
async def analyze(image:UploadFile=File(...)):
    from starlette.concurrency import run_in_threadpool
    data,colors=await read_image(image); profile,status=await run_in_threadpool(analyse,data,colors)
    return {'palette':colors,'profile':profile,'status':status}
@app.post('/api/recommend')
async def recommend(image:UploadFile=File(...),style:str=Form('unknown'),occasion:str=Form('festive'),neckline:str=Form('unknown'),embellishment:str=Form('unknown'),budget:int=Form(5000),exclude:str=Form(''),focus:str=Form('outfit')):
    from starlette.concurrency import run_in_threadpool
    if budget<0 or style not in ['unknown','traditional','modern','minimal'] or occasion not in ['festive','wedding','casual','office','party'] or neckline not in ['unknown','round','square','high','v_neck'] or embellishment not in ['unknown','light','medium','heavy']: raise HTTPException(422,'Invalid preferences')
    data,colors=await read_image(image,focus); profile=dict(offline_profile(colors),style=style,occasion=occasion,neckline=neckline,embellishment=embellishment)
    items,looks=curate(colors,profile,budget,parse_exclusions(exclude))
    extra=await run_in_threadpool(style_extras,data,colors,profile,items,budget)
    return {'palette':colors,'products':items,'sets':looks,**extra}

def parse_exclusions(value):
    if len(value)>16000: raise HTTPException(422,'Too many excluded pieces')
    return set(value.split(',')) if value else set()

def curate(colors,profile,budget,excluded=None):
    ranked=rank([p for p in PRODUCTS if p['id'] not in (excluded or set())],colors,profile,budget)
    looks=complete_set(ranked,budget,profile)
    selected={p['id'] for look in looks for p in look['items']}
    for category in {p['category'] for p in ranked}:
        selected.update(p['id'] for p in [p for p in ranked if p['category']==category][:3])
    return [p for p in ranked if p['id'] in selected],looks

LALITHA=json.loads((ROOT/'lalitha.json').read_text(encoding='utf-8')) if (ROOT/'lalitha.json').exists() else []
WEBSITES=[
    {'name':'Lalitha Jewellers','template':'https://lalitha.co.in/search?q={q}','note':'Featured store'},
    {'name':'Bluestone','template':'https://www.bluestone.com/search?q={q}','note':'Fine jewellery'},
    {'name':'Malabar Gold','template':'https://www.malabargoldanddiamonds.com/search?q={q}','note':'Gold & diamonds'},
    {'name':'Tanishq','template':'https://www.tanishq.co.in/search?q={q}','note':'Tata gold'},
    {'name':'CaratLane','template':'https://www.caratlane.com/search/?q={q}','note':'Lightweight gold'},
    {'name':'GIVA','template':'https://www.giva.co/search?q={q}','note':'Silver & demi-fine'},
    {'name':'Amazon India','template':'https://www.amazon.in/s?k={q}','note':'Marketplace'},
    {'name':'Etsy','template':'https://www.etsy.com/search?q={q}','note':'Artisan pieces'},
]

def guess_metal(colors):
    return palette_metal(colors) or 'gold'

TRADITIONAL_HINTS=('antique','kundan','jhumka','haar','vaddanam','kada','nakash','polki','kaas','lion','temple')
MODERN_HINTS=('ring','bracelet','diamond','casting','watch','dollar','ladies','gents')
MINIMAL_HINTS=('chain','pendant','stud','bracelet','beeds')

def lalitha_rank(profile,metal):
    style=profile.get('style','unknown'); occasion=profile.get('occasion','festive')
    scored=[]
    for it in LALITHA:
        if not style_compatible(it,style): continue
        text=(it['name']+' '+it.get('category','')).lower(); s=0
        if metal and metal.split()[0] in text: s+=2
        if style=='traditional' and any(t in text for t in TRADITIONAL_HINTS): s+=3
        if style=='modern' and any(t in text for t in MODERN_HINTS): s+=2
        if style=='minimal' and any(t in text for t in MINIMAL_HINTS): s+=2
        if occasion=='wedding' and any(t in text for t in ('necklace','haar','polki','set','jhumka','vaddanam')): s+=3
        if occasion=='office' and any(t in text for t in ('chain','pendant','bracelet','watch')): s+=2
        scored.append((s,it))
    scored.sort(key=lambda x:(-x[0],x[1]['name']))
    top=[it for s,it in scored if s>0][:8]
    if not top: top=[it for it in LALITHA if style_compatible(it,style)][:8]
    return top

def visual_suggestions(profile,colors):
    metal=guess_metal(colors)
    style=profile.get('style') or 'modern'
    if style=='unknown': style='contemporary'
    occasion=profile.get('occasion') or 'festive'
    colour=(profile.get('outfit_type') or '').replace(' outfit','').strip()
    kws=[f'{metal} {style} jewellery',f'{metal} jewellery for {occasion}']
    if colour and colour.lower() not in ('unreadable','neutral','ivory','charcoal'):
        kws.append(f'{colour.lower()} {metal} jewellery')
    kws+= [f'{metal} necklace',f'{metal} earrings',f'{metal} ring',f'{metal} bracelet']
    seen=set(); keywords=[k for k in kws if not (k in seen or seen.add(k))]
    return keywords,lalitha_rank(profile,metal),WEBSITES

def _sat(hx):
    import colorsys
    r,g,b=(int(hx[i:i+2],16)/255 for i in (1,3,5))
    return colorsys.rgb_to_hsv(r,g,b)[1]

def palette_region(data,box):
    'Palette of a sub-region of the photo (neckline band, sides near the face).'
    try:
        im=ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert('RGB'); w,h=im.size
        im=im.crop((int(w*box[0]),int(h*box[1]),max(1,int(w*box[2])),max(1,int(h*box[3]))))
        if min(im.size)<12: return []
        im.thumbnail((160,160)); q=im.quantize(colors=5); p=q.getpalette()
        return [{'hex':'#%02x%02x%02x'%tuple(p[i*3:i*3+3]),'share':round(n/(im.width*im.height)*100)} for n,i in sorted(q.getcolors(),reverse=True)]
    except Exception: return []

CHAIN_HINTS=('chain','haar','necklace','pendant','beeds','mopu','tali','kaas','haram')
EARRING_HINTS=('jhumka','earring','earings','stud','hoop')

def lalitha_by_category(items,hints,limit=6):
    out=[]; seen=set()
    for i in items:
        k=i['name'].lower()[:26]
        if any(t in (i['name']+' '+i.get('category','')).lower() for t in hints) and k not in seen:
            seen.add(k); out.append(i)
        if len(out)>=limit: break
    return out

def analyse_regions(data,colors,profile,items):
    'Read neckline + side regions to decide metal, chain length and category picks.'
    neck=palette_region(data,(.28,.10,.72,.50)) or colors
    side=(palette_region(data,(0,.03,.24,.45)) or [])+(palette_region(data,(.76,.03,1,.45)) or [])
    metal=guess_metal(colors)
    garment=sum(c['share'] for c in neck if _sat(c['hex'])>=.3)
    high_neck=garment>=65
    colour=(profile.get('outfit_type') or '').replace(' outfit','').strip()
    length='short chains and chokers' if high_neck else 'pendants and long chains'
    length='long pendants or layered chains' if profile.get('neckline')=='high' else 'short pendants or chokers' if profile.get('neckline') in ('v_neck','square') else 'short or layered chains (neckline unclear)'
    explain=f'Try {metal} as one palette option, silver for contrast, pearls for softness, or coloured stones for an accent. Explore {length}.'
    picks={'chains':[p for p in items if p['category']=='necklace'][:6],
           'earrings':[p for p in items if p['category']=='earrings'][:6]}
    matched_lalitha=lalitha_rank(profile,metal)
    lal={'chains':lalitha_by_category(matched_lalitha,CHAIN_HINTS),
         'earrings':lalitha_by_category(matched_lalitha,EARRING_HINTS)}
    style = 'traditional' if profile.get('style') == 'traditional' else 'minimal' if profile.get('style') == 'minimal' else 'modern'
    focused=[f'{metal} {style} pendant chain', f'silver {style} layered necklace',
             f'rose gold {style} pendant chain', f'pearl {style} necklace',
             f'oxidised silver {"jhumka" if style=="traditional" else "hoop"} earrings',
             f'colourful gemstone {style} earrings', f'silver {style} bangles',
             f'rose gold {style} ring', f'beaded {style} bracelet']
    return explain,picks,lal,focused,metal,length

def _rupee(n): return f'₹{int(n):,}'

def offline_advice(profile,colours,items,metal,length,amazon_items):
    'Stylist note in plain words, written on device when no AI key is set.'
    colour=(profile.get('outfit_type') or '').replace(' outfit','').strip()
    style=profile.get('style') or 'unknown'; occasion=profile.get('occasion') or 'festive'
    look=f'{style} look' if style!='unknown' else 'contemporary look'
    s1=f'For your {colour.lower() or "outfit"} palette, start with {metal} jewellery.'
    s2=(f'Keep pieces light to balance the outfit’s detail; try small studs and {length}.'
        if profile.get('embellishment')=='heavy' else
        f'Explore {length} with '+('jhumkas for a traditional finish.' if style=='traditional' else 'drop earrings for a coordinated finish.'))
    pick_names=[]
    for category in ('necklace','earrings'):
        pick=next((p for p in items if p['category']==category),None)
        if pick: pick_names.append(pick)
    s3='Start with '+' and '.join(f"{p['name']} ({_rupee(p['price'])})" for p in pick_names)+'.' if pick_names else 'No catalogue pieces fit this budget; adjust it to see more options.'
    if amazon_items:
        a=amazon_items[0]; price=f" ({a['price']})" if a.get('price') else ''
        s3=(s3+' ' if s3 else '')+f"Retrieved Amazon listing: {a['title']}{price} completes the same look."
    elif not s3:
        s3='Your matching pieces are listed below.'
    return f'{s1} {s2} {s3}'

def gemini_advice(profile,colours,items,metal,length,amazon_items):
    'Ask Gemini to write the stylist note in words; returns None without a key or on failure.'
    key=os.getenv('GEMINI_API_KEY')
    if not key: return None
    model=os.getenv('GEMINI_MODEL','gemini-2.5-flash')
    top=', '.join(f"{p['name']} ({_rupee(p['price'])})" for p in items[:3]) or 'the catalogue matches'
    amz=', '.join(a['title'] for a in amazon_items[:3])
    prompt=('You are a personal jewellery stylist talking to one client. '
            f'Outfit analysis: {json.dumps(profile)}. '
            f'Palette: {", ".join(c["hex"] for c in colours[:5])}. '
            f'One possible metal: {metal}; do not restrict suggestions to it. Include silver, pearl or gemstone alternatives with distinct reasons. Possible chain length: {length}. '
            f'Top matches in the app: {top}. Available on Amazon: {amz or "not fetched"}. '
            'Write 2-3 short sentences in warm, concrete words saying which jewellery matches this outfit and why, '
            'naming one or two pieces. Plain text only, no markdown, no greeting, maximum 60 words.')
    body={'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'temperature':0.7}}
    try:
        req=urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/'+urllib.parse.quote(model,safe='')+':generateContent',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','x-goog-api-key':key})
        with urllib.request.urlopen(req,timeout=25) as r: raw=json.load(r)
        text=(raw['candidates'][0]['content']['parts'][0]['text'] or '').strip()
        return text[:600] or None
    except Exception: return None

def shopping_suggestions(profile, colors, budget=5000):
    metal=guess_metal(colors)
    traditional=profile.get('style')=='traditional'
    light=profile.get('embellishment')=='heavy' or profile.get('style')=='minimal' or profile.get('occasion')=='office'
    accent,colour=colour_direction(colors)
    accent_term={'diamond':'clear crystal','ruby':'red stone','emerald':'green stone','topaz':'amber stone','amethyst':'purple stone','onyx':'black stone'}.get(accent,accent)
    finish=metal+' plated' if budget<10000 else metal+' tone'
    necklace='long pendant necklace' if profile.get('neckline')=='high' else 'delicate pendant necklace' if light else 'kundan necklace' if traditional else 'layered necklace'
    earrings='small stud earrings' if light else 'jhumka earrings' if traditional else 'drop earrings'
    specs=[('Necklace',necklace,'A longer pendant balances a high neckline.' if profile.get('neckline')=='high' else 'A light focal point keeps detailed outfits balanced.' if light else 'Adds a focal point around your neckline.'),
           ('Earrings',earrings,'Small earrings leave room for the detail in your outfit.' if light else 'Frames the face and echoes your chosen style.'),
           ('Ring','adjustable ring','A single ring adds detail without competing with your outfit.'),
           ('Bracelet','slim bracelet' if light else 'bangle bracelet','Repeat the metal finish to bring the look together.')]
    out=[]
    for category,shape,reason in specs:
        query=f'{finish} {accent_term} {shape} women'+(' contemporary' if not traditional else '')
        params={'k':query,'rh':f'p_36:0-{budget*100}'}
        out.append(dict(category=category,query=query,url='https://www.amazon.in/s?'+urllib.parse.urlencode(params),reason=f'{reason} Try {accent_term} accents with {metal} for the {colour} palette.',budget=budget,style=profile.get('style','unknown')))
    return out

def styling_summary(profile,colors):
    metal=guess_metal(colors)
    quiet=profile.get('embellishment')=='heavy' or profile.get('occasion')=='office' or profile.get('style')=='minimal'
    return [
        {'label':'Style direction','text':{'modern':'Contemporary pendants, hoops, studs and simple rings.','traditional':'Traditional details with a coordinated finish.','minimal':'Lightweight pieces with restrained detail.'}.get(profile.get('style'),'Contemporary options until you confirm an outfit style.')},
        {'label':'Visual balance','text':'Keep the jewellery light; let the outfit lead.' if quiet else 'Choose one focal piece and keep the supporting pieces quieter.'},
        {'label':'Neckline','text':{'high':'Try a long pendant; avoid a short collar competing with the neckline.','v_neck':'A pendant can follow the V-shaped opening.','round':'Try a rounded necklace that sits neatly above or below the opening.','square':'Choose a necklace that stays within the neckline opening.'}.get(profile.get('neckline'),'Choose your neckline below to refine necklace length and shape.')},
        {'label':'Palette & budget','text':f'{metal.capitalize()} is a suggested finish, not a requirement. Store searches use your budget as a guide; verify individual prices and the combined total.'}
    ]

def style_extras(data,colors,profile,items,budget=5000):
    'Shared payload: region reading, live Amazon picks and the stylist note in words.'
    explain,picks,lal,focused,metal,length=analyse_regions(data,colors,profile,items)
    keywords,lalitha,websites=visual_suggestions(profile,colors)
    shopping,analysis_mode=image_brief(data,profile,colors,budget)
    if not shopping:
        shopping=shopping_suggestions(profile,colors,budget)
        for suggestion in shopping:
            suggestion['source']='preferences_and_palette'
            suggestion['stores']=store_links(suggestion['query'],budget)
    focused=[x['query'] for x in shopping]
    try:
        amazon_items=amz.for_outfit([focused[0],focused[1]]) if os.getenv('AMAZON_LIVE_LOOKUP') == '1' else []
    except Exception:
        amazon_items=[]
    amazon_items=[p for p in amazon_items if style_compatible(p,profile.get('style','unknown'))]
    advice=('Image-based styling ideas for this outfit. Search the stores below; these are search briefs, not verified product matches.' if analysis_mode=='vision' else
            'Full outfit recognition is not active. These search ideas use your selected preferences and sampled colours, not a learned understanding of this garment.')
    return {'explain':explain,'picks':picks,'lalitha_picks':lal,'metal':metal,'length':length,
            'keywords':focused+[k for k in keywords if k not in focused],
            'lalitha':lalitha,'websites':websites,'amazon':amazon_items,'advice':advice,
            'shopping':shopping,'analysis_mode':analysis_mode,'recommendation_scope':'online_search','profile':profile,'styling_summary':styling_summary(profile,colors)}

@app.get('/api/lalitha')
def lalitha_collection(): return LALITHA

@app.get('/api/amazon')
def amazon_search(q:str='',limit:int=8,budget:int=5000,style:str='unknown'):
    'Live Amazon.in listings for a keyword chip or free-text query.'
    if budget<0 or budget>10000000: raise HTTPException(422,'Invalid budget')
    if style not in ('unknown','modern','traditional','minimal'): raise HTTPException(422,'Invalid style')
    return [p for p in amz.search(q,min(max(limit,1),12),budget=budget) if style_compatible(p,style)]

@app.post('/api/style-image')
async def style_image(image:UploadFile=File(...),budget:int=Form(5000),style:str=Form('unknown'),occasion:str=Form('casual'),neckline:str=Form('unknown'),embellishment:str=Form('unknown'),exclude:str=Form(''),focus:str=Form('outfit')):
    'One call: read the uploaded outfit, decide the profile, return matching jewellery.'
    from starlette.concurrency import run_in_threadpool
    if budget<0 or budget>10000000: raise HTTPException(422,'Invalid budget')
    if style not in ('unknown','modern','traditional','minimal'): raise HTTPException(422,'Invalid style')
    data,colors=await read_image(image,focus)
    profile,status=await run_in_threadpool(analyse,data,colors)
    choices={'occasion':(occasion,('casual','office','party','wedding','festive')),'neckline':(neckline,('unknown','round','square','high','v_neck')),'embellishment':(embellishment,('unknown','light','medium','heavy'))}
    for key,(value,allowed) in choices.items():
        if value not in allowed: raise HTTPException(422,'Invalid '+key)
        if value!='unknown': profile[key]=value
    if style!='unknown': profile['style']=style
    items,looks=await run_in_threadpool(curate,colors,profile,budget,parse_exclusions(exclude))
    extra=await run_in_threadpool(style_extras,data,colors,profile,items,budget)
    return {'palette':colors,'profile':profile,'status':status,'products':items,'sets':looks,'budget':budget,**extra}

# V5 local single-user persistence and text styling
import sqlite3
from pydantic import BaseModel, Field
from intelligence import search, stylist
DB=ROOT/'adorn.sqlite3'
def connect():
    db=sqlite3.connect(DB); db.execute('CREATE TABLE IF NOT EXISTS favourites (id TEXT PRIMARY KEY)'); db.execute('CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, query TEXT, budget INTEGER, created TEXT DEFAULT CURRENT_TIMESTAMP)'); return db
class Query(BaseModel):
    query:str=Field(min_length=1,max_length=500)
    budget:int=Field(default=5000,ge=0,le=10000000)
@app.get('/api/search')
def text_search(q:str='',budget:int=100000): return search(PRODUCTS,q[:500],budget)
@app.post('/api/stylist')
def text_stylist(q:Query):
    result=stylist(PRODUCTS,q.query,q.budget)
    with connect() as db: db.execute('INSERT INTO history(query,budget) VALUES (?,?)',(q.query,q.budget))
    return result
@app.get('/api/history')
def history():
    with connect() as db: return [dict(query=q,budget=b,created=t) for q,b,t in db.execute('SELECT query,budget,created FROM history ORDER BY id DESC LIMIT 20')]
@app.get('/api/favourites')
def favourites():
    with connect() as db: return [r[0] for r in db.execute('SELECT id FROM favourites')]
@app.put('/api/favourites/{pid}')
def favourite(pid:str):
    if pid not in {p['id'] for p in PRODUCTS}: raise HTTPException(404,'Unknown product')
    with connect() as db: db.execute('INSERT OR IGNORE INTO favourites VALUES (?)',(pid,))
    return {'ok':True}
@app.delete('/api/favourites/{pid}')
def unfavourite(pid:str):
    with connect() as db: db.execute('DELETE FROM favourites WHERE id=?',(pid,))
    return {'ok':True}
@app.get('/api/credits')
def credits():
    f=ROOT/'photo_credits.json'; return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}
