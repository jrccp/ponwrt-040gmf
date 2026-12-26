#!/usr/bin/env python3
"""Verify exact Chinese LMO install path and identical, authenticated APK payload."""
from pathlib import Path
import hashlib
import subprocess
import sys
import tempfile

APPS=('adguardhome','ttyd')

def read_lmo(root,app):
    relative=Path('usr/lib/lua/luci/i18n')/(app+'.zh-cn.lmo')
    path=root/relative
    assert path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root.resolve()),('wrong LMO path or link',app,relative)
    data=path.read_bytes()
    assert data,('empty LMO',app,relative)
    return relative,data

def audit(root,manifest,apk,bins,invoke=subprocess.run):
    root,manifest,apk,bins=map(Path,(root,manifest,apk,bins))
    pkgs={}
    for x in manifest.read_text().splitlines():
        words=x.split()
        if len(words)>=2:
            assert words[0] not in pkgs,('duplicate manifest package',words[0])
            pkgs[words[0]]=words[1]
    keys=root/'etc/apk/keys'
    assert keys.is_dir() and any(p.is_file() for p in keys.iterdir()),'missing FIT APK trust key'
    fixed=[str(apk),'--keys-dir',str(keys),'--no-network']
    for app in APPS:
        n='luci-i18n-'+app+'-zh-cn'
        assert n in pkgs,('missing manifest package',n)
        version=pkgs[n]
        found=[p for p in bins.rglob(n+'-'+version+'.apk') if p.is_file()]
        assert len(found)==1,('absent/ambiguous same-build APK',n,version,found)
        package=found[0]
        relative,installed=read_lmo(root,app)
        # Production path uses the compiled target APK tool, actual FIT key,
        # network disabled, and never extracts before verification succeeds.
        invoke(fixed+['verify',str(package)],check=True)
        with tempfile.TemporaryDirectory() as tmp:
            unpacked=Path(tmp)
            invoke(fixed+['extract','--destination',str(unpacked),str(package)],check=True)
            relative2,expected=read_lmo(unpacked,app)
            assert relative2==relative and installed==expected,('signed payload mismatch',n,version)
        print('PASS official Chinese actual FIT + signature + exact signed APK payload',n,version,len(installed),hashlib.sha256(installed).hexdigest(),hashlib.sha256(package.read_bytes()).hexdigest())
if __name__=='__main__':
    audit(*sys.argv[1:])
