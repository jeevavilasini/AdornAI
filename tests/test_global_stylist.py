import base64
import io
import json
import unittest
from unittest.mock import patch
from PIL import Image
from global_stylist import image_brief,validate_brief,store_links

class GlobalStylistTests(unittest.TestCase):
    def test_briefs_are_not_limited_to_catalogue_product_names(self):
        rows=validate_brief({'suggestions':[{'category':'Earrings','query':'brushed titanium asymmetrical spiral earrings','reason':'Echoes an asymmetric garment opening.'}]},{'style':'modern'},2400)
        self.assertEqual(len(rows),1)
        self.assertEqual(len(rows[0]['stores']),4)
        self.assertIn('titanium',rows[0]['query'])
        self.assertTrue(all(x['url'].startswith('https://') for x in rows[0]['stores']))

    def test_untrusted_model_output_is_validated(self):
        rows=validate_brief({'suggestions':[None,{'category':'Shoes','query':'https://fake.invalid','reason':'x'},{'category':'Earrings','query':'traditional kundan jhumka','reason':'x'}]},{'style':'modern'},2000)
        self.assertEqual(rows,[])
        self.assertEqual(validate_brief({'suggestions':'bad'}, {},2000),[])

    def test_missing_credentials_are_explicit(self):
        with patch.dict('os.environ',{'GEMINI_API_KEY':''}):
            self.assertEqual(image_brief(b'',{},[],2000),([], 'needs_configuration'))

    def test_arbitrary_upload_is_sent_to_provider_not_training_fixtures(self):
        payload={'suggestions':[{'category':'Ring','query':'slim silver geometric open ring','reason':'Complements clean garment lines.'}]}
        result={'candidates':[{'content':{'parts':[{'text':json.dumps(payload)}]}}]}
        requests=[]
        def respond(request,timeout):
            requests.append(json.loads(request.data))
            return io.BytesIO(json.dumps(result).encode())
        with patch.dict('os.environ',{'GEMINI_API_KEY':'test-only'}),patch('global_stylist.urllib.request.urlopen',side_effect=respond):
            for colour in ('#a145d2','#3b9f74'):
                buf=io.BytesIO();Image.new('RGB',(47,63),colour).save(buf,format='PNG')
                rows,mode=image_brief(buf.getvalue(),{'style':'modern'},[],2000)
                self.assertEqual(mode,'vision');self.assertTrue(rows)
        images=[r['contents'][0]['parts'][1]['inline_data']['data'] for r in requests]
        self.assertNotEqual(images[0],images[1])
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(images[0]))).size,(47,63))

    def test_provider_failure_does_not_claim_vision(self):
        buf=io.BytesIO();Image.new('RGB',(10,10),'white').save(buf,format='PNG')
        with patch.dict('os.environ',{'GEMINI_API_KEY':'test-only'}),patch('global_stylist.urllib.request.urlopen',side_effect=OSError):
            self.assertEqual(image_brief(buf.getvalue(),{},[],1000),([], 'unavailable'))
