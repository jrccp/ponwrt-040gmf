from pathlib import Path
import sys
def read(p):
 d={}
 for line in Path(p).read_text().splitlines():
  if not line.strip():continue
  k,v=line.split();assert k not in d,k;d[k]=v
 return d
base=read(sys.argv[1]);new=read(sys.argv[2]);bad=0
for k,v in base.items():
 if new.get(k)!=v:bad=1;print('BLOCK changed core contract',k,v,new.get(k,'MISSING'))
 else:print('PASS unchanged core contract',k,v)
if bad:sys.exit(1)
print('TOTAL unchanged core contracts',len(base),'; direct UCI, no converter; actual same-board effect still mandatory')
