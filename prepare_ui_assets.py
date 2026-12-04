from pathlib import Path
import json
from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QImage,QPainter
from PyQt6.QtSvg import QSvgRenderer
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image,ImageDraw
root=Path(__file__).resolve().parent;assets=root/'assets';icons=assets/'icons';svgdir=assets/'svg';icons.mkdir(exist_ok=True);svgdir.mkdir(exist_ok=True)
data=json.loads((assets/'basil.json').read_text('utf-8'))
for name,item in data['icons'].items():
    if not name.endswith(('-outline','-solid')):continue
    body=item['body'].replace('currentColor','#F4F5F7')
    w=item.get('width',data.get('width',24));h=item.get('height',data.get('height',24))
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{body}</svg>'
    (svgdir/(name+'.svg')).write_text(svg,encoding='utf-8')
    renderer=QSvgRenderer(QByteArray(svg.encode()))
    if not renderer.isValid():raise ValueError(name)
    image=QImage(96,96,QImage.Format.Format_ARGB32);image.fill(Qt.GlobalColor.transparent);p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing);renderer.render(p);p.end()
    if not image.save(str(icons/(name+'.png'))):raise RuntimeError(name)
for style,weight in [('Regular',400),('SemiBold',600),('Bold',700)]:
    f=TTFont(assets/'Inter-variable.ttf');instantiateVariableFont(f,{'wght':weight,'opsz':14},inplace=True,updateFontNames=True);f.save(assets/('Inter-'+style+'.ttf'))
import subprocess,sys
subprocess.run([sys.executable,str(root/'generate_brand_assets.py')],check=True)
(assets/'NOTICE.txt').write_text('Basil icons by Craftwork, CC BY 4.0: https://creativecommons.org/licenses/by/4.0/\\nSource: https://github.com/iconify/icon-sets/blob/master/json/basil.json\\nReference: https://svgicons.com/icon-set/basil-svg-icons\\nChanges: recolored and rasterized to PNG; TACTEVIO app mark is separate original vector artwork.\\nInter by The Inter Project Authors, SIL Open Font License 1.1; see Inter-OFL.txt. Static weights instantiated from Google Fonts variable font.\\n',encoding='utf-8')
print('Basil PNG:',len(list(icons.glob('*.png'))),'Inter:',[p.name for p in assets.glob('Inter-*.ttf')])
