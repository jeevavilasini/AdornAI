import unittest
from engine import complete_set

class CompleteSetTests(unittest.TestCase):
    def test_budget_requires_affordable_combination(self):
        items=[dict(id=str(i),category=c,price=p,score=s,metal='silver',style='modern')
               for i,(c,p,s) in enumerate([('necklace',90,99),('necklace',20,80),('earrings',30,85),('ring',40,90)])]
        result=complete_set(items,100)[0]
        self.assertEqual({p['category'] for p in result['items']},{'necklace','earrings','ring'})
        self.assertEqual(result['price'],90)
        self.assertEqual(result['items'][0]['id'],'1')
        self.assertEqual(complete_set(items,50),[])
        self.assertEqual(complete_set(items[:-1],100),[])
