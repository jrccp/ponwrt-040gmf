#!/usr/bin/env python3
"""Read-only offline two-snapshot compare. Explicit user data path list, not a
migration engine. No private contents printed, no file modification.
Snapshots must represent same new image with same approved optional packages.
"""
from pathlib import Path,PurePosixPath
import hashlib,os,stat,sys,re
def data_paths(p):
 out=set()
 for s in Path(p).read_text().splitlines():
  if not s.strip():continue
  q=PurePosixPath(s)
  assert not q.is_absolute() and '..' not in q.parts and s not in out
  # Firmware code and old init links can never be included as explicit user data
  banned=('bin/','sbin/','lib/','usr/bin/','usr/sbin/','usr/lib/','usr/libexec/','usr/share/rpcd/','usr/share/ucode/','usr/share/luci/','etc/init.d/','etc/rc.d/','etc/uci-defaults/','etc/board.d/','etc/hotplug.d/','etc/rc.button/')
  assert not s.startswith(banned),s
  assert s.startswith(('etc/','www/luci-static/argon/background/','www/luci-static/argon/branding/')),s
  out.add(s)
 return out
def snapshot(root):
 rt=Path(root);result={}
 for base,ds,fs in os.walk(rt,followlinks=False):
  rp=Path(base).relative_to(rt)
  if rp==Path('.'):
   ds[:]=[x for x in ds if x not in ('proc','sys','dev','tmp','run','overlay')]
  for name in [*ds,*fs]:
   p=Path(base)/name;rel=str(p.relative_to(rt))
   if rel.startswith(('var/run/','var/lock/','var/log/','var/tmp/')):continue
   st=p.lstat();mode=stat.S_IMODE(st.st_mode)
   if p.is_symlink():result[rel]=('symlink',mode,os.readlink(p))
   elif p.is_file():result[rel]=('file',mode,hashlib.sha256(p.read_bytes()).hexdigest())
   elif p.is_dir():continue
   else:result[rel]=('special',mode,st.st_rdev)
 return result
fresh,retained,allowed=Path(sys.argv[1]),Path(sys.argv[2]),data_paths(sys.argv[3]);a,b=snapshot(fresh),snapshot(retained)
# State differences are allowed only for links freshly generated to identical
# new init scripts, never copied old executable links. Explicit old intent file.
intent={}
if len(sys.argv)>4:
 for line in Path(sys.argv[4]).read_text().splitlines():
  if not line.strip():continue
  svc,state=line.split()
  assert re.fullmatch(r'[A-Za-z0-9_.+-]+',svc) and state in ('enabled','disabled') and svc not in intent
  intent[svc]=state
def valid_core_link(tree,path,svc):
 f=tree.get(path)
 return f is not None and f[0]=='symlink' and f[2] in ('../init.d/'+svc,'/etc/init.d/'+svc)
def allow_service_delta(path):
 q=re.fullmatch(r'etc/rc.d/[SK][0-9]{2}([A-Za-z0-9_.+-]+)',path)
 if not q:return False
 svc=q[1]
 if svc not in intent:return False
 init='etc/init.d/'+svc
 if init not in a or a.get(init)!=b.get(init) or a[init][0]!='file':return False
 if path in a and not valid_core_link(a,path,svc):return False
 if path in b and not valid_core_link(b,path,svc):return False
 return (intent[svc]=='enabled' and path in b) or (intent[svc]=='disabled' and path not in b)
extra=[]
for p in sorted(a.keys()|b.keys()):
 if a.get(p)==b.get(p):continue
 if allow_service_delta(p):print('SERVICE-STATE',p);continue
 # User data allowlist cannot authorize special or link replacement. Verified
 # signed same-build optional packages must already be in both snapshots.
 if p in allowed and (p not in a or a[p][0]=='file') and (p not in b or b[p][0]=='file'):
  print('DATA',p);continue
 extra.append(p);print('BLOCK unexpected retained delta',p)
for svc,state in intent.items():
 found=[p for p in b if re.fullmatch(r'etc/rc.d/S[0-9]{2}'+re.escape(svc),p)]
 if ((state=='enabled') != bool(found)) or any(not valid_core_link(b,p,svc) for p in found):
  extra.append(svc);print('BLOCK inaccurate service state',svc)
if extra:sys.exit(1)
print('PASS system paths identical; only explicit regular user data differences permitted')
