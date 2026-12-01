import unittest
from pathlib import Path
from app import palette,offline_profile,curate,ROOT
from engine import traditional_piece

@unittest.skipUnless(all((ROOT/"inputs"/name).is_file() for name in ("modelw.jpg", "Minimalist Everyday Street Style _ Shop the Neutral Summer Outfit.jpeg")), "Optional local outfit photos are not distributed with the repository")
class RecommendationProcessTests(unittest.TestCase):
    def result(self,path,excluded=None,focus='outfit'):
        colors=palette(path.read_bytes(),focus)
        profile=dict(offline_profile(colors),style='modern')
        return curate(colors,profile,5000,excluded)

    def test_real_outfits_no_longer_share_the_same_default_trio(self):
        casual=ROOT/'inputs'/'Minimalist Everyday Street Style _ Shop the Neutral Summer Outfit.jpeg'
        cream=ROOT/'inputs'/'modelw.jpg'
        a=self.result(casual)[1][0];b=self.result(cream)[1][0]
        self.assertNotEqual({p['id'] for p in a['items']},{p['id'] for p in b['items']})
        self.assertEqual(self.result(casual),self.result(casual))

    def test_another_edit_excludes_every_previous_piece(self):
        path=ROOT/'inputs'/'modelw.jpg'
        first=self.result(path)[1][0]
        excluded={p['id'] for p in first['items']}
        products,looks=self.result(path,excluded)
        self.assertTrue(looks)
        self.assertTrue(excluded.isdisjoint(p['id'] for p in products))
        self.assertTrue(excluded.isdisjoint(p['id'] for p in looks[0]['items']))
        self.assertLessEqual(looks[0]['price'],5000)
        self.assertTrue(all(not traditional_piece(p) for p in products))

    def test_focus_changes_the_sampled_outfit_colours(self):
        data=(ROOT/'inputs'/'modelw.jpg').read_bytes()
        self.assertNotEqual(palette(data,'top'),palette(data,'whole'))

    def test_exhaustion_does_not_reintroduce_excluded_items(self):
        from app import PRODUCTS
        self.assertEqual(self.result(ROOT/'inputs'/'modelw.jpg',{p['id'] for p in PRODUCTS}),([],[]))
