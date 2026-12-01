import unittest
from engine import rank,complete_set
from app import offline_profile,shopping_suggestions

class StylingContextTests(unittest.TestCase):
    def product(self,id,name,weight='light',category='necklace'):
        return dict(id=id,name=name,price=100,metal='silver',style='modern',category=category,weight=weight,necklines=['round','v_neck','high'],occasions=['office','party'],gem=None)

    def profile(self,**kwargs):
        return dict(dict(style='modern',occasion='party',neckline='unknown',embellishment='light'),**kwargs)

    def test_high_neckline_prefers_long_pendant_over_choker(self):
        products=[self.product('short','Silver choker'),self.product('long','Long silver pendant')]
        ranked=rank(products,[{'hex':'#2255bb','share':100}],self.profile(neckline='high'),1000)
        self.assertEqual(ranked[0]['id'],'long')
        self.assertTrue(ranked[0]['styling_reasons'])

    def test_office_and_heavy_outfits_favour_light_pieces(self):
        products=[self.product('heavy','Silver hoops','heavy','earrings'),self.product('light','Silver studs','light','earrings')]
        for profile in [self.profile(occasion='office'),self.profile(embellishment='heavy')]:
            ranked=rank(products,[],profile,1000)
            self.assertEqual(ranked[0]['id'],'light')
            self.assertIn('small stud',shopping_suggestions(profile,[])[1]['query'])

    def test_coordinated_set_avoids_multiple_heavy_focal_pieces(self):
        items=[]
        for category in ('necklace','earrings','ring'):
            for weight in ('light','heavy'):
                p=self.product(category+weight,'Silver piece',weight,category)
                p['score']=90 if weight=='heavy' else 89
                items.append(p)
        result=complete_set(items,300,self.profile())[0]
        self.assertLessEqual(sum(p['weight']=='heavy' for p in result['items']),1)
        self.assertLessEqual(result['price'],300)

    def test_colour_count_does_not_claim_embellishment(self):
        colours=[{'hex':c,'share':25} for c in ['#ff0000','#00ff00','#0000ff','#ffff00']]
        self.assertEqual(offline_profile(colours)['embellishment'],'unknown')
