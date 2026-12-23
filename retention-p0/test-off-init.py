#!/usr/bin/env python3
"""Execute exact upstream init OFF-path functions with mock UCI/procd only.
Never executes a daemon, modifies /etc or starts a real service.
"""
from pathlib import Path
import hashlib,subprocess
H=Path(__file__).resolve().parent/"pinned-source"
cases=[
 ("dae","753db2db1d3f8c0ab97df6cdd0559bb2482330d9d37e5b8fac521fc4337482ef","start_service",1),
 ("honk","a62bb671cb900b52c7e1f822eb9c1c6971564fac78aac7b404a799e0e9aeb227","boot",0),
 ("agh","dfd5c3cbffbb3026d32061f3a91d253a6654f7b5d943195a8a861d93ad0ef51c","start_service",1),
 ("nikki","254aeee772cb4bbe298c21dfb0c9c76774b5a96b155fdd1dc7cdef120927e39a","start_service",0),
 ("lucky","371fda345ba6ec716e45f6457104b71d7539b729270cb85f4d68aed5b0a25019","start_instance synthetic-section",0),
]
mock=r'''
extra_command(){ :; }
config_load(){ :; }
config_get_bool(){ [ "$1" = enabled ] || exit 91; enabled=0; }
uci_validate_section(){ enabled=0; return 0; }
uci(){ printf '0\n'; }
prepare_files(){ :; }
log(){ :; }
logger(){ :; }
start(){ printf 'UNEXPECTED_START\n'; exit 99; }
procd_open_instance(){ printf 'UNEXPECTED_PROCD\n'; exit 98; }
'''
for name,digest,entry,expected in cases:
 raw=(H/(name+"-init.sh")).read_bytes()
 assert hashlib.sha256(raw).hexdigest()==digest,(name,"source drift")
 src=raw.decode()
 if name=="nikki":
  line='. "$IPKG_INSTROOT/etc/nikki/scripts/include.sh"'
  assert src.count(line)==1;src=src.replace(line,": # fixture prepare_files/log mocks")
 r=subprocess.run(["sh","-c",mock+"\n"+src+"\n"+entry],text=True,capture_output=True)
 assert r.returncode==expected and "UNEXPECTED" not in r.stdout,(name,r.returncode,r.stdout,r.stderr)
 print("PASS actual pinned",name,"OFF branch avoids service/procd start (mock UCI, no daemon)")
print("PASS OFF-PATH TOTAL 5; exact pinned source, synthetic configuration and process mocks")

