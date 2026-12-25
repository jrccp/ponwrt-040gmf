#!/usr/bin/env python3
"""Host fixtures exercise the actual runtime helper, no system firewall operations."""
from pathlib import Path
import os,subprocess,tempfile
src=(Path(__file__).resolve().parent/'jrccp-proxy-offload').read_text()
with tempfile.TemporaryDirectory() as t:
    d=Path(t); bin=d/'bin';bin.mkdir(); mark=d/'marker'; flow=d/'flow'; ct=d/'conntrack'; count=d/'reloads'; fail=d/'fail'; active=d/'active'; bad=d/'bad'; prog=d/'helper'
    fwuc=d/'fw4.uc';fwuc.write_text('jrccp-proxy-policy.active\n')
    def script(n,s):
        p=bin/n;p.write_text(s);p.chmod(0o755);return p
    nft=script('nft','#!/bin/sh\n[ ! -e "$T/bad" ] || { echo invalid; exit 0; }\nif [ -f "$T/flow" ]; then echo \'{"nftables":[{"metainfo":{"json_schema_version":1}},{"flowtable":{"name":"ft"}}]}\'; else echo \'{"nftables":[{"metainfo":{"json_schema_version":1}}]}\'; fi\n')
    jf=script('jsonfilter','''#!/usr/bin/env python3
import sys,json
try:
 d=json.load(open(sys.argv[sys.argv.index('-i')+1])); e=sys.argv[sys.argv.index('-e')+1]
 if e=='@.nftables[0].metainfo.json_schema_version': print(d['nftables'][0]['metainfo']['json_schema_version'])
 elif e=='@.nftables[*].flowtable.name':
  a=[x['flowtable']['name'] for x in d['nftables'] if 'flowtable' in x]; print('\\n'.join(a)) if a else None; sys.exit(0 if a else 1)
 else: sys.exit(2)
except Exception: sys.exit(2)
''')
    fw=script('fw4','#!/bin/sh\nprintf "reload\\n" >> "$T/reloads"\n[ ! -e "$T/fail" ] || exit 1\nrm -f "$T/flow"\n')
    ubus=script('ubus','#!/bin/sh\n[ ! -e "$T/active" ] || { echo \'{"dae":{"instances":{}}}\'; exit 0; }; echo "{}"\n')
    script('pidof','#!/bin/sh\n[ -e "$T/active" ]\n');script('logger','#!/bin/sh\nexit 0\n');script('sleep','#!/bin/sh\nexit 0\n')
    replacements={'PATH=/usr/sbin:/usr/bin:/sbin:/bin':f'PATH={bin}:/usr/sbin:/usr/bin:/sbin:/bin','/var/run/jrccp-proxy-policy.active':str(mark),'/var/run/fw4.lock':str(d/'fwlock'),'/var/lock/jrccp-proxy-core.lock':str(d/'corelock'),'/usr/bin/util-linux-flock':'/usr/bin/flock','/sbin/fw4':str(fw),'/usr/share/ucode/fw4.uc':str(fwuc),'/usr/sbin/nft':str(nft),'/usr/bin/jsonfilter':str(jf),'/proc/net/nf_conntrack':str(ct),'/bin/ubus':str(ubus),'/sys/class/net/dae0':str(d/'dae0'),'/var/run/netns/daens':str(d/'daens'),'/var/run/jrccp-mwan3.active':str(d/'mwan')}
    for a,b in replacements.items():src=src.replace(a,b)
    # Guard source verification checks the literal marker path.
    fwuc.write_text(src.split('grep -F \'',1)[1].split("'",1)[0]+'\n')
    prog.write_text(src); env=dict(os.environ,T=str(d))
    def run(mode):return subprocess.run(['sh',str(prog),mode],env=env,capture_output=True,text=True).returncode
    def reset():
        for p in (mark,flow,count,fail,active,bad,d/'dae0',d/'daens',d/'mwan'):
            p.unlink(missing_ok=True)
        ct.write_text('tcp [ASSURED]\n')
    reset(); assert run('block')==0 and mark.exists() and not count.exists(); print('PASS already-safe block skips reload')
    reset();flow.touch();assert run('block')==0 and mark.exists() and not flow.exists() and count.exists();print('PASS active routed/bridge flowtable removed through normal fw4 reload')
    reset();flow.touch();fail.touch();assert run('block')!=0 and mark.exists();print('PASS reload failure fails closed')
    reset();bad.touch();assert run('block')!=0 and mark.exists();print('PASS malformed nft JSON fails closed')
    reset();ct.write_text('tcp [HW_OFFLOAD]\n');assert run('block')!=0 and mark.exists();print('PASS hardware conntrack residue fails closed')
    reset();ct.write_text('tcp [OFFLOAD]\n');assert run('block')!=0 and mark.exists();print('PASS software conntrack residue fails closed')
    reset();ct.unlink();assert run('block')!=0 and mark.exists();print('PASS unavailable conntrack fails closed')
    reset();mark.touch();active.touch();assert run('restore')!=0 and mark.exists();print('PASS active engine cannot unblock')
    reset();mark.touch();(d/'dae0').touch();assert run('restore')!=0 and mark.exists();print('PASS shared device residue cannot unblock')
    reset();mark.touch();assert run('restore')==0 and not mark.exists() and count.exists();print('PASS explicit safe restore preserves UCI and reloads normally')
    reset();mark.touch();fail.touch();assert run('restore')!=0 and mark.exists();print('PASS failed restore re-marks conservative policy')
    assert run('arbitrary')!=0;print('PASS fixed action whitelist')
print('12 OpenONU proxy/offload runtime state-machine fixtures passed; real target NPU/flowtable concurrency pending')
