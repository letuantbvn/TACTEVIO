import os,sys,time,threading,json,hashlib,unittest,urllib.request,urllib.error,types
from unittest.mock import patch
from http.server import ThreadingHTTPServer
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import productivity as P,pro_server as S,advanced_display as D,display_preview as V
from PySide6.QtWidgets import QApplication

class DailyTests(unittest.TestCase):
    def setUp(self):P.reset()
    def tearDown(self):P.reset()
    def test_disabled_and_isolation(self):
        with self.assertRaises(PermissionError):P.put('a','to_pc','hello')
        P.configure('a',True,False);P.put('a','to_pc','hello')
        self.assertEqual(P.peek('a','to_pc')['text'],'hello')
        self.assertIsNone(P.peek('b','to_pc'));self.assertIsNone(P.peek('a','to_phone'))
    def test_validation(self):
        P.configure('a',True,False)
        for x in ('',' ','a'*2001,'x\x00y',42):
            with self.assertRaises(ValueError):P.put('a','to_pc',x)
        P.put('a','to_pc','Tiếng Việt 😀');self.assertEqual(P.peek('a','to_pc')['text'],'Tiếng Việt 😀')
    def test_replace_and_clear(self):
        P.configure('a',True,True);P.put('a','to_phone','first');old=P.peek('a','to_phone')['id']
        P.put('a','to_phone','second');self.assertFalse(P.clear('a','to_phone',old))
        self.assertTrue(P.clear('a','to_phone',P.peek('a','to_phone')['id']));self.assertIsNone(P.peek('a','to_phone'))
    def test_expiry_and_revoke(self):
        P.configure('a',True,True);P.put('a','to_pc','hi');row=P.BOX['a']['to_pc'];P.BOX['a']['to_pc']=(time.monotonic()-301,*row[1:])
        P.prune({'a':{}});self.assertIsNone(P.peek('a','to_pc'))
        P.put('a','to_pc','hi');P.prune({});self.assertFalse(P.enabled('a','share'));self.assertFalse(P.BOX)
    def test_reset_and_disable(self):
        P.configure('a',True,True);P.put('a','to_pc','hi');P.configure('a',False,False);self.assertFalse(P.BOX)
        P.configure('a',True,True);P.reset();self.assertFalse(P.ENABLED)
    def test_dock_token_and_revalidation(self):
        P.configure('a',False,True);identity=(1,2.0,'test.exe')
        P.DOCK['a']=(time.monotonic(),{'id':(123,identity)})
        with patch.object(P,'identity',return_value=identity),patch.object(P.F.U,'ShowWindowAsync',return_value=True) as action:
            self.assertFalse(P.operate('b','id','minimize',lambda:True))
            self.assertFalse(P.operate('a','id','minimize',lambda:False))
            self.assertTrue(P.operate('a','id','minimize',lambda:True))
            action.assert_called_once_with(123,6)
        with patch.object(P,'identity',return_value=(2,2.0,'test.exe')):self.assertFalse(P.operate('a','id','minimize',lambda:True))
        P.DOCK['a']=(time.monotonic()-61,{'id':(123,identity)})
        self.assertFalse(P.operate('a','id','focus',lambda:True))
        with self.assertRaises(ValueError):P.operate('a','id','kill',lambda:True)
    def test_dock_list(self):
        P.configure('a',False,True)
        with patch.object(P,'windows',return_value=[(123,(1,2.0,'test.exe'))]),patch.object(P.F.U,'IsIconic',return_value=False),patch.object(P.F.U,'GetForegroundWindow',return_value=123),patch.object(P.psutil,'Process',side_effect=P.psutil.NoSuchProcess(1)):
            r=P.list_apps('a');self.assertEqual(r[0]['name'],'test.exe');self.assertTrue(r[0]['active']);self.assertNotIn('title',r[0]);self.assertIsNone(r[0]['cpu'])
    def test_layout_compatibility(self):
        c=D.validate(D.migrate(D.legacy.default()))
        c['pages'][0]['widgets'][0].update(kind='note',stack=['note','cpu'],interval=15)
        c['pages'][0]['portrait_widgets'][0]['kind']='checklist'
        c=D.validate(c);modern=D.public(c,'',True,True);old=D.public(c,'',True)
        self.assertEqual(modern['pages'][0]['widgets'][0]['kind'],'note')
        self.assertEqual(old['pages'][0]['widgets'][0]['kind'],'cpu')
        self.assertEqual(old['pages'][0]['portrait_widgets'][0]['kind'],'clock')
        self.assertNotIn('stack',old['pages'][0]['widgets'][0])
        self.assertEqual(V.values('note',{}),('Local on phone','Open widget on Android'))
        self.assertEqual(len(D.template('Productivity')['widgets']),6)
    def test_api_auth_scope_and_replay(self):
        token='a'*64;key=hashlib.sha256(token.encode()).hexdigest();scope={'deck','control'};seen=set()
        def command(t,d):
            if d['request_id'] in seen:return 'Duplicate command'
            seen.add(d['request_id']);return None
        gate=types.SimpleNamespace(rate=lambda *a:True,active=lambda sid,t:sid=='s' and t==token,command=command)
        with patch.object(S,'auth',lambda t:t==token),patch.object(S,'permissions',lambda t:scope),patch.object(S,'get_devices',lambda:{key:{}}),patch.object(S.SC,'lan_allowed',lambda x:True):
            server=ThreadingHTTPServer(('127.0.0.1',0),S.Handler);server.gate=gate;threading.Thread(target=server.serve_forever,daemon=True).start()
            def post(path,d,t=token):
                req=urllib.request.Request('http://127.0.0.1:'+str(server.server_port)+path,data=json.dumps(d).encode(),headers={'Authorization':'Bearer '+t,'Content-Type':'application/json'})
                try:
                    with urllib.request.urlopen(req,timeout=3) as r:return r.status,json.load(r)
                except urllib.error.HTTPError as e:
                    with e:return e.code,json.load(e)
            try:
                send='/productivity/share/send';receive='/productivity/share/receive';ls='/productivity/dock/list'
                q=dict(session_id='s',text='hello',request_id='1'*32,expires_at=int(time.time()*1000)+5000)
                self.assertEqual(post(send,q,'b'*64)[0],401);self.assertEqual(post(send,q)[0],403)
                P.configure(key,True,True);self.assertEqual(post(send,dict(q,session_id='bad'))[0],403)
                self.assertEqual(post(send,q)[0],200);self.assertEqual(post(send,q)[0],409)
                P.put(key,'to_phone','return');self.assertEqual(post(receive,{'session_id':'s'})[1]['message']['text'],'return')
                scope.remove('control');self.assertEqual(post(ls,{'session_id':'s'})[0],403)
                scope.remove('deck');self.assertEqual(post(receive,{'session_id':'s'})[0],403)
            finally:server.shutdown();server.server_close()
if __name__=='__main__':unittest.main(verbosity=2)
