"""Presentation-only contracts for curated listing vibes; no private listing data."""
import copy,json,tempfile,unittest
from collections import Counter
from pathlib import Path
from vibe_gifs import apply_variety,load_catalog

class VibeVarietyTests(unittest.TestCase):
    def rows(self,family,n=16,tags=None):
        return [{'id':f'test{i:03}','posted':f'2026-11-{i+1:02}','gif':family,'tags':tags or [],'title':'Fixture room','photos':['fixture.jpg']} for i in range(n)]
    def test_library_has_distinct_reviewed_alternatives(self):
        c=load_catalog();ids=[a['id'] for a in c['assets'].values()]
        self.assertEqual(len(ids),len(set(ids)))
        for keys in c['pools'].values():
            self.assertGreaterEqual(len(set(c['assets'][k]['id'] for k in keys)),3)
    def test_unchanged_snapshot_is_stable_across_reorder_and_rebuild(self):
        a=self.rows('rock');b=list(reversed(copy.deepcopy(a)))
        apply_variety(a,{});apply_variety(b,{})
        self.assertEqual({r['id']:r['gif'] for r in a},{r['id']:r['gif'] for r in b})
        before=copy.deepcopy(a);apply_variety(a,{})
        self.assertEqual(a,before)
    def test_repeated_situation_rotates_instead_of_one_fixed_clip(self):
        rows=self.rows('rock',24);apply_variety(rows,{})
        choices=[r['gif'] for r in sorted(rows,key=lambda r:r['posted'],reverse=True)]
        self.assertTrue(all(a!=b for a,b in zip(choices,choices[1:])))
        counts=Counter(choices);self.assertEqual(len(counts),4)
        self.assertLessEqual(max(counts.values())-min(counts.values()),1)
    def test_situations_remain_relevant(self):
        c=load_catalog()
        for family in ('cat','dog','rock','rasode','po','badtameez'):
            rows=self.rows(family);apply_variety(rows,{},c)
            self.assertTrue(all(r['gif'] in c['pools'][family] for r in rows))
        self.assertFalse(set(c['pools']['cat'])&set(c['pools']['dog']))
        self.assertFalse(set(c['pools']['po'])&set(c['pools']['badtameez']))
    def test_pool_scenes_require_an_actual_pool_tag(self):
        c=load_catalog();pool={k for k,a in c['assets'].items() if a.get('requires_any')}
        ordinary=self.rows('leo',24,['Gym','Clubhouse']);swimming=self.rows('leo',24,['Pool'])
        apply_variety(ordinary,{},c);apply_variety(swimming,{},c)
        self.assertFalse(pool&{r['gif'] for r in ordinary})
        self.assertTrue(pool&{r['gif'] for r in swimming})
    def test_only_presentation_fields_change_and_no_vibe_is_invented(self):
        rows=self.rows('cat',4)+self.rows(None,1)+self.rows('unknown-family',1)
        before=copy.deepcopy(rows);apply_variety(rows,{})
        for a,b in zip(before,rows):
            self.assertEqual({k:v for k,v in a.items() if k not in ('gif','gif_family')},{k:v for k,v in b.items() if k not in ('gif','gif_family')})
        self.assertEqual(rows[-2:],before[-2:])
    def test_invalid_catalog_cannot_reach_public_markup(self):
        for field,value in (('id','bad"markup'),('w',0),('key','wrong')):
            c=load_catalog();c['assets']['cat'][field]=value
            with tempfile.TemporaryDirectory() as t:
                p=Path(t)/'catalog.json';p.write_text(json.dumps(c))
                with self.assertRaises(ValueError):load_catalog(p)

if __name__=='__main__':unittest.main()
