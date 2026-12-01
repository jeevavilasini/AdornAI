import unittest,json
from pathlib import Path
from intelligence import stylist,search
P=json.loads((Path(__file__).resolve().parents[1]/'catalog.json').read_text())
class V5(unittest.TestCase):
 def test_budget(self):
    r=stylist(P,'maroon saree wedding gold under 3000',5000)
    self.assertTrue(r['products']); self.assertTrue(all(p['price']<=3000 and p['metal']=='gold' for p in r['products'])); self.assertTrue(all(s['price']<=3000 for s in r['sets']))
 def test_search(self): self.assertIn('pearl',search(P,'pearl pendant')[0]['name'].lower())
 def test_empty(self): self.assertEqual(stylist(P,'gold under 0',5000)['products'],[])
