import unittest,time,tempfile,copy,types,threading,urllib.request,urllib.error,json,hashlib
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import intelligent_rules as R,pro_server as S
class RulesTest(unittest.TestCase):
    def rule(self,**kw):
        return dict(R.make('CPU high','cpu',90,hold=10,cooldown=30),enabled=True,**{})|kw
    def engine(self,*rows):
        e=R.Engine(list(rows));e.arm(True);return e
    def test_defaults_disabled(self):
        e=R.Engine(R.defaults());e.step({'cpu':100},0,1);self.assertFalse(e.snapshot()['events'])
        e.arm(True);e.step({'cpu':100},100,1);self.assertFalse(e.snapshot()['events'])
    def test_hold_continuous(self):
        e=self.engine(self.rule())
        e.step({'cpu':95},0,1);e.step({'cpu':89},9,1);e.step({'cpu':95},10,1);e.step({'cpu':95},19,1)
        self.assertEqual(len(e.snapshot()['events']),0)
        e.step({'cpu':95},20,1);e.step({'cpu':99},21,1);self.assertEqual(len(e.snapshot()['events']),1)
    def test_cooldown_edge(self):
        e=self.engine(self.rule(hold=0))
        e.step({'cpu':95},0,1);e.step({'cpu':40},2,1);e.step({'cpu':95},10,1);self.assertEqual(len(e.snapshot()['events']),1)
        e.step({'cpu':95},30,1);e.step({'cpu':95},100,1);self.assertEqual(len(e.snapshot()['events']),2)
    def test_unknown_does_not_trigger(self):
        r=self.rule(trigger='disk_free_gb',op='<=',value=10,hold=0);e=self.engine(r)
        for val in (None,-1,float('nan'),True):e.step({'disk_free_gb':val},0,1)
        self.assertFalse(e.snapshot()['events'])
    def test_priority_and_targets(self):
        a=self.rule(action='workspace',target='Code',hold=0,priority=10)
        b=self.rule(action='workspace',target='Media',hold=0,priority=99)
        e=self.engine(a,b);e.step({'cpu':99},0,1)
        self.assertEqual(e.snapshot()['context']['workspace']['target'],'Media')
        self.assertNotIn('workspace',e.snapshot(workspace_names={'Code'})['context'])
        e.step({'cpu':0},1,1);self.assertFalse(e.snapshot()['context'])
    def test_obs_privacy(self):
        r=self.rule(trigger='obs_recording',action='display',target='Streaming',hold=0)
        e=self.engine(r);e.step({'obs_recording':True},0,1)
        self.assertEqual(len(e.snapshot()['events']),1);self.assertFalse(e.snapshot(False)['events']);self.assertFalse(e.snapshot(False)['context'])
        self.assertFalse(e.snapshot(True,display_names={'Other'})['context'])
    def test_stale_context(self):
        e=self.engine(self.rule(action='display',target='Main',hold=0))
        e.step({'cpu':99},0,1);self.assertTrue(e.snapshot()['context']);e.sample_at-=9;self.assertFalse(e.snapshot()['context'])
    def test_disarm_and_configure(self):
        e=self.engine(self.rule(hold=0,action='dim',trigger='idle_seconds',value=300))
        e.step({'idle_seconds':500},0,1);self.assertTrue(e.snapshot()['context']);e.arm(False);self.assertFalse(e.snapshot()['context'])
        e.configure([]);self.assertFalse(e.snapshot()['events']);self.assertFalse(e.armed)
    def test_validation(self):
        for changes in ({'action':'shell'},{'hold':-1},{'cooldown':0},{'value':101},{'value':True},{'priority':101},{'trigger':'foreground','value':'cmd /c'},{'action':'dim'},{'action':'workspace','target':''}):
            with self.assertRaises(ValueError):R.validate([self.rule(**changes)])
        r=self.rule()
        with self.assertRaises(ValueError):R.validate([r,r])
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);r=self.rule();R.save(root,[r]);self.assertEqual(R.load(root),R.validate([r]));self.assertFalse(R.Engine(R.load(root)).armed)
    def test_history_bound(self):
        e=self.engine(self.rule(hold=0,cooldown=10))
        for i in range(90):e.step({'cpu':95},i*20,1);e.step({'cpu':0},i*20+1,1)
        self.assertEqual(len(e.snapshot()['events']),80);e.clear();self.assertFalse(e.snapshot()['events'])
    def test_endpoint_auth_and_scope(self):
        token='a'*64;scopes={'deck'};e=self.engine(self.rule(trigger='obs_recording',hold=0));e.step({'obs_recording':True},0,1)
        with patch.object(S,'auth',lambda t:t==token),patch.object(S,'permissions',lambda t:scopes),patch.object(S,'app_permissions',lambda t:{'view':{'obs'}}),patch.object(S.SC,'lan_allowed',lambda x:True),patch.object(S.AD,'load',lambda r:None),patch.object(S.AD,'public',lambda *a:{'pages':[{'name':'Main'}]}),patch.object(S,'public_layout',lambda:([{'name':'Code'}],'rev')):
            server=ThreadingHTTPServer(('127.0.0.1',0),S.Handler);server.rules=e;server.gate=types.SimpleNamespace(rate=lambda *x:True,active=lambda sid,t:sid=='active' and t==token)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            def post(sid,t=token):
                req=urllib.request.Request('http://127.0.0.1:'+str(server.server_port)+'/intelligent/state',data=json.dumps({'session_id':sid}).encode(),headers={'Authorization':'Bearer '+t,'Content-Type':'application/json'})
                try:
                    with urllib.request.urlopen(req,timeout=3) as r:return r.status,json.load(r)
                except urllib.error.HTTPError as e:return e.code,{}
            try:
                self.assertEqual(post('active','b'*64)[0],401);self.assertEqual(post('bad')[0],403)
                self.assertEqual(post('active')[1]['events'],[]);scopes.add('advanced');self.assertEqual(len(post('active')[1]['events']),1)
                scopes.remove('deck');self.assertEqual(post('active')[0],403)
            finally:server.shutdown();server.server_close()
if __name__=='__main__':unittest.main(verbosity=2)
