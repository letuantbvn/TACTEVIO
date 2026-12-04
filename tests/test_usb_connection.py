import unittest,tempfile,pathlib
from unittest.mock import patch
import usb_connection as U
from usb_connection_ui import Session

class Fake(U.ADB):
    def __init__(self,path='fake'):
        self.phone='phoneA';self.maps={};self.calls=[]
    def run(self,*args):
        self.calls.append(args)
        if args==('-d','get-serialno'):
            if not self.phone:raise RuntimeError('disconnected')
            return self.phone
        assert args[:2]==('-s',self.phone)
        if args[2:]==('reverse','--list'):return '\n'.join('UsbFfs '+k+' '+v for k,v in self.maps.items())
        if args[2:4]==('reverse','--no-rebind'):
            if args[4] in self.maps:raise RuntimeError('conflict')
            self.maps[args[4]]=args[5];return ''
        if args[2:4]==('reverse','--remove'):self.maps.pop(args[4]);return ''
        raise AssertionError(args)

class Tests(unittest.TestCase):
    def test_create_reuse_remove(self):
        a=Fake();self.assertTrue(a.ensure('phoneA',8765));self.assertFalse(a.ensure('phoneA',8765))
        self.assertEqual(a.maps,{U.LOCAL:'tcp:8765'});a.remove('phoneA',8765);self.assertFalse(a.maps)
    def test_conflict_not_overwritten(self):
        a=Fake();a.maps[U.LOCAL]='tcp:9000'
        with self.assertRaises(RuntimeError):a.ensure('phoneA',8765)
        a.remove('phoneA',8765);self.assertEqual(a.maps[U.LOCAL],'tcp:9000')
    def test_wrong_phone(self):
        a=Fake();a.phone='phoneB'
        with self.assertRaises(RuntimeError):a.ensure('phoneA',8765)
        self.assertFalse(a.maps)
    def test_replug_same_phone_only(self):
        a=Fake()
        with patch('usb_connection_ui.U.ADB',return_value=a):
            s=Session();s.enable('fake',8765);a.phone='';a.maps.clear()
            with self.assertRaises(RuntimeError):s.refresh()
            a.phone='phoneB'
            with self.assertRaises(RuntimeError):s.refresh()
            a.phone='phoneA';s.refresh();self.assertEqual(a.maps[U.LOCAL],'tcp:8765');s.disable();self.assertFalse(a.maps)
    def test_existing_not_owned(self):
        a=Fake();a.maps[U.LOCAL]='tcp:8765'
        with patch('usb_connection_ui.U.ADB',return_value=a):
            s=Session();s.enable('fake',8765);s.disable();self.assertEqual(a.maps[U.LOCAL],'tcp:8765')
    def test_parser(self):
        self.assertEqual(U.parse_reverse('UsbFfs tcp:18765 tcp:8765\n'),{U.LOCAL:'tcp:8765'})
        self.assertFalse(U.serial_ok('emulator-5554'));self.assertFalse(U.serial_ok('192.168.1.2:5555'))
    def test_find_adb(self):
        with tempfile.TemporaryDirectory() as td:
            f=pathlib.Path(td)/'adb.exe';f.touch();self.assertEqual(U.find_adb(td,f),str(f.resolve()))
if __name__=='__main__':unittest.main(verbosity=2)
