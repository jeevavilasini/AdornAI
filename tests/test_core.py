import unittest,io
from PIL import Image
from app import palette,PRODUCTS
from engine import rank,sets,harmony
class Tests(unittest.TestCase):
 def test_palette(self):
  b=io.BytesIO();Image.new('RGB',(100,100),'green').save(b,format='PNG');self.assertEqual(palette(b.getvalue())[0]['hex'],'#008000')
 def test_harmony(self): self.assertGreater(harmony('#ff0000','#00ffff'),harmony('#ff0000','#8000ff'))
 def test_rank(self):
  p=dict(style='traditional',occasion='wedding',neckline='round',embellishment='heavy'); r=rank(PRODUCTS,[dict(hex='#008000',share=100)],p,3000);self.assertTrue(r);self.assertTrue(all(x['price']<=3000 and 0<=x['score']<=100 for x in r));self.assertEqual([x['score'] for x in r],sorted((x['score'] for x in r),reverse=True))
  self.assertTrue(all('Neckline' not in x['breakdown'] for x in r if x['category']!='necklace'))
 def test_outfit_variety(self):
  p=dict(style='modern',occasion='festive',neckline='unknown',embellishment='light')
  a=[x['id'] for x in rank(PRODUCTS,[dict(hex='#c0392b',share=60),dict(hex='#f1c40f',share=40)],p,100000)]
  b=[x['id'] for x in rank(PRODUCTS,[dict(hex='#1abc9c',share=60),dict(hex='#ecf0f1',share=40)],p,100000)]
  self.assertNotEqual(a[:10],b[:10])
 def test_sets(self):
  p=dict(style='traditional',occasion='wedding',neckline='round',embellishment='heavy'); r=rank(PRODUCTS,[dict(hex='#008000',share=100)],p,3000); s=sets(r,3000);self.assertTrue(s);self.assertLessEqual(s[0]['price'],3000)
