"""Generate checksums for the signed current PC and Android release."""
from pathlib import Path
import release_security as R
d=Path(__file__).resolve().parent/'dist'
m=R.verify(d/'release_v402.json')
assert m['version']==R.VERSION
names=[r['name'] for r in m['files'].values()]+['TACTEVIO_Setup_v'+m['version']+'.exe','release_v402.json','release_v402.sig']
(d/'SHA256SUMS.txt').write_text(''.join(f'{R.digest(d/n)}  {n}\n' for n in sorted(names)),encoding='ascii')
print('TACTEVIO SHA256SUMS.txt generated')
