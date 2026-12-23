#!/usr/bin/env python3
from pathlib import Path
import tempfile,tarfile,io,subprocess,os
sh=Path(os.environ.get('JRCCP_ARCHIVE_HELPER', str(Path(__file__).resolve().parent/'archive-guard.sh')))
with tempfile.TemporaryDirectory() as t:
 r=Path(t)
 def make(name,entries,kind="w:gz"):
  p=r/name
  with tarfile.open(p,kind) as f:
   for path,k in entries:
    i=tarfile.TarInfo(path);i.mode=0o600
    if k=="f":data=b"synthetic test\n";i.size=len(data);f.addfile(i,io.BytesIO(data))
    elif k=="d":i.type=tarfile.DIRTYPE;i.mode=0o700;f.addfile(i)
    elif k=="l":i.type=tarfile.SYMTYPE;i.linkname="/etc/";f.addfile(i)
    elif k=="h":i.type=tarfile.LNKTYPE;i.linkname="etc/config/network";f.addfile(i)
    elif k=="samba":i.type=tarfile.SYMTYPE;i.linkname="/var/etc/smb.conf";f.addfile(i)
    else:raise ValueError(k)
  return p
 ok=[("etc","d"),("etc/config","d"),("etc/config/network","f"),("etc/config/wireless","f"),("etc/uci-defaults","d"),("etc/uci-defaults/10_disable_services","f"),("etc/jrccp-retention","d"),("etc/jrccp-retention/service-intent.v1","f"),("etc/config","d")]
 cases=[("good.tar.gz",ok,True),("old-boot.tar.gz",ok+[("etc/init.d/boot","f")],False),("old-hook.tar.gz",ok+[("etc/uci-defaults/99_fake","f")],False),("old-rc.tar.gz",ok+[("etc/rc.d/S99foo","l")],False),("escape.tar.gz",ok+[("../outside","f")],False),("inner-escape.tar.gz",ok+[("etc/config/../old","f")],False),("absolute.tar.gz",ok+[("/etc/outside","f")],False),("symlink.tar.gz",ok+[("etc/config/link","l")],False),("hardlink.tar.gz",ok+[("etc/config/link","h")],False),("ambiguous-marker.tar.gz",ok+[("etc/config/a -> b","f")],False),("duplicate.tar.gz",ok+[("etc/config/network","f")],False),("old-state.tar.gz",ok+[("etc/jrccp-retention/boot-state.v1","f")],False),("old-lease.tar.gz",ok+[("var/run/usbip-control-v4/owned","f")],False),("tmp-state.tar.gz",ok+[("tmp/work","f")],False),("old-rpcd-code.tar.gz",ok+[("usr/share/rpcd/old.uc","f")],False),("no-network.tar.gz",[("etc/config/wireless","f")],False),("collision.tar.gz",ok+[("etc/config/wireless/child","f")],False),("backslash.tar.gz",ok+[("etc/config/foo\\bar","f")],False),("newline.tar.gz",ok+[("etc/config/foo\nbar","f")],False),("literal-question.tar.gz",ok+[("etc/config/foo?bar","f")],False),("tab.tar.gz",ok+[("etc/config/foo\tbar","f")],False),("utf8-valid.tar.gz",ok+[("etc/nikki/profiles/中文 合成.yaml","f")],True)]
 for name,entries,expected in cases:
  p=make(name,entries)
  res=subprocess.run(["sh","-c",'. "$1"; jrccp_validate_archive "$2" gzip',"--",str(sh),str(p)])
  assert (res.returncode==0)==expected,(name,res.returncode,expected)
  print("PASS",name,"accepted" if expected else "rejected")
 p=make("valid.tar",ok,"w")
 res=subprocess.run(["sh","-c",'. "$1"; jrccp_validate_archive "$2" plain',"--",str(sh),str(p)])
 assert res.returncode==0;print("PASS plain tar accepted")
 p=r/"badzip.tar.gz";p.write_bytes((r/"good.tar.gz").read_bytes()[:-8])
 res=subprocess.run(["sh","-c",'. "$1"; jrccp_validate_archive "$2" gzip',"--",str(sh),str(p)])
 assert res.returncode!=0;print("PASS truncated gzip rejected")
 for name,entries,board,expected in [
    ("samba-stock-233",ok+[("etc/samba/smb.conf","samba")],"jdcloud,re-cs-02",True),
    ("samba-stock-040",ok+[("etc/samba/smb.conf","samba")],"nokia,xg-040g-mf-ubi",False),
    ("samba-wrong-target",ok+[("etc/samba/smb.conf","l")],"jdcloud,re-cs-02",False),
    ("samba-link-child",ok+[("etc/samba/smb.conf","samba"),("etc/samba/smb.conf/child","f")],"jdcloud,re-cs-02",False),
 ]:
  p=make(name+".tar.gz",entries)
  res=subprocess.run(["sh","-c",'. "$1"; jrccp_validate_archive "$2" gzip "$3"',"--",str(sh),str(p),board])
  assert (res.returncode==0)==expected,(name,res.returncode,expected)
  print("PASS",name,"accepted" if expected else "rejected")
 print("28 archive acceptance path/type tests; archive listing backend follows PATH")

