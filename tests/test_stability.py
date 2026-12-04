import copy,os,ssl,tempfile,time,unittest,json,urllib.request,urllib.error,hashlib
from pathlib import Path
from unittest.mock import patch
import pro_server as S
import dashboard_metrics as DM
class StabilityTests(unittest.TestCase):
    def test_layout_cache_invalidates_and_isolates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'deck.json'
            with patch.object(S,'CONFIG',path),patch.object(S,'_DECK_CACHE',None),patch.object(S.I,'foreground',return_value=''),patch.object(S,'validate',wraps=S.validate) as validation:
                first=S.public_deck()
                next=S.public_deck()
                self.assertEqual(first['revision'],next['revision']);self.assertEqual(validation.call_count,1)
                first['pages'][0]['name']='mutated'
                self.assertNotEqual(S.public_deck()['pages'][0]['name'],'mutated')
                data=S.load();data[0]['name']='QA revised';S.save(data)
                updated=S.public_deck();self.assertNotEqual(updated['revision'],next['revision'])
                data[0]['name']='QA externally edited';S.atomic(path,data)
                self.assertNotEqual(S.public_deck()['revision'],updated['revision'])
                path.write_text('invalid','utf-8')
                with self.assertRaises(ValueError):S.public_deck()
    def test_pinned_tls_and_websocket_real_pc(self):
        from websockets.sync.client import connect
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.multiple(S,ROOT=root,CONFIG=root/'deck.json',DEVICES=root/'devices.json',CERT=root/'server.crt',KEY=root/'server.key',_DECK_CACHE=None):
                server=S.Server(port=0,discovery=False);server.start()
                token=S.issue_device('QA fixture',['deck'])
                ctx=ssl.create_default_context(cafile=str(S.CERT));ctx.check_hostname=False
                self.assertEqual(hashlib.sha256(ssl.PEM_cert_to_DER_cert(S.CERT.read_text('ascii'))).hexdigest(),server.fingerprint)
                base='https://127.0.0.1:'+str(server.port)
                def post(path,data,t=token):
                    req=urllib.request.Request(base+path,data=json.dumps(data).encode(),headers={'Authorization':'Bearer '+t,'Content-Type':'application/json'})
                    try:
                        with urllib.request.urlopen(req,context=ctx,timeout=5) as r:return r.status,json.load(r)
                    except urllib.error.HTTPError as e:
                        with e:return e.code,{}
                try:
                    self.assertEqual(post('/ping',{},'0'*64)[0],401)
                    self.assertEqual(post('/ping',{})[1]['version'],'4.0.2')
                    self.assertEqual(post('/intelligent/state',{'session_id':'bad'})[0],403)
                    with connect('wss://127.0.0.1:'+str(server.port)+'/events',ssl=ctx,additional_headers={'Authorization':'Bearer '+token,'X-StreamDesk-Protocol':'24'},open_timeout=5,close_timeout=2) as ws:
                        first=json.loads(ws.recv(timeout=10));self.assertIn('pages',first);self.assertNotIn('audio',first['monitor'])
                        sid=first['session_id'];self.assertEqual(post('/intelligent/state',{'session_id':sid})[0],200)
                        second=json.loads(ws.recv(timeout=10));self.assertNotIn('pages',second);self.assertEqual(first['revision'],second['revision'])
                        data=S.load();data[0]['name']='QA live publish';S.save(data)
                        for _ in range(5):
                            changed=json.loads(ws.recv(timeout=10))
                            if changed['revision']!=first['revision']:break
                        self.assertEqual(changed['pages'][0]['name'],'QA live publish')
                    self.assertEqual(post('/intelligent/state',{'session_id':sid})[0],403)
                finally:server.stop();DM.shutdown()
if __name__=='__main__':unittest.main(verbosity=2)
