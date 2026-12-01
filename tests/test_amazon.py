import unittest
from amazon import parse

PAGE = '''
<div class="s-main-slot">
<div data-component-type="s-search-result" data-asin="B01MFFCFNL">
  <h2 class="a-size-mini"><span class="a-size-base-plus">Gold Plated Jhumka Earrings</span></h2>
  <a class="a-link-normal" href="/Gold-Plated-Earrings/dp/B01MFFCFNL/ref=sr_1_1?k=gold">
    <img class="s-image" src="https://m.media-amazon.com/images/I/81FaAl6D-KL._AC_UL320_.jpg">
  </a>
  <span class="a-price"><span class="a-offscreen">₹499</span></span>
</div>
<div data-component-type="s-search-result" data-asin="B09XYZABC1">
  Sponsored
  <h2><span>Advertised Necklace</span></h2>
  <a class="a-link-normal" href="/Advertised-Necklace/dp/B09XYZABC1"><img class="s-image" src="https://m.media-amazon.com/images/I/91Advertised.jpg"></a>
  <span class="a-price"><span class="a-offscreen">₹999</span></span>
</div>
<div data-component-type="s-search-result" data-asin="B08DUPED01">
  <h2><span>Gold Plated Jhumka Earrings</span></h2>
  <a class="a-link-normal" href="/Gold-Plated-Earrings/dp/B08DUPED01"><img class="s-image" src="https://m.media-amazon.com/images/I/81FaAl6D-KL._AC_UL320_.jpg"></a>
  <span class="a-price"><span class="a-offscreen">₹499</span></span>
</div>
<div data-component-type="s-search-result" data-asin="B07CHAIN99">
  <h2><span>Fine Gold Chain for Women</span></h2>
  <a class="a-link-normal" href="/Fine-Gold-Chain/dp/B07CHAIN99"><img class="s-image" src="https://m.media-amazon.com/images/I/71Chain.jpg"></a>
</div>
</div>
'''

class AmazonParseTests(unittest.TestCase):
    def test_parses_title_price_image_and_url(self):
        items = parse(PAGE, limit=10)
        first = items[0]
        self.assertEqual(first['title'], 'Gold Plated Jhumka Earrings')
        self.assertEqual(first['price'], '₹499')
        self.assertTrue(first['image'].startswith('https://m.media-amazon.com'))
        self.assertTrue(first['url'].startswith('https://www.amazon.in/dp/B01MFFCFNL'))
        self.assertEqual(first['asin'], 'B01MFFCFNL')

    def test_skips_sponsored_and_missing_price(self):
        items = parse(PAGE, limit=10)
        titles = [i['title'] for i in items]
        self.assertNotIn('Advertised Necklace', titles)
        chain = next(i for i in items if i['asin'] == 'B07CHAIN99')
        self.assertEqual(chain['price'], '')

    def test_limit_and_dedup(self):
        self.assertEqual(len(parse(PAGE, limit=1)), 1)
        asins = [i['asin'] for i in parse(PAGE, limit=10)]
        self.assertEqual(len(asins), len(set(asins)))

if __name__ == '__main__':
    unittest.main()

class ProductPhotoTests(unittest.TestCase):
    def test_direct_product_url_and_reordered_image_attributes(self):
        page='''<div data-component-type="s-search-result"><h2>Silver Hoop Earrings</h2><a href="/dp/B01MFFCFNL"><img alt="Silver hoops" src="https://m.media-amazon.com/images/I/hoops.jpg" class="s-image product-photo"></a><span class="a-price"><span class="a-offscreen">₹499</span></span></div>'''
        items=parse(page)
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['image'],'https://m.media-amazon.com/images/I/hoops.jpg')
        self.assertEqual(items[0]['url'],'https://www.amazon.in/dp/B01MFFCFNL')

    def test_unsafe_image_source_is_not_returned(self):
        page='''<div data-component-type="s-search-result"><h2>Silver Hoop Earrings</h2><a href="/dp/B01MFFCFNL"><img class="s-image" src="javascript:alert(1)"></a></div>'''
        self.assertEqual(parse(page),[])
