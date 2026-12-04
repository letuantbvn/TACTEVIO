import os, sys, json, time, secrets, hmac, hashlib, socket, threading, subprocess, ctypes, webbrowser, ipaddress, queue
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import tkinter as tk
from tkinter import ttk, messagebox
ROOT=Path(__file__).resolve().parent
CONFIG=ROOT/'deck.json'
KEYFILE=ROOT/'pairing.key'
if not KEYFILE.exists(): KEYFILE.write_text(secrets.token_hex(16),encoding='ascii')
key=KEYFILE.read_text(encoding='ascii').strip()
PORT=8765
DEFAULT=[
 {'name':'Media','buttons':[
 {'id':'play','label':'Play / Pause','icon':'▶','color':'#4264be','steps':[{'type':'hotkey','keys':['MEDIA_PLAY']}]},
 {'id':'prev','label':'Previous','icon':'◀','color':'#384766','steps':[{'type':'hotkey','keys':['MEDIA_PREV']}]},
 {'id':'next','label':'Next','icon':'▶▶','color':'#384766','steps':[{'type':'hotkey','keys':['MEDIA_NEXT']}]},
 {'id':'mute','label':'Mute','icon':'♪','color':'#9252af','steps':[{'type':'hotkey','keys':['VOLUME_MUTE']}]},
 {'id':'down','label':'Volume -','icon':'−','color':'#247e89','steps':[{'type':'hotkey','keys':['VOLUME_DOWN']}]},
 {'id':'up','label':'Volume +','icon':'+','color':'#247e89','steps':[{'type':'hotkey','keys':['VOLUME_UP']}]},
 {'id':'calc','label':'Calculator','icon':'▦','color':'#397b62','steps':[{'type':'app','args':['calc.exe']}]},
 {'id':'note','label':'Notepad','icon':'✎','color':'#397b62','steps':[{'type':'app','args':['notepad.exe']}]}]},
 {'name':'Office','buttons':[
 {'id':'copy','label':'Copy','icon':'▣','color':'#4264be','steps':[{'type':'hotkey','keys':['CTRL','C']}]},
 {'id':'paste','label':'Paste','icon':'▤','color':'#4264be','steps':[{'type':'hotkey','keys':['CTRL','V']}]},
 {'id':'save','label':'Save','icon':'↓','color':'#397b62','steps':[{'type':'hotkey','keys':['CTRL','S']}]},
 {'id':'undo','label':'Undo','icon':'↶','color':'#9252af','steps':[{'type':'hotkey','keys':['CTRL','Z']}]},
 {'id':'desktop','label':'Desktop','icon':'▥','color':'#384766','steps':[{'type':'hotkey','keys':['WIN','D']}]},
 {'id':'explorer','label':'Explorer','icon':'□','color':'#384766','steps':[{'type':'hotkey','keys':['WIN','E']}]},
 {'id':'web','label':'Google','icon':'◎','color':'#397b62','steps':[{'type':'url','url':'https://www.google.com'}]},
 {'id':'selectcopy','label':'Select + Copy','icon':'▣+','color':'#247e89','steps':[{'type':'hotkey','keys':['CTRL','A']},{'type':'delay','ms':150},{'type':'hotkey','keys':['CTRL','C']}]}]}]
if not CONFIG.exists(): CONFIG.write_text(json.dumps(DEFAULT,ensure_ascii=False,indent=2),encoding='utf-8')
VK={'CTRL':0x11,'SHIFT':0x10,'ALT':0x12,'WIN':0x5B,'ENTER':0x0D,'ESC':0x1B,'TAB':9,'SPACE':32,'BACKSPACE':8,'DELETE':46,'UP':38,'DOWN':40,'LEFT':37,'RIGHT':39,'VOLUME_MUTE':0xAD,'VOLUME_DOWN':0xAE,'VOLUME_UP':0xAF,'MEDIA_NEXT':0xB0,'MEDIA_PREV':0xB1,'MEDIA_PLAY':0xB3}
VK.update({chr(i):i for i in range(48,58)});VK.update({chr(i):i for i in range(65,91)});VK.update({'F'+str(i):0x6F+i for i in range(1,13)})
def load():
    pages=json.loads(CONFIG.read_text(encoding='utf-8-sig'))
    if not isinstance(pages,list) or not 1<=len(pages)<=20: raise ValueError('1-20 pages required')
    seen=set()
    for p in pages:
        if not isinstance(p['name'],str) or len(p['buttons'])>64: raise ValueError('Invalid page')
        for b in p['buttons']:
            if not isinstance(b['id'],str) or b['id'] in seen or not b['id']: raise ValueError('Duplicate or invalid ID')
            seen.add(b['id'])
            if not all(isinstance(b.get(k),str) for k in ('label','icon','color')): raise ValueError('Invalid button')
            if not 1<=len(b['steps'])<=12: raise ValueError('1-12 steps required')
            for s in b['steps']:
                t=s['type']
                if t=='hotkey' and (not 1<=len(s['keys'])<=5 or any(k not in VK for k in s['keys'])): raise ValueError('Invalid keys')
                elif t=='app' and (not isinstance(s['args'],list) or not s['args'] or not all(isinstance(x,str) for x in s['args'])): raise ValueError('Invalid app')
                elif t=='url' and not s['url'].startswith(('https://','http://')): raise ValueError('Invalid URL')
                elif t=='delay' and not 0<=int(s['ms'])<=2000: raise ValueError('Invalid delay')
                elif t not in ('hotkey','app','url','delay'): raise ValueError('Invalid step')
    return pages
def execute(b):
    for s in b['steps']:
        t=s['type']
        if t=='hotkey':
            codes=[VK[k] for k in s['keys']]
            for v in codes: ctypes.windll.user32.keybd_event(v,0,1 if v in (0x5B,0xAD,0xAE,0xAF,0xB0,0xB1,0xB3,37,38,39,40,46) else 0,0)
            try: time.sleep(.045)
            finally:
                for v in reversed(codes): ctypes.windll.user32.keybd_event(v,0,3 if v in (0x5B,0xAD,0xAE,0xAF,0xB0,0xB1,0xB3,37,38,39,40,46) else 2,0)
        elif t=='app': subprocess.Popen(s['args'],shell=False)
        elif t=='url': webbrowser.open(s['url'])
        elif t=='delay': time.sleep(int(s['ms'])/1000)
logs=queue.Queue(); lock=threading.Lock(); action_lock=threading.Lock(); nonces={}
class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup(); self.connection.settimeout(5)
    def log_message(self,*args): pass
    def reply(self,code,data):
        raw=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        try:
            ip=ipaddress.ip_address(self.client_address[0])
            if not (ip.is_private or ip.is_loopback): return self.reply(403,{'error':'LAN only'})
            n=int(self.headers.get('Content-Length','0'))
            if not 1<=n<=4096: return self.reply(400,{'error':'Invalid size'})
            body=self.rfile.read(n)
            stamp=self.headers.get('X-Time',''); nonce=self.headers.get('X-Nonce','');sig=self.headers.get('X-Signature','')
            if abs(time.time()-int(stamp))>120 or len(nonce)!=36: return self.reply(401,{'error':'Clock or nonce invalid'})
            expected=hmac.new(key.encode(),(self.path+'\n'+stamp+'\n'+nonce+'\n').encode()+body,hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig,expected): return self.reply(401,{'error':'Pairing key invalid'})
            with lock:
                now=time.time()
                for k in list(nonces):
                    if now-nonces[k]>240: del nonces[k]
                if nonce in nonces: return self.reply(409,{'error':'Replay'})
                if len(nonces)>5000: return self.reply(429,{'error':'Rate limited'})
                nonces[nonce]=now
            pages=load()
            if self.path=='/deck':
                return self.reply(200,{'name':socket.gethostname(),'pages':[{'name':p['name'],'buttons':[{k:b[k] for k in ('id','label','icon','color')} for b in p['buttons']]} for p in pages]})
            if self.path!='/action': return self.reply(404,{'error':'Unknown endpoint'})
            data=json.loads(body); bid=data.get('id')
            b=next((b for p in pages for b in p['buttons'] if b['id']==bid),None)
            if not b: return self.reply(404,{'error':'Unknown button'})
            with action_lock: execute(b)
            logs.put('OK '+b['label'])
            self.reply(200,{'ok':True,'label':b['label']})
        except (ValueError,KeyError,TypeError) as e: self.reply(400,{'error':str(e)[:180]})
        except Exception as e:
            logs.put('Error: '+str(e));self.reply(500,{'error':'PC action failed'})
def addresses():
    try: return ', '.join(sorted(set(x[4][0] for x in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET) if not x[4][0].startswith('127.'))))
    except OSError: return 'Use ipconfig'
def gui():
    global key
    root=tk.Tk();root.title('TACTEVIO • PC Companion');root.geometry('650x480')
    style=ttk.Style();style.theme_use('clam')
    wrap=ttk.Frame(root,padding=20);wrap.pack(fill='both',expand=True)
    ttk.Label(wrap,text='TACTEVIO / PC',font=('Segoe UI',22,'bold')).pack(anchor='w')
    ttk.Label(wrap,text='Connect your Android device on the same trusted Wi-Fi network.').pack(anchor='w',pady=8)
    ttk.Label(wrap,text='PC IPv4: '+addresses()+'    Port: '+str(PORT)).pack(anchor='w')
    ttk.Label(wrap,text='Pairing key (keep private):').pack(anchor='w',pady=(12,0))
    token=tk.StringVar(value=key);ttk.Entry(wrap,textvariable=token,state='readonly',width=48).pack(anchor='w',fill='x')
    def copy():
        root.clipboard_clear();root.clipboard_append(key)
    ttk.Button(wrap,text='Copy pairing key',command=copy).pack(anchor='w',pady=4)
    status=tk.StringVar(value='Stopped');ttk.Label(wrap,textvariable=status,font=('Segoe UI',12,'bold')).pack(anchor='w',pady=8)
    state={'server':None}
    def start():
        if state['server']:return
        try:
            load();srv=ThreadingHTTPServer(('0.0.0.0',PORT),Handler);srv.daemon_threads=True
            state['server']=srv;threading.Thread(target=srv.serve_forever,daemon=True).start();status.set('Running • LAN port '+str(PORT))
        except Exception as e:messagebox.showerror('Start failed',str(e))
    def stop():
        srv=state['server']
        if srv:srv.shutdown();srv.server_close();state['server']=None
        status.set('Stopped')
    def rotate():
        global key
        stop();key=secrets.token_hex(16);KEYFILE.write_text(key,encoding='ascii');token.set(key)
    def check():
        try:load();messagebox.showinfo('Deck','Configuration valid. Sync on Android.')
        except Exception as e:messagebox.showerror('Invalid deck',str(e))
    bar=ttk.Frame(wrap);bar.pack(fill='x')
    for label,fn in [('Start',start),('Stop',stop),('Edit deck',lambda:os.startfile(CONFIG)),('Validate',check),('New key',rotate)]:ttk.Button(bar,text=label,command=fn).pack(side='left',padx=2)
    log=tk.Text(wrap,height=8,state='disabled',bg='#151c29',fg='#e3eafa');log.pack(fill='both',expand=True,pady=12)
    def tick():
        while not logs.empty():
            log.configure(state='normal');log.insert('end',time.strftime('%H:%M:%S')+'  '+logs.get()+'\n');log.see('end');log.configure(state='disabled')
        root.after(250,tick)
    def close():stop();root.destroy()
    root.protocol('WM_DELETE_WINDOW',close);tick();root.mainloop()
if __name__=='__main__':
    if '--check' in sys.argv: print('Deck valid:',sum(len(p['buttons']) for p in load()),'buttons')
    else: gui()
