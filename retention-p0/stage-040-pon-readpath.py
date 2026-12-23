#!/usr/bin/env python3
"""Only 040MF single-board fixed source. Stage checked init scripts, no device commands."""
from pathlib import Path
import argparse,hashlib,subprocess
p=argparse.ArgumentParser();p.add_argument('tree',type=Path);a=p.parse_args()
r=Path(__file__).resolve().parent;feed=a.tree/'feeds/pon_userspace'
def sha(b):return hashlib.sha256(b).hexdigest()
items=[
 ('airoha-ponctl','pon.init','pon-init-v7.sh','137708c9a0c44c61cfd0aa1d4f1297a9971b0b0f06a938535bd2547255acecd8','2e87451f2fd3bc6f6c2ee540c438707a0422d45ae03a4bd1da62e6410ce4d43c','1','2','389443399d5d749301d4e9076c32a13ab514ef1eb09e4a613eabd4d9733bc164'),
 ('airoha-pon-daemons','airoha-pond.init','airoha-pond-init-v7.sh','a4b3676b8f66ba46e563dbe637f24c7b6231829d409736702a3b753c011c0989','ff2e1b012815bcc2eae31fff3b32585722f0ec419695e9b05630bbbf51f8cafe','5','6','e5e2a451e83006283f610fa54a71cf7c32bb6d774813ae4633339d59c1050825'),
]
for pkg,name,new,oldhash,mkhash,oldver,newver,newhash in items:
 f=feed/pkg/'files'/name;m=feed/pkg/'Makefile';newfile=r/new
 assert sha(f.read_bytes())==oldhash,(pkg,'unexpected PON init')
 assert sha(m.read_bytes())==mkhash,(pkg,'unexpected package recipe')
 assert sha(newfile.read_bytes())==newhash,(pkg,'unexpected new source')
 old=m.read_text();marker='PKG_RELEASE:='+oldver+'\n'
 assert old.count(marker)==1
 # Change version when source changes. Do not mutate unrelated fields.
 f.write_bytes(newfile.read_bytes());m.write_text(old.replace(marker,'PKG_RELEASE:='+newver+'\n'))
 subprocess.run(['sh','-n',f],check=True)
 print('PASS fixed source and release bump',pkg,newver,sha(f.read_bytes()))
