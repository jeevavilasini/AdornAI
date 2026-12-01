import unittest
from unittest.mock import patch
from app import shopping_suggestions
from amazon import search, CACHE

class ShoppingTests(unittest.TestCase):
    def test_detail_and_neckline_change_suggestions(self):
        colors=[{'hex':'#1759ba','share':100}]
        profile={'style':'traditional','neckline':'high','embellishment':'heavy','outfit_type':'Indigo outfit'}
        suggestions=shopping_suggestions(profile,colors,1500)
        self.assertEqual(len(suggestions),4)
        self.assertIn('long pendant',suggestions[0]['query'])
        self.assertIn('small stud',suggestions[1]['query'])
        self.assertIn('silver',suggestions[0]['query'])
        self.assertIn('150000',suggestions[0]['url'])
        profile.update(neckline='round',embellishment='light')
        changed=shopping_suggestions(profile,colors,1500)
        self.assertIn('kundan',changed[0]['query'])
        self.assertIn('jhumka',changed[1]['query'])

    def test_empty_responses_are_cached(self):
        CACHE.clear()
        with patch('amazon.urllib.request.urlopen',side_effect=OSError) as request:
            self.assertEqual(search('silver ring',budget=500),[])
            self.assertEqual(search('silver ring',budget=500),[])
            self.assertEqual(request.call_count,1)
            search('silver ring',budget=1000)
            self.assertEqual(request.call_count,2)
        CACHE.clear()
