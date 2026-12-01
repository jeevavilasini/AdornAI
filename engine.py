import colorsys, math, itertools, zlib, re

GEMS = {
    'ruby': '#9c1f2e', 'emerald': '#1f7a4d', 'sapphire': '#1f4fa3', 'pearl': '#f3ecdc',
    'diamond': '#dff0f5', 'topaz': '#e0a030', 'amethyst': '#7b4fa0', 'turquoise': '#3ab5b0',
    'coral': '#e8613c', 'onyx': '#262626', 'kundan': '#e8dcc0', 'polki': '#e8dcc0',
    'tanzanite': '#5b4b8a', 'morganite': '#e8b4b8', 'cubic': '#e8e8e8', 'zircon': '#dfe8ee',
}
METAL_HEX = {'gold': '#d4af37', 'silver': '#c0c0c0', 'rose_gold': '#b76e79'}

def hsv(h): return colorsys.rgb_to_hsv(*(int(h[i:i+2],16)/255 for i in (1,3,5)))

def harmony(a,b):
    h,s,v=hsv(a); j,t,w=hsv(b)
    if min(s,t)<.18: return .88
    d=min(abs(h-j),1-abs(h-j))*360
    return max(.35, math.exp(-(d/35)**2), .95*math.exp(-((d-180)/40)**2), .85*math.exp(-((d-30)/25)**2))

def palette_metal(palette):
    'Dominant saturated hue of the outfit decides which metal tone flatters it.'
    best, weight = None, -1.0
    for c in palette:
        r,g,b=(int(c['hex'][i:i+2],16)/255 for i in (1,3,5))
        h,s,v=colorsys.rgb_to_hsv(r,g,b)
        w=c.get('share',1)*(s if s>=.15 else 0)
        if w>weight: weight, best = w, (h*360,s,v)
    if best is None: return None
    hue,s,v=best
    if s<.2: return 'silver'
    if 20<=hue<=58: return 'gold'
    if 160<=hue<=265: return 'silver'
    if hue>=330 or hue<18: return 'rose gold' if (v>.6 and s<.7) else 'gold'
    return 'gold'

def accent_of(p):
    'Gemstone colour when the piece has one, otherwise its metal tone.'
    return GEMS.get((p.get('gem') or '').lower()) or next((hx for gem,hx in GEMS.items() if gem in p.get('name','').lower()),None) or METAL_HEX.get(p['metal'], METAL_HEX['gold'])

def colour_direction(palette):
    """A repeatable styling accent derived from the image, not an upload shuffle."""
    if not palette: return 'pearl', 'neutral'
    c=max(palette,key=lambda c:c.get('share',1)*max(.15,hsv(c['hex'])[1]))
    h,s,v=hsv(c['hex']); hue=h*360
    if s<.18:
        return ('diamond','dark') if v<.3 else ('onyx','light') if v>.75 else ('pearl','neutral')
    for upper,gem,label in [(20,'emerald','red'),(45,'turquoise','orange'),(70,'amethyst','yellow'),(165,'ruby','green'),(200,'coral','teal'),(260,'topaz','blue'),(295,'pearl','purple'),(345,'emerald','pink'),(361,'emerald','red')]:
        if hue<upper:return gem,label


def photo_accents(path):
    """Estimate visible product colours, excluding pale backgrounds and dark shadows."""
    from PIL import Image
    with Image.open(path) as im:
        im=im.convert('RGB'); im.thumbnail((64,64))
        groups={}
        for rgb in im.getdata():
            h,s,v=colorsys.rgb_to_hsv(*(x/255 for x in rgb))
            if s<.22 or v<.18: continue
            key=int(h*18)
            groups.setdefault(key,[]).append(rgb)
        total=sum(map(len,groups.values()))
        if total<20:return []
        result=[]
        for pixels in sorted(groups.values(),key=len,reverse=True)[:3]:
            rgb=tuple(round(sum(p[i] for p in pixels)/len(pixels)) for i in range(3))
            result.append({'hex':'#%02x%02x%02x'%rgb,'share':len(pixels)/total})
        return result

TRADITIONAL_PATTERN=re.compile(r'\b(jhumk\w*|kundan|temple|polki|antique|haar|haram|kaas|nakash|vaddanam|mangalsutra|bridal|heritage|chandbali\w*|ethnic|traditional|meenakari|necklace set)\b',re.I)

def traditional_piece(product):
    return product.get('style')=='traditional' or bool(TRADITIONAL_PATTERN.search(' '.join(str(product.get(k,'')) for k in ('name','title','design'))))

def style_compatible(product, style):
    # Unknown garment style should not silently opt into traditional statement jewellery.
    return style=='traditional' or not traditional_piece(product)

def styling_fit(product, profile):
    """Apply garment context before colour preference; return reasons users can review."""
    text=(product.get('name','')+' '+product.get('design','')).lower()
    category=product.get('category')
    weight=product.get('weight','medium')
    quiet=profile.get('embellishment')=='heavy' or profile.get('occasion')=='office' or profile.get('style')=='minimal'
    balance=(1 if weight=='light' else .55 if weight=='medium' else .15) if quiet else (1 if weight=='medium' else .85)
    reasons=[]
    if quiet and weight=='light':
        reasons.append('Lightweight detail keeps an office or minimal look restrained.' if profile.get('embellishment')!='heavy' else 'Lightweight detail balances a heavily embellished outfit.')
    neck=1.0
    if category=='necklace' and profile.get('neckline')!='unknown':
        neckline=profile['neckline']
        if neckline=='high':
            neck=.1 if any(t in text for t in ('choker','collar','short')) else 1 if any(t in text for t in ('long','pendant','layer')) else .55
            if neck==1: reasons.append('A pendant or longer line complements a high neckline.')
        elif neckline=='v_neck':
            neck=1 if 'pendant' in text else .7 if neckline in product.get('necklines',[]) else .4
            if neck==1: reasons.append('The pendant follows the line of a V neckline.')
        else:
            neck=1 if neckline in product.get('necklines',[]) else .4
            if neck==1: reasons.append('The catalogue lists this necklace for your selected neckline.')
    if profile.get('occasion') in product.get('occasions',[]): reasons.append('Suited to your selected '+profile['occasion']+' occasion.')
    if profile.get('style') in ('modern','minimal') and not traditional_piece(product): reasons.append('A contemporary option without traditional statement details.')
    return balance,neck,reasons

def outfit_colour_fit(outfit, accessory):
    h,s,v=hsv(outfit); j,t,w=hsv(accessory)
    distance=min(abs(h-j),1-abs(h-j))*2
    # Unlike the old neutral=.88 rule, retain shade and saturation differences.
    tonal=math.exp(-2.5*(distance*min(s,t)+.5*abs(s-t)+.7*abs(v-w)))
    return .75*tonal+.25*harmony(outfit,accessory)

def rank(products,palette,profile,budget,look='balanced'):
    result=[]
    pm=palette_metal(palette)
    salt=str(zlib.crc32(''.join(c['hex'] for c in palette).encode()) if palette else 0)
    for p in products:
        if p['price']>budget or not style_compatible(p,profile.get('style','unknown')): continue
        color=sum(outfit_colour_fit(x['hex'],accent_of(p))*x['share'] for x in palette)/max(1,sum(x['share'] for x in palette))
        if p.get('visual_colors') and palette:
            color=sum(outfit_colour_fit(x['hex'],c['hex'])*x['share']*c['share'] for x in palette for c in p['visual_colors'])/max(1,sum(x['share'] for x in palette))/max(.01,sum(c['share'] for c in p['visual_colors']))
        if not palette: color=.75
        norm='rose gold' if p['metal']=='rose_gold' else p['metal']
        metal=1.0 if (pm is None or norm==pm) else .55
        style=1 if p['style']==profile['style'] else .65 if profile['style']=='unknown' else .45
        occasion=1 if profile['occasion'] in p['occasions'] else .45
        neck=1 if profile['neckline'] in p['necklines'] else .4
        target={'minimal':'light','statement':'heavy'}.get(look,'light' if profile['embellishment']=='heavy' else 'medium')
        balance,neck,styling_reasons=styling_fit(p,profile)
        if look!='balanced': balance=1 if p['weight']==target else .4
        outfit_value=sum(hsv(c['hex'])[2]*c['share'] for c in palette)/max(1,sum(c['share'] for c in palette)) if palette else .5
        accents=p.get('visual_colors') or [{'hex':accent_of(p),'share':1}]
        product_value=sum(hsv(c['hex'])[2]*c['share'] for c in accents)/max(.01,sum(c['share'] for c in accents))
        contrast=min(1,.35+abs(outfit_value-product_value))
        parts={'Light contrast':(contrast,10),'Colour harmony':(color,55),'Metal match':(metal,10),'Style':(style,20),'Occasion':(occasion,15),'Visual balance':(balance,25)}
        if p['category']=='necklace' and profile['neckline']!='unknown': parts['Neckline']=(neck,35)
        score=round(100*sum(v*w for v,w in parts.values())/sum(w for v,w in parts.values()))
        reasons=[f"{k}: {round(v*100)}/100" for k,(v,w) in parts.items()]
        result.append(dict(p,styling_reasons=styling_reasons,score=score,breakdown={k:round(v*100) for k,(v,w) in parts.items()},reason=' · '.join(reasons)))
    # near-identical listings sink so one seller's duplicate does not fill the top
    seen=set()
    for x in result:
        key=(x['name'].lower()[:26],x['category'])
        if key in seen: x['score']=max(0,x['score']-25)
        seen.add(key)
    # equal scores order differently per outfit, so each upload surfaces a fresh mix
    def tie(x): return zlib.crc32((salt+x['id']).encode())
    return sorted(result,key=lambda x:(-x['score'],tie(x),x['price'],x['id']))

def sets(items,budget):
    groups=[[None]+[p for p in items if p['category']==c][:6] for c in ('necklace','earrings','bracelet','ring')]
    candidates=[]
    for combo in itertools.product(*groups):
        ps=[p for p in combo if p]; price=sum(p['price'] for p in ps)
        if len(ps)<2 or price>budget: continue
        pairs=list(itertools.combinations(ps,2)); pair=sum(.65*(a['metal']==b['metal'])+.35*(a['style']==b['style']) for a,b in pairs)/len(pairs)
        score=round(.75*sum(p['score'] for p in ps)/len(ps)+25*pair)
        candidates.append(dict(items=ps,price=price,score=score))
    return sorted(candidates,key=lambda x:(-x['score'],-len(x['items']),x['price']))[:1]


def diverse(items):
    """Mix available metals within each category, preserving scores and budget filtering."""
    remaining=list(items); result=[]; counts={}
    while remaining:
        def priority(p):
            key=(p['category'],p['metal'])
            return p['score']-18*counts.get(key,0)
        best=max(remaining,key=priority)
        remaining.remove(best); result.append(best)
        key=(best['category'],best['metal'])
        counts[key]=counts.get(key,0)+1
    return result


def complete_set(items, budget, profile=None):
    """Best complete three-piece combination within the total budget."""
    groups=[[p for p in items if p['category']==c] for c in ('necklace','earrings','ring')]
    best=None
    for combo in itertools.product(*groups):
        price=sum(p['price'] for p in combo)
        if price>budget: continue
        pairs=list(itertools.combinations(combo,2))
        cohesion=sum(.65*(a['metal']==b['metal'])+.35*(a['style']==b['style']) for a,b in pairs)/len(pairs)
        focal_count=sum(p.get('weight')=='heavy' for p in combo)
        quiet=profile and (profile.get('embellishment')=='heavy' or profile.get('occasion')=='office' or profile.get('style')=='minimal')
        penalty=max(0,focal_count-(0 if quiet else 1))*12
        score=.95*sum(p['score'] for p in combo)/3+5*cohesion-penalty
        key=(score,-price)
        if best is None or key>best[0]:
            best=(key,dict(items=list(combo),price=price,score=round(score),look='Most compatible set'))
    return [best[1]] if best else []
