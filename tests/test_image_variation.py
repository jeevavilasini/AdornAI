import io
import unittest
from PIL import Image
from app import palette, offline_profile, curate, shopping_suggestions, PRODUCTS
from engine import rank

class ImageVariationTests(unittest.TestCase):
    def result(self,color):
        image=io.BytesIO()
        Image.new('RGB',(160,240),color).save(image,format='PNG')
        colors=palette(image.getvalue()); profile=offline_profile(colors)
        items,looks=curate(colors,profile,5000)
        return items,looks,shopping_suggestions(profile,colors,5000)

    def test_distinct_uploads_change_recommendations_and_searches(self):
        results=[self.result(c) for c in ['red','green','blue','yellow','black','white']]
        self.assertEqual(len({tuple(p['id'] for p in r[0][:6]) for r in results}),6)
        self.assertEqual(len({tuple(p['query'] for p in r[2]) for r in results}),6)
        for items,looks,_ in results:
            self.assertLess(len(items),len(PRODUCTS)//2)
            self.assertTrue(all(p['price']<=5000 for p in items))
            self.assertTrue(all(s['price']<=5000 for s in looks))
        self.assertEqual(self.result('red'),results[0])

    def test_actual_colour_scores_change_with_fixed_preferences(self):
        profile=dict(style='modern',occasion='casual',neckline='unknown',embellishment='light')
        def scores(color):
            return {p['id']:p['breakdown']['Colour harmony'] for p in rank(PRODUCTS,[{'hex':color,'share':100}],profile,5000)}
        a,b=scores('#ff0000'),scores('#0000ff')
        self.assertGreater(sum(a[k]!=b[k] for k in a),len(a)//2)
