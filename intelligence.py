import re, math
from collections import Counter
from engine import rank, sets
COLORS={'maroon':'#800020','red':'#b52232','green':'#23784b','blue':'#254eaa','black':'#202020','white':'#eeeeee','pink':'#df80a0','purple':'#783e91','yellow':'#e7c83d','navy':'#18284e','beige':'#d5bd98'}
SYN={'western':'modern','jeans':'modern','denim':'modern','blazer':'modern','jumpsuit':'modern','saree':'traditional','sari':'traditional','bridal':'wedding','lightweight':'light','simple':'minimal','delicate':'light','jhumka':'earrings','jhumkas':'earrings','studs':'earrings','bangles':'bracelet','bangle':'bracelet','necklaces':'necklace','rings':'ring','pendant':'necklace','work':'office','heavy':'statement'}
def tokens(s):
    words=re.findall(r'[a-z]+',s.lower()); return words+[SYN[w] for w in words if w in SYN]
def vector(s): return Counter(tokens(s))
def cosine(a,b): return sum(v*b[k] for k,v in a.items())/(math.sqrt(sum(v*v for v in a.values())*sum(v*v for v in b.values())) or 1)
def description(p): return ' '.join(str(p[k]) for k in ('name','category','metal','style','design','weight','occasions','necklines'))
def search(products,query,budget=100000):
    q=vector(query); return sorted([dict(p,relevance=round(100*cosine(q,vector(description(p))))) for p in products if p['price']<=budget],key=lambda p:(-p['relevance'],p['price']))
def stylist(products,query,budget):
    words=tokens(query); pick=lambda opts,default:next((w for w in words if w in opts),default)
    m=re.search(r'(?:under|below|budget(?: of)?|within)\s*(?:₹|rs\.?\s*)?\s*([\d,]+)',query.lower())
    if m: budget=min(budget,int(m.group(1).replace(',','')))
    profile={'style':pick(['traditional','modern','minimal'],'unknown'),'occasion':pick(['wedding','festive','office','party','casual'],'casual'),'neckline': 'v_neck' if re.search(r'v[ -]neck',query.lower()) else pick(['round','square','high'],'unknown'),'embellishment':pick(['light','medium','heavy'],'unknown')}
    color=pick(COLORS,None); palette=[{'hex':COLORS[color],'share':100}] if color else []
    look=pick(['minimal','statement'],'balanced'); items=rank(products,palette,profile,budget,look)
    q=vector(query)
    for p in items:
        relevance=cosine(q,vector(description(p))); p['score']=round(.8*p['score']+20*relevance) if q else p['score']; p['breakdown']['Text relevance']=round(100*relevance)
    category=pick(['necklace','earrings','bracelet','ring'],None)
    metal=pick(['gold','silver'],None)
    if metal: items=[p for p in items if p['metal']==metal]
    items.sort(key=lambda p:-p['score']); selected=[p for p in items if not category or p['category']==category]
    return {'message':f"Curated {look} jewellery for a {profile['occasion']} occasion, within ₹{budget:,}. "+(f"Using {color} outfit tones. " if color else 'No outfit colour specified. ')+('Review the suggested pieces below.' if selected else 'No matching pieces found; try a wider budget or preference.'),'products':selected[:8],'sets':sets(items,budget),'profile':profile}
