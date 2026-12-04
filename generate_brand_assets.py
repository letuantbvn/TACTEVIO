"""Reproducible TACTEVIO application mark: touch, direction, control."""
from pathlib import Path
from PIL import Image,ImageDraw
root=Path(__file__).resolve().parent
assets=root/'assets'
svg='''<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512"><rect x="16" y="16" width="480" height="480" rx="116" fill="#111827"/><rect x="18" y="18" width="476" height="476" rx="114" fill="none" stroke="#344762" stroke-width="4"/><path d="M126 148H386M256 148V370M164 277L256 370L348 277" fill="none" stroke="#82C5FF" stroke-width="38" stroke-linecap="round" stroke-linejoin="round"/><circle cx="256" cy="148" r="20" fill="#F4F8FF"/></svg>'''
(assets/'tactevio.svg').write_text(svg,'utf-8')
# Render at 4x, then antialias down. Same geometry as SVG.
scale=4;im=Image.new('RGBA',(512*scale,512*scale));d=ImageDraw.Draw(im)
def box(a):return tuple(int(x*scale) for x in a)
d.rounded_rectangle(box((16,16,496,496)),radius=116*scale,fill='#111827',outline='#344762',width=4*scale)
def path(points,width,color):
    d.line([(x*scale,y*scale) for x,y in points],fill=color,width=width*scale,joint='curve')
    for x,y in points:d.ellipse(box((x-width/2,y-width/2,x+width/2,y+width/2)),fill=color)
path([(126,148),(386,148)],38,'#82C5FF')
path([(256,148),(256,370)],38,'#82C5FF')
path([(164,277),(256,370),(348,277)],38,'#82C5FF')
d.ellipse(box((236,128,276,168)),fill='#F4F8FF')
im=im.resize((512,512),Image.Resampling.LANCZOS)
im.save(assets/'app.png')
im.save(assets/'app.ico',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
dest=root/'android_res'/'drawable-nodpi';im.resize((192,192),Image.Resampling.LANCZOS).save(dest/'tactevio.png')
old=dest/'streamdesk.png'
if old.exists():old.unlink()
print('TACTEVIO artwork generated: SVG, PNG, Windows ICO, Android PNG')
