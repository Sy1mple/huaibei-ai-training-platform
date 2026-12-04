from line_runtime import *
import unittest

class RuntimeTests(unittest.TestCase):
    def test_pending_model(self):
        c=LineConfig(duration=30);r=simulate(c,make_products(c,8))
        self.assertEqual(r['counts'],{'A':0,'B':0,'C':0,'review':8})
        self.assertEqual(r['unfinished'],[])
        for kind in ['inspection','gate','complete']:
            events=[e for e in r['events'] if e['type']==kind]
            self.assertEqual(len(events),8);self.assertEqual(len({e['product_id'] for e in events}),8)
        self.assertTrue(all(e['prediction']['status']=='not_connected' for e in r['events'] if e['type']=='inspection'))
    def test_manual_routes_and_unobserved(self):
        c=LineConfig(duration=30);r=simulate(c,make_products(c,5),ManualDebugModel({'P000':'red','P001':'green','P002':'blue','P003':'unknown'}))
        self.assertEqual(r['counts'],{'A':1,'B':1,'C':1,'review':2})
    def test_contract_rejects_mismatched_id(self):
        with self.assertRaises(ValueError):validate_prediction({'product_id':'wrong','status':'not_connected'},'P000')
        for score in [float('nan'),-1,1.1,True]:
            with self.assertRaises(ValueError):validate_prediction({'product_id':'P000','status':'ok','label':'red','score':score,'source':'model'},'P000')
    def test_no_truth_in_context(self):
        class Capture(ReservedModel):
            def predict(inner,frame,context):
                self.assertNotIn('truth',context);self.assertEqual(frame.dtype,np.uint8)
                return super().predict(frame,context)
        c=LineConfig();simulate(c,make_products(c,2),Capture())
    def test_discrete_crossing(self):
        c=LineConfig(dt=.3);p=make_products(c,3);r=simulate(c,p)
        for e in r['events']:
            if e['type']=='inspection':
                born=next(x['born'] for x in p if x['id']==e['product_id'])
                error=e['time']-born-c.sensor_x/c.speed
                self.assertGreaterEqual(error,-1e-8);self.assertLessEqual(error,c.dt+1e-8)
    def test_adapter_failure_to_review(self):
        class Broken:
            name='test_error'
            def predict(self,frame,context):raise RuntimeError('unavailable')
        c=LineConfig(duration=30);r=simulate(c,make_products(c,2),Broken());self.assertEqual(r['counts']['review'],2)
        self.assertTrue(all(e['prediction']['status']=='error' for e in r['events'] if e['type']=='inspection'))
    def test_replay_and_render_safety(self):
        import tempfile
        c=LineConfig();r=simulate(c,make_products(c,2));r['model']='</script><script>bad()</script>'
        with tempfile.TemporaryDirectory() as d:
            page=write_scene(r,d);self.assertNotIn('</script><script>bad()',page)
            self.assertEqual(json.loads((Path(d)/'line-scene.json').read_text())['model'],r['model'])
    def test_invalid_configuration(self):
        for kwargs in [{'speed':0},{'dt':0},{'speed':float('nan')},{'spawn_interval':.1},{'sensor_x':9,'gate_x':8}]:
            with self.assertRaises(ValueError):LineConfig(**kwargs).validate()
        c=LineConfig();p=make_products(c,1)
        with self.assertRaises(ValueError):simulate(c,p+p)
    def test_seed_and_unfinished_conservation(self):
        c=LineConfig(duration=12);p=make_products(c,8);self.assertEqual(p,make_products(c,8))
        r=simulate(c,p);self.assertEqual(sum(r['counts'].values())+len(r['unfinished']),len(p))

if __name__=='__main__':unittest.main(verbosity=2)
