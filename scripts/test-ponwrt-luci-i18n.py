#!/usr/bin/env python3
"""Use real pinned PO compiler outputs for path tests; mock only the future APK transport."""
import importlib.util, pathlib, shutil, subprocess, sys, tempfile
p=pathlib.Path(__file__).resolve().with_name('audit-ponwrt-luci-i18n.py')
spec=importlib.util.spec_from_file_location('gate',p); gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
catalogs=pathlib.Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as t:
    t=pathlib.Path(t)
    root=t/'root';bins=t/'bin'; root.mkdir();bins.mkdir()
    keys=root/'etc/apk/keys';keys.mkdir(parents=True);(keys/'fixture.pub').write_text('fixture')
    manifest=t/'manifest'; manifest.write_text(''.join(f'luci-i18n-{n}-zh-cn 1.0-r1\n' for n in gate.APPS))
    good={'adguardhome':(catalogs/'adguardhome.zh-cn.lmo').read_bytes(),'ttyd':(catalogs/'ttyd.zh-cn.lmo').read_bytes()}
    rel=pathlib.Path('usr/lib/lua/luci/i18n')
    for n,v in good.items():
        target=root/rel/(n+'.zh-cn.lmo');target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(v)
        (bins/f'luci-i18n-{n}-zh-cn-1.0-r1.apk').write_bytes(b'fixture')
    verified=[]
    def run(args,check):
        assert check and args[1:4]==['--keys-dir',str(keys),'--no-network']
        apk=pathlib.Path(args[-1]); n=next(n for n in gate.APPS if '-'+n+'-' in apk.name)
        if args[4]=='verify':
            if mode=='bad_signature':raise subprocess.CalledProcessError(1,args)
            verified.append(apk)
        elif args[4]=='extract':
            assert apk in verified and args[5]=='--destination','extraction before signature'
            d=pathlib.Path(args[6])/rel;d.mkdir(parents=True,exist_ok=True)
            if mode!='missing_payload':(d/(n+'.zh-cn.lmo')).write_bytes(good[n]+(b'x' if mode=='payload_mismatch' else b''))
        else:assert False,args
    def check(label,expected,change=None):
        global mode
        mode=label
        verified.clear()
        if change:change()
        try:gate.audit(root,manifest,'fake-apk',bins,invoke=run); passed=True
        except (AssertionError,subprocess.CalledProcessError):passed=False
        assert passed==expected,(label,passed)
        print('PASS',label,expected)
    # Actual catalogs at actual pinned package destination reproduce old false-negative.
    for n in gate.APPS:
        assert not list((root/'www/luci-static/resources').glob('**/i18n/'+n+'.zh-cn.lmo'))
        assert gate.read_lmo(root,n)[1]==good[n]
    check('good',True)
    check('bad_signature',False)
    check('payload_mismatch',False)
    check('missing_payload',False)
    f=root/rel/'adguardhome.zh-cn.lmo'
    check('empty',False,lambda:f.write_bytes(b''))
    f.write_bytes(good['adguardhome'])
    check('wrong_directory',False,f.unlink)
    f.write_bytes(good['adguardhome'])
    check('tampered_installed',False,lambda:f.write_bytes(b'tampered'))
    f.write_bytes(good['adguardhome'])
    check('symlink',False,lambda:(f.unlink(),f.symlink_to(catalogs/'adguardhome.zh-cn.lmo')))
    f.unlink();f.write_bytes(good['adguardhome'])
    check('missing_manifest_package',False,lambda:manifest.write_text('luci-i18n-ttyd-zh-cn 1.0-r1\n'))
print('PASS nine positive/negative source-level cases; signature cryptography and actual firmware equality MUST run in CI.')
