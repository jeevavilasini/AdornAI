import io
import unittest
from unittest.mock import patch
from PIL import Image
from app import offline_profile,curate,shopping_suggestions,lalitha_rank,amazon_search
from engine import rank,traditional_piece
from intelligence import stylist
from app import PRODUCTS

class WesternTests(unittest.TestCase):
    def test_colour_does_not_determine_garment_style(self):
        for colour in ['#ff0000','#008844','#0000ff','#ffffff']:
            self.assertEqual(offline_profile([{'hex':colour,'share':100}])['style'],'unknown')

    def test_western_filters_mislabelled_traditional_products_and_sets(self):
        profile=dict(style='modern',occasion='party',neckline='unknown',embellishment='light')
        items,looks=curate([{'hex':'#ff0000','share':100}],profile,5000)
        self.assertTrue(items)
        self.assertTrue(all(not traditional_piece(p) for p in items))
        self.assertTrue(all(not traditional_piece(p) for s in looks for p in s['items']))
        self.assertTrue(traditional_piece(dict(name='Mirror Work Jhumka Earrings',style='modern')))
        self.assertTrue(all(not traditional_piece(p) for p in lalitha_rank(profile,'gold')))
        self.assertTrue(all('jhumka' not in p['query'] and 'kundan' not in p['query'] for p in shopping_suggestions(profile,[{'hex':'#ff0000','share':100}])))

    def test_traditional_remains_available(self):
        profile=dict(style='traditional',occasion='wedding',neckline='round',embellishment='light')
        items=rank(PRODUCTS,[{'hex':'#ff0000','share':100}],profile,5000)
        self.assertTrue(any(traditional_piece(p) for p in items))

    def test_western_text_and_live_listings(self):
        result=stylist(PRODUCTS,'western red dress for a party',5000)
        self.assertEqual(result['profile']['style'],'modern')
        self.assertTrue(all(not traditional_piece(p) for p in result['products']))
        with patch('app.amz.search',return_value=[{'title':'Kundan Jhumka Earrings'},{'title':'Silver Hoop Earrings'}]):
            self.assertEqual(amazon_search('earrings',style='modern'),[{'title':'Silver Hoop Earrings'}])
