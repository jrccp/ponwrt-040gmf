#!/usr/bin/env python3
"""Snapshot old same-build APK bytes, remove only stale Vantage app r1 APKs, compare all others."""
from pathlib import Path
import hashlib,json,re,sys
mode,bins,snapshot=sys.argv[1:];bins,snapshot=Path(bins),Path(snapshot)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def files():
    return {str(p.relative_to(bins)):digest(p) for p in bins.rglob('*.apk') if p.is_file() and not p.is_symlink()}
def target(path,release):
    name=Path(path).name
    return bool(re.fullmatch(r'(?:luci-app-vantage|luci-i18n-vantage-(?!theme-)[A-Za-z0-9_-]+)-1\.4\.1-r'+str(release)+r'\.apk',name))
if mode=='before':
    old=files()
    selected=[p for p in old if target(p,1)]
    assert any(p.endswith('luci-app-vantage-1.4.1-r1.apk') for p in selected)
    assert any(p.endswith('luci-i18n-vantage-zh-cn-1.4.1-r1.apk') for p in selected)
    assert not any(target(p,2) for p in old)
    snapshot.write_text(json.dumps(old,sort_keys=True,indent=2))
    for p in selected:
        (bins/p).unlink()
        print('removed stale exact Vantage app payload',p,old[p])
elif mode=='after':
    old=json.loads(snapshot.read_text());new=files()
    old_v={p for p in old if target(p,1)}
    new_v={p for p in new if target(p,2)}
    assert not any(target(p,1) for p in new),'vulnerable old Vantage app APK leaked'
    assert {p.replace('-1.4.1-r1.apk','-1.4.1-r2.apk') for p in old_v}==new_v,(old_v,new_v)
    unrelated_before={p:h for p,h in old.items() if p not in old_v}
    unrelated_after={p:h for p,h in new.items() if p not in new_v}
    assert unrelated_before==unrelated_after,('unexpected unrelated binary changes',[(p,h,unrelated_after.get(p)) for p,h in unrelated_before.items() if unrelated_after.get(p)!=h][:10],sorted(set(unrelated_after)-set(unrelated_before))[:10])
    print('PASS unrelated same-build APK byte identity',len(unrelated_before),'Vantage changed only')
    for p in sorted(new_v):print('new exact Vantage APK',p,new[p])
else:raise SystemExit('mode before|after')
