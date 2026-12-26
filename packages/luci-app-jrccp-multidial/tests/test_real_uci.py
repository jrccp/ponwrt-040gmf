#!/usr/bin/env python3
"""Same fixed UCI CLI semantics, synthetic config; never access live devices.
Usage: python3 tests/test_real_uci.py /absolute/path/to/host-uci
Optional second argument: actual FIT backend path (CI can compare source/APK first).
Build the host CLI from the firmware's pinned UCI core sources. Keep all
netifd/firewall/MWAN/proxy and sysfs operations isolated with fixture shims.
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
source=(Path(sys.argv[2]) if len(sys.argv)>2 else ROOT/'root/usr/libexec/rpcd/jrccp.multidial').read_text()
uci=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as d:
    t=Path(d)
    for x in ('config','bin','sysnet','lock','delta','override','bad'):
        (t/x).mkdir()
    cfg=t/'config';bin=t/'bin'
    for name in ('eth0','br-lan'):
        x=t/'sysnet'/name;x.mkdir();(x/'type').write_text('1')
    (t/'sysnet'/'br-lan'/'bridge').mkdir()
    def executable(name,content):
        p=bin/name;p.write_text(content);p.chmod(0o755);return str(p)
    executable('uci','''#!/bin/sh
staged=0; batch=0
for a in "$@"; do
 [ "$a" != -c ] || staged=1
 [ "$a" != batch ] || batch=1
done
if [ "$staged:$batch:$MD_INJECT_BATCH_ERROR" = 1:1:1 ]; then
 { cat; echo 'delete mwan3.nonexistent_fixture_section'; } | "$MD_UCI" "$@"
 exit $?
fi
[ "$staged" = 0 ] || exec "$MD_UCI" "$@"
exec "$MD_UCI" -c "$MD_CONF" -C "$MD_OVERRIDE" -t "$MD_DELTA" "$@"
''')
    executable('jsonfilter','''#!/usr/bin/env python3
import json,sys
try:
 v=json.load(sys.stdin)[sys.argv[-1].split('.')[-1]]
 print(v if isinstance(v,str) else json.dumps(v))
except (KeyError,ValueError): sys.exit(1)
''')
    executable('ubus','''#!/bin/sh
case "$*" in *" status") echo '{"up":true}';; *" reload") exit 0;; *) exit 1;; esac
''')
    executable('mv','''#!/bin/sh
case "$*" in *"/.jrccp-md-mwan3"*) [ "$MD_FAIL_MV" != 1 ] || exit 1;; esac
exec /bin/mv "$@"
''')
    executable('pidof','''#!/bin/sh
case "$*" in *dae*|*honk*) exit 1;; *mwan3*) [ -f "$MD_MARKER" ];; *) exit 1;; esac
''')
    for name in ('iptables','ip6tables'):
        executable(name,'#!/bin/sh\n[ -f "$MD_MARKER" ]\n')
    proxy=executable('proxy','#!/bin/sh\nexit 1\n')
    fw=executable('firewall','#!/bin/sh\nexit 0\n')
    mw=executable('mwan','''#!/bin/sh
case "$1" in
 enabled) [ -f "$MD_MARKER.enabled" ];;
 start|restart) touch "$MD_MARKER";;
 stop) [ "$MD_FAIL_STOP" != 1 ] && rm -f "$MD_MARKER";;
 enable) touch "$MD_MARKER.enabled";;
 disable) rm -f "$MD_MARKER.enabled";;
 *) exit 1;;
esac
''')
    env=dict(os.environ,PATH=str(bin)+':'+os.environ['PATH'],MD_UCI=str(uci),
      MD_CONF=str(cfg),MD_OVERRIDE=str(t/'override'),MD_DELTA=str(t/'delta'),MD_MARKER=str(t/'marker'))
    for old,new in {
      '/etc/config':str(cfg),'/sys/class/net':str(t/'sysnet'),
      '/var/lock/jrccp-multidial':str(t/'lock'/'jrccp-multidial'),
      '/etc/init.d/firewall':fw,'/etc/init.d/mwan3':mw,
      '/var/run/jrccp-mwan3.active':str(t/'marker'),
      '/var/run/jrccp-multidial-preview':str(t/'preview'),
      '/var/run/jrccp-md-token.':str(t/'token.'),
      '/var/run/uci':str(t/'override'),
      '/etc/init.d/dae':proxy,'/etc/init.d/honk':proxy,
    }.items(): source=source.replace(old,new)
    rpc=t/'rpc';rpc.write_text(source)
    def uc(*args,inp=None):
        return subprocess.run([str(uci),'-s','-c',str(cfg),'-C',str(t/'override'),'-t',str(t/'delta'),*args],
          text=True,input=inp,capture_output=True,check=True).stdout.strip()
    secret="synthetic'quote \\ $value"
    (cfg/'network').write_text("config interface 'wan'\n\toption proto 'pppoe'\n\toption device 'eth0'\n\toption username 'fixture-user'\nconfig interface 'lan'\n\toption proto 'static'\n\toption device 'br-lan'\n")
    uc('set','network.wan.password='+secret);uc('commit','network')
    (cfg/'firewall').write_text("config zone 'a'\n\toption name 'lan'\n\tlist network 'lan'\nconfig zone 'b'\n\toption name 'wan'\n\tlist network 'wan'\n")
    template="config globals 'globals'\n\toption mmx_mask '0x3F00'\n\tlist rt_table_lookup '500'\n"
    for i,w in enumerate(['wan']+[f'jrccp_md_w{n}' for n in range(2,9)]):
        template+=f"\nconfig interface '{w}'\n\toption enabled '0'\n\toption family 'ipv4'\n\toption initial_state 'offline'\n\toption reliability '1'\n\tlist track_ip '1.1.1.1'\n\tlist track_ip '9.9.9.9'\n\nconfig member 'dial{i}'\n\toption interface '{w}'\n\toption metric '1'\n\toption weight '1'\n"
    template+="\nconfig policy 'pppoe_balanced'\n\toption last_resort 'default'\n"+''.join(f"\tlist use_member 'dial{i}'\n" for i in range(8))
    template+="\nconfig rule 'lan_balanced'\n\toption family 'ipv4'\n\toption src_iface 'lan'\n\toption dest_ip '0.0.0.0/0'\n\toption use_policy 'pppoe_balanced'\n"
    (cfg/'mwan3').write_text(template)
    uc('set','mwan3.globals.logging=1');uc('commit','mwan3')
    def call(method,inject=False,fail_mv=False,fail_stop=False,**payload):
        p=subprocess.run(['sh',str(rpc),'call',method],text=True,input=json.dumps(payload),capture_output=True,env=dict(env,MD_INJECT_BATCH_ERROR='1' if inject else '0',MD_FAIL_MV='1' if fail_mv else '0',MD_FAIL_STOP='1' if fail_stop else '0'),check=True)
        assert secret not in p.stdout and secret not in p.stderr and 'fixture-user' not in p.stdout
        out=json.loads(p.stdout);print('REAL UCI',method,out.get('error',out.get('warning','ok')),flush=True);return out
    def snap():return [(cfg/x).read_bytes() for x in ('network','firewall','mwan3')]
    def plan(w,n,b):return call('preview',wan=w,count=n,balance=b)
    def apply(w,n,b,p,**kw):return call('apply',wan=w,count=n,balance=b,preview=p,**kw)
    orig=snap();main=uc('-X','show','network.wan');lan=uc('-X','show','firewall.a')
    p=plan('wan',2,True);assert p['ok'] and p['adopt_factory'] and orig==snap(),p
    r=apply('wan',2,True,p['preview'],inject=True);assert r['error']=='UCI_BATCH_FAILED' and snap()==orig,r
    p=plan('wan',2,True);assert p['ok'],p
    r=apply('wan',2,True,p['preview'],fail_mv=True);assert r['error']=='WRITE_FAILED' and snap()==orig,r
    p=plan('wan',2,True);assert p['ok'],p
    r=apply('wan',2,True,p['preview']);assert r=={'ok':True,'changed':True},r
    assert snap()!=orig and uc('-X','show','network.wan')==main and uc('-X','show','firewall.a')==lan
    assert uc('get','network.jrccp_md_w2.password')==secret
    assert uc('get','network.jrccp_md_w2.ip4table')=='500'
    assert uc('get','mwan3.jrccp_md_bal.use_member')=='jrccp_md_m1 jrccp_md_m2'
    assert uc('get','mwan3.jrccp_md_lan.use_policy')=='jrccp_md_bal'
    assert uc('get','mwan3.globals.logging')=='1'
    assert call('status')['balancing'] is True
    assert apply('wan',2,True,p['preview'])['error']=='PREVIEW_REQUIRED'
    same=snap();p=plan('wan',2,True)
    r=apply('wan',2,True,p['preview']);assert r=={'ok':True,'changed':False} and snap()==same,r
    uc('set','mwan3.foreign=interface');uc('set','mwan3.foreign.enabled=0');uc('commit','mwan3')
    prev=snap();assert plan('wan',3,True)['error']=='MWAN3_CONFLICT' and prev==snap()
    uc('set','mwan3.foreign.enabled=1');uc('commit','mwan3')
    prev=snap();assert plan('wan',2,False)['error']=='MWAN3_CONFLICT' and prev==snap()
    uc('set','mwan3.foreign.enabled=0');uc('commit','mwan3')
    p=plan('wan',2,False);assert p['ok'] and p['remove_managed'],p
    prior=snap();r=apply('wan',2,False,p['preview'],fail_stop=True)
    assert r['error']=='MWAN3_STOP_FAILED' and snap()==prior and call('status')['balancing'],r
    p=plan('wan',2,False);assert p['ok'],p
    r=apply('wan',2,False,p['preview'],fail_mv=True)
    assert r['error']=='WRITE_FAILED' and r['managed_runtime_stopped'] and snap()==prior,r
    assert call('status')['balance_configured'] and not call('status')['balance_active']
    p=plan('wan',2,False);assert apply('wan',2,False,p['preview'])['ok']
    assert uc('get','mwan3.foreign.enabled')=='0' and call('status')['balancing'] is False
    p=plan('',1,False);assert apply('',1,False,p['preview'])['ok']
    assert uc('-X','show','network.wan')==main and uc('-X','show','firewall.a')==lan
    assert uc('get','firewall.b.network')=='wan'
    # Non-wan primary and all eight sessions on genuine native UCI.
    uc('rename','network.wan=primary');uc('commit','network')
    uc('del_list','firewall.b.network=wan');uc('add_list','firewall.b.network=primary');uc('commit','firewall')
    (cfg/'mwan3').write_text(template)
    p=plan('primary',8,True);assert p['ok'],p
    r=apply('primary',8,True,p['preview']);assert r['ok'],r
    assert uc('get','mwan3.primary.enabled')=='1'
    assert len(uc('get','mwan3.jrccp_md_bal.use_member').split())==8
    assert len(call('status')['sessions'])==7
    p=plan('',1,False);assert apply('',1,False,p['preview'])['ok']
    assert uc('get','firewall.b.network')=='primary'
    print('PASS fixed native UCI CLI: real commit/snapshots, precise factory adoption, quote/backslash credentials, owner-only exit and preserved foreign config, eight sessions non-wan source.')
