import unittest, json, threading, urllib.request, urllib.error, types, time, hashlib, tempfile
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import phone_health as H, pro_server as S, usb_connection as U
from usb_connection_ui import Session
from test_usb_connection import Fake
class SmartTests(unittest.TestCase):
    def setUp(self):H.REPORTS.clear()
    def data(self):return dict(level=76,temperature=34.2,charging=True,transport='USB')
    def test_health_validate(self):
        self.assertEqual(H.validate(self.data()),self.data())
        for k,v in [('level',-1),('level',True),('temperature',float('nan')),('temperature',101),('charging',1),('transport','WAN')]:
            with self.assertRaises(ValueError):H.validate(dict(self.data(),**{k:v}))
    def test_expiry_revoke_and_removal(self):
        H.update('a',self.data());self.assertEqual(H.snapshot({'a':{'name':'Phone'}})[0]['level'],76)
        self.assertFalse(H.snapshot({}))
        H.REPORTS['a']['received']-=91;self.assertFalse(H.snapshot({'a':{}}))
        H.update('a',self.data());H.remove('a');self.assertFalse(H.snapshot({'a':{}}))
    def test_restore_absent_saved_phone(self):
        a=Fake();a.phone=''
        with patch('usb_connection_ui.U.ADB',return_value=a):
            s=Session()
            with self.assertRaises(RuntimeError):s.enable('fake',8765,'phoneA')
            a.phone='phoneB'
            with self.assertRaises(RuntimeError):s.refresh()
            self.assertFalse(a.maps);a.phone='phoneA';self.assertEqual(s.refresh(),'phoneA');s.disable()
    def test_install_and_launch_target(self):
        class Phone(Fake):
            def run(self,*args,**kw):
                if args[2:4]==('install','-r'):self.calls.append(args);return 'Performing Streamed Install\nSuccess'
                if args[2:4]==('shell','am'):self.calls.append(args);return 'Starting'
                return super().run(*args)
        a=Phone();a.launch('phoneA');a.install('phoneA','fixture.apk')
        self.assertIn((' -s'.strip(),'phoneA','shell','am','start','-n','vn.streamdesk.remote/.MainActivity','--ez','desk_display','true'),a.calls)
        self.assertIn(('-s','phoneA','install','-r','fixture.apk'),a.calls)
        with self.assertRaises(RuntimeError):a.install('phoneB','fixture.apk')
    def test_api(self):
        token='a'*64;key=hashlib.sha256(token.encode()).hexdigest();scopes={'deck'}
        with patch.object(S,'auth',lambda t:t==token),patch.object(S,'permissions',lambda t:scopes),patch.object(S.SC,'lan_allowed',lambda ip:ip=='127.0.0.1'):
            server=ThreadingHTTPServer(('127.0.0.1',0),S.Handler);server.gate=types.SimpleNamespace(rate=lambda *args:True,active=lambda sid,t:sid=='session' and t==token)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            def post(data,t=token):
                req=urllib.request.Request('http://127.0.0.1:'+str(server.server_port)+'/phone/health',data=json.dumps(data).encode(),headers={'Authorization':'Bearer '+t,'Content-Type':'application/json'})
                try:
                    with urllib.request.urlopen(req,timeout=3) as r:return r.status
                except urllib.error.HTTPError as e:return e.code
            try:
                q=dict(self.data(),session_id='session')
                self.assertEqual(post(q,'b'*64),401)
                self.assertEqual(post(self.data()),403)
                self.assertEqual(post(q),200)
                self.assertEqual(H.snapshot({key:{}})[0]['level'],76)
                scopes.clear();self.assertEqual(post(q),403);scopes.add('deck')
                self.assertEqual(post({'session_id':'session','disabled':True}),200)
                self.assertFalse(H.snapshot({key:{}}))
            finally:server.shutdown();server.server_close()
if __name__=='__main__':unittest.main(verbosity=2)
