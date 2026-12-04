import copy,tempfile,unittest,time,os
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import advanced_display as D, display_preview as P
from PySide6.QtWidgets import QApplication
from advanced_display_ui import Designer,Tile
class TestModel(unittest.TestCase):
    def config(self):return D.validate(D.migrate(D.legacy.default()))
    def test_legacy_migration_independent(self):
        c=self.config();p=c['pages'][0];original=copy.deepcopy(p['widgets']);p['portrait_widgets'][0]['x']=20
        self.assertEqual(p['widgets'],original);self.assertEqual(c['orientation'],'landscape')
    def test_stack_validate_and_roundtrip(self):
        c=self.config();t=c['pages'][0]['widgets'][0];t.update(kind='cpu',stack=['cpu','gpu','phone'],interval=30)
        c['orientation']='auto'
        with tempfile.TemporaryDirectory() as d:
            D.save(Path(d),c);self.assertEqual(D.load(Path(d)),D.validate(c))
    def test_invalid_stack(self):
        for stack,interval in [(['cpu'],10),(['cpu','cpu'],10),(['cpu','bad'],10),(['cpu','gpu'],5),(['cpu','gpu'],61)]:
            c=self.config();c['pages'][0]['widgets'][0].update(kind='cpu',stack=stack,interval=interval)
            with self.assertRaises(ValueError):D.validate(c)
    def test_client_compatibility(self):
        c=self.config();t=c['pages'][0]['widgets'][0];t.update(kind='cpu',stack=['cpu','weather'],interval=30)
        self.assertTrue(D.has_kind(D.public(c,'',True),'weather'))
        old=D.public(c,'');self.assertNotIn('portrait_widgets',old['pages'][0]);self.assertNotIn('stack',old['pages'][0]['widgets'][0])
        self.assertEqual(old['pages'][0]['widgets'][0]['kind'],'cpu')
    def test_profiles_and_export_privacy(self):
        c=self.config();c['pages'].append(dict(D.template('Music'),portrait_widgets=D.portrait_layout(D.template('Music')['widgets'])))
        c['profiles']={'a'*64:['Music']};c['weather']['lat']=12
        for pro in (True,False):
            result=D.public(D.validate(c),'a'*64,pro)
            self.assertEqual([p['name'] for p in result['pages']],['Music']);self.assertNotIn('profiles',result);self.assertNotIn('weather',result)
    def test_full_capacity_portrait(self):
        c=self.config();c['pages'][0]['widgets']=[D.tile('cpu',0,0,300,300) for _ in range(16)];del c['pages'][0]['portrait_widgets']
        self.assertEqual(len(D.validate(c)['pages'][0]['portrait_widgets']),16)
    def test_invalid_orientation_and_geometry(self):
        c=self.config();c['orientation']='sideways'
        with self.assertRaises(ValueError):D.validate(c)
        c=self.config();c['pages'][0]['portrait_widgets'][0]['h']=0
        with self.assertRaises(ValueError):D.validate(c)
    def test_live_values_missing_and_real(self):
        self.assertEqual(P.values('cpu',{})[0],'—')
        with patch.object(P.DM,'public_snapshot',return_value={'timestamp_ms':time.time()*1000,'cpu':18.5}):
            c=self.config();s=P.sample(c,{}, {'cpu'});self.assertEqual(P.values('cpu',s)[0],'18.5%')
    def test_preview_stale(self):
        with patch.object(P.DM,'public_snapshot',return_value={'timestamp_ms':1,'cpu':99}):
            self.assertEqual(P.sample(self.config(),{}, {'cpu'})['monitor'],{})
    def test_qt_draft(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);D.save(root,self.config());before=(root/'advanced_display.json').read_bytes()
            w=Designer(None,root,{});w.show();app.processEvents()
            landscape=copy.deepcopy(w.widgets());w.variant.setCurrentIndex(1);self.assertAlmostEqual(w.view.ratio,9/16)
            w.add('phone');self.assertEqual(w.page()['widgets'],landscape)
            t=w.selected();t.data.update(kind='cpu',stack=['cpu','gpu'],interval=10);w.next_stack();self.assertEqual(t.preview_index,1)
            w.live.setChecked(True);app.processEvents();w.refresh_live();app.processEvents()
            w.view.grab().save(str(Path.cwd()/'build'/'display391_preview.png'))
            self.assertEqual((root/'advanced_display.json').read_bytes(),before)
            w.reject();app.processEvents()
        P.DM.shutdown()
if __name__=='__main__':unittest.main(verbosity=2)
