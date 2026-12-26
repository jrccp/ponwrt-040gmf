#!/usr/bin/env python3
"""Run backend through its actual rpcd list/call entry with isolated UCI and RPC mocks."""
import json, os, pathlib, shlex, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
script=(ROOT/'root/usr/libexec/rpcd/jrccp.multidial').read_text()
mock=r'''#!/usr/bin/env -S python3 -S
import json,os,pathlib,sys,shlex
args=sys.argv[1:]; base=pathlib.Path(os.environ["MD_CONF"])
while args and args[0].startswith("-"):
    arg=args.pop(0)
    if arg=="-c": base=pathlib.Path(args.pop(0))
    elif arg in ("-P","-t","-C"): args.pop(0)
def get(p):
    return json.loads((base/p).read_text())
def save(p,d):
    (base/p).write_text(json.dumps(d,sort_keys=True))
def lookup(k):
    bits=k.split("."); d=get(bits[0])
    s=d[bits[1]]
    return s[".type"] if len(bits)==2 else s[bits[2]]
def command(cmd,token):
    key,val=token.split("=",1) if "=" in token else (token,None)
    bits=key.split("."); p,s=bits[:2]; d=get(p)
    if cmd=="set":
        if len(bits)==2: d[s]={".type":val}
        else: d[s][bits[2]]=val
    elif cmd=="delete":
        if len(bits)==2: d.pop(s)
        else: d[s].pop(bits[2])
    elif cmd=="add_list": d[s].setdefault(bits[2],[]).append(val)
    elif cmd=="del_list":
        d[s][bits[2]].remove(val)
    save(p,d)
try:
    op=args[0]
    if op=="show":
        p=args[1]
        for s,v in get(p).items():
            print(p+"."+s+"="+v[".type"])
            for k,x in v.items():
                if k!=".type": print(p+"."+s+"."+k+"="+(" ".join(repr(v) for v in x) if isinstance(x,list) else repr(x)))
    elif op=="get":
        v=lookup(args[1]); print(" ".join(v) if isinstance(v,list) else v)
    elif op=="changes":
        if os.environ.get("MD_PENDING")=="1": print("pending")
    elif op=="batch":
        if os.environ.get("MD_FAIL_BATCH")=="1": sys.exit(1)
        if os.environ.get("MD_BATCH_DIAG")=="1": print("uci: synthetic error (exit 0)",file=sys.stderr);sys.exit(0)
        for l in sys.stdin:
            a=shlex.split(l)
            command(*a)
    elif op=="commit":
        if os.environ.get("MD_FAIL_COMMIT")=="1": sys.exit(1)
    else: sys.exit(1)
except (KeyError,FileNotFoundError,ValueError,IndexError):
    sys.exit(1)
'''
jsonfilter=r'''#!/usr/bin/env -S python3 -S
import json,sys
try:
    val=json.load(sys.stdin)[sys.argv[-1].split(".")[-1]]
    print(json.dumps(val) if not isinstance(val,str) else val)
except (KeyError,ValueError): sys.exit(1)
'''
ubus=r'''#!/bin/sh
case "$*" in *" status") printf '%s\n' '{"up":true}';; *" reload") exit 0;; *) exit 1;; esac
'''
with tempfile.TemporaryDirectory() as d:
    t=Path(d); cfg=t/'config'; cfg.mkdir(); bin=t/'bin'; bin.mkdir(); sysnet=t/'sysnet';sysnet.mkdir(); lock=t/'lock';lock.mkdir()
    for name in ('eth0','eth1','br-lan'):
        x=sysnet/name;x.mkdir();(x/'type').write_text('1')
    (sysnet/'br-lan'/'bridge').mkdir()
    pidof=r'''#!/bin/sh
case "$*" in *dae*|*honk*) [ "$MD_PROXY" = 1 ];; *mwan3*) [ -f "$MD_MARKER" ];; *) exit 1;; esac
'''
    iptables=r'''#!/bin/sh
[ -f "$MD_MARKER" ]
'''
    mv=r'''#!/bin/sh
case "$*" in *"/.jrccp-md-mwan3"*) [ "$MD_FAIL_MV" != 1 ] || exit 1;; esac
exec /bin/mv "$@"
'''
    for name,contents in {'uci':mock,'jsonfilter':jsonfilter,'ubus':ubus,'pidof':pidof,'iptables':iptables,'ip6tables':iptables,'mv':mv}.items():
        p=bin/name;p.write_text(contents);p.chmod(0o755)
    fw=t/'firewall-reload';fw.write_text('#!/bin/sh\nexit 0\n');fw.chmod(0o755)
    mwan=t/'mwan';mwan.write_text('''#!/bin/sh
case "$1" in
  enabled) [ -f "$MD_MARKER.enabled" ];;
  start|restart) [ "$MD_FAIL_START" != 1 ] && touch "$MD_MARKER";;
  stop) [ "$MD_FAIL_STOP" != 1 ] && rm -f "$MD_MARKER";;
  enable) touch "$MD_MARKER.enabled";;
  disable) rm -f "$MD_MARKER.enabled";;
  *) exit 1;;
esac
''');mwan.chmod(0o755)
    reject=t/'proxy';reject.write_text('#!/bin/sh\nexit 1\n');reject.chmod(0o755)
    runner=t/'rpc';runner.write_text(script.replace('/etc/config',str(cfg)).replace('/sys/class/net',str(sysnet)).replace('/var/lock/jrccp-multidial',str(lock/'jrccp-multidial')).replace('/etc/init.d/firewall',str(fw)).replace('/etc/init.d/mwan3',str(mwan)).replace('/var/run/jrccp-mwan3.active',str(t/'marker')).replace('/var/run/jrccp-multidial-preview',str(t/'preview')).replace('/var/run/jrccp-md-token.',str(t/'token.')).replace('/var/run/uci',str(t/'override')).replace('/etc/init.d/dae',str(reject)).replace('/etc/init.d/honk',str(reject)))
    secret="synthetic'quote \\ a"
    network={
        'wan':{'.type':'interface','proto':'pppoe','device':'eth0','username':'fixture-user','password':secret},
        'lan':{'.type':'interface','proto':'static','device':'br-lan'},
        'bad':{'.type':'interface','proto':'pppoe','device':'br-lan','username':'fixture-user'},
        'dhcpwan':{'.type':'interface','proto':'dhcp','device':'eth1'}
    }
    firewall={'a':{'.type':'zone','name':'lan','network':['lan','bad']},'b':{'.type':'zone','name':'wan','network':['wan','dhcpwan']}}
    def put(p,val): (cfg/p).write_text(json.dumps(val,sort_keys=True))
    def get(p): return json.loads((cfg/p).read_text())
    factory={'globals':{'.type':'globals','mmx_mask':'0x3F00','rt_table_lookup':['500']}}
    for i,w in enumerate(['wan']+[f'jrccp_md_w{n}' for n in range(2,9)]):
        factory[w]={'.type':'interface','enabled':'0','family':'ipv4','initial_state':'offline','reliability':'1','track_ip':['1.1.1.1','9.9.9.9']}
        factory[f'dial{i}']={'.type':'member','interface':w,'metric':'1','weight':'1'}
    factory['pppoe_balanced']={'.type':'policy','last_resort':'default','use_member':[f'dial{i}' for i in range(8)]}
    factory['lan_balanced']={'.type':'rule','family':'ipv4','src_iface':'lan','dest_ip':'0.0.0.0/0','use_policy':'pppoe_balanced'}
    put('network',network);put('firewall',firewall);put('mwan3',factory)
    env={**os.environ,'PATH':str(bin)+':'+os.environ['PATH'],'MD_CONF':str(cfg),'MD_MARKER':str(t/'marker')}
    def call(*args, payload=None,pending=False,fail_batch=False,fail_commit=False,proxy=False,fail_start=False,fail_stop=False,fail_mv=False,batch_diag=False):
        e={**env,'MD_PENDING':'1' if pending else '0','MD_FAIL_BATCH':'1' if fail_batch else '0','MD_FAIL_COMMIT':'1' if fail_commit else '0','MD_PROXY':'1' if proxy else '0','MD_FAIL_START':'1' if fail_start else '0','MD_FAIL_STOP':'1' if fail_stop else '0','MD_FAIL_MV':'1' if fail_mv else '0','MD_BATCH_DIAG':'1' if batch_diag else '0'}
        r=subprocess.run(['sh',str(runner),*args],input=json.dumps(payload) if payload is not None else '',text=True,capture_output=True,env=e,check=True)
        assert secret not in r.stdout and 'fixture-user' not in r.stdout and secret not in r.stderr,r
        result=json.loads(r.stdout)
        print('RPC',args[-1],result.get('error',result.get('warning','ok')),flush=True)
        return result
    assert call('list')=={'status':{},'preview':{'wan':'','count':0,'balance':False},'apply':{'wan':'','count':0,'balance':False,'preview':''}}
    assert call('call','status')['candidates']==[{'name':'wan','device':'eth0','up':True}]
    assert call('call','status')['sessions']==[]
    assert call('call','apply',payload={'wan':'wan','count':9})['error']=='INVALID_COUNT'
    assert call('call','apply',payload={'wan':'bad','count':2})['error']=='INVALID_WAN'
    assert call('call','apply',payload={'wan':'dhcpwan','count':2})['error']=='INVALID_WAN'
    assert call('call','apply',payload={'wan':'wan; echo bad','count':2})['error']=='INVALID_WAN'
    assert call('call','apply',payload={'wan':'wan','count':2},pending=True)['error']=='PENDING_UCI'
    assert call('call','apply',payload={'wan':'wan','count':2},fail_batch=True)['error']=='UCI_BATCH_FAILED'
    assert call('call','apply',payload={'wan':'wan','count':2},fail_commit=True)['error']=='UCI_COMMIT_FAILED'
    assert call('call','apply',payload={'wan':'wan','count':2},batch_diag=True)['error']=='UCI_BATCH_FAILED'
    assert get('network')==network and get('firewall')==firewall
    assert call('call','apply',payload={'wan':'wan','count':3})=={'ok':True,'changed':True}
    result=get('network'); f=get('firewall')
    for k,v in network.items(): assert result[k]==v
    assert result['jrccp_md_w2']['password']==secret
    assert result['jrccp_md_w2']['defaultroute']=='1'
    assert result['jrccp_md_w2']['ip4table']=='500'
    assert result['jrccp_md_w2']['peerdns']=='0'
    assert result['jrccp_md_w2']['ipv6']=='0'
    assert result['jrccp_md_d2']['ifname']=='eth0'
    assert result['jrccp_md_d2']['type']=='macvlan'
    assert f['a']==firewall['a']
    assert set(f['b']['network'])=={'wan','dhcpwan','jrccp_md_w2','jrccp_md_w3'}
    assert len(call('call','status')['sessions'])==2
    assert call('call','apply',payload={'wan':'wan','count':2})['ok']
    assert 'jrccp_md_w3' not in get('network')
    assert 'jrccp_md_w3' not in get('firewall')['b']['network']
    assert call('call','apply',payload={'wan':'','count':1})['ok']
    assert get('network')==network and get('firewall')==firewall
    assert call('call','apply',payload={'wan':'','count':1})=={'ok':True,'changed':False}
    result=get('network');result['jrccp_md_w2']={'.type':'interface','proto':'dhcp'};put('network',result)
    assert call('call','apply',payload={'wan':'wan','count':2})['error']=='NAME_CONFLICT'
    assert get('network')==result and get('firewall')==firewall
    put('network',network)
    def snap(): return [get(p) for p in ('network','firewall','mwan3')]
    def plan(w,n,b,**kw): return call('call','preview',payload={'wan':w,'count':n,'balance':b},**kw)
    def execute(w,n,b,p,**kw): return call('call','apply',payload={'wan':w,'count':n,'balance':b,'preview':p},**kw)
    begin=snap()
    assert call('call','status')['balancing'] is False
    assert execute('wan',2,True,'')['error']=='PREVIEW_REQUIRED'
    assert plan('wan',1,True)['error']=='INVALID_BALANCE'
    assert plan('wan',2,True,proxy=True)['error']=='PROXY_ACTIVE'
    assert snap()==begin
    p=plan('wan',2,True); assert p['ok'] and p['scope']=='lan-ipv4-per-connection' and snap()==begin
    changed=get('mwan3');changed['globals']['logging']='1'; put('mwan3',changed)
    assert execute('wan',2,True,p['preview'])['error']=='PREVIEW_STALE'
    put('mwan3',factory)
    p=plan('wan',2,True); os.utime(t/'preview',(0,0))
    assert execute('wan',2,True,p['preview'])['error']=='PREVIEW_EXPIRED'
    edited=get('mwan3');edited['dial2']['weight']='2';put('mwan3',edited)
    assert plan('wan',2,True)['error']=='MWAN3_CONFLICT'
    put('mwan3',factory);edited=get('mwan3');edited['globals']['mmx_mask']='0x0F00';put('mwan3',edited)
    assert plan('wan',2,True)['error']=='MWAN3_GLOBALS'
    put('mwan3',factory)
    p=plan('wan',2,True); assert execute('wan',2,True,p['preview'],fail_mv=True)['error']=='WRITE_FAILED'
    assert snap()==begin
    p=plan('wan',2,True); assert execute('wan',2,True,p['preview'],fail_batch=True)['error']=='UCI_BATCH_FAILED'
    assert snap()==begin
    p=plan('wan',2,True); r=execute('wan',2,True,p['preview']); assert r=={'ok':True,'changed':True},r
    m=get('mwan3');assert m['wan']['enabled']=='1' and m['jrccp_md_w2']['enabled']=='1'
    assert m['jrccp_md_bal']['use_member']==['jrccp_md_m1','jrccp_md_m2']
    assert m['jrccp_md_m1']['metric']=='1' and m['jrccp_md_m2']['weight']=='1'
    assert 'dial0' not in m and get('network')['wan']==network['wan']
    assert call('call','status')['balancing'] is True
    assert execute('wan',2,True,p['preview'])['error']=='PREVIEW_REQUIRED'
    assert call('call','apply',payload={'wan':'wan','count':2})['error']=='INVALID_BALANCE'
    m['foreign']={'.type':'interface','enabled':'0','family':'ipv4'};put('mwan3',m)
    old=snap(); assert plan('wan',3,True)['error']=='MWAN3_CONFLICT' and snap()==old
    p=plan('wan',2,False);assert p['ok'],p
    prior=snap();r=execute('wan',2,False,p['preview'],fail_stop=True)
    assert r['error']=='MWAN3_STOP_FAILED' and snap()==prior and call('call','status')['balancing'],r
    p=plan('wan',2,False);assert p['ok'],p
    assert execute('wan',2,False,p['preview'])['ok']
    assert get('mwan3')=={'globals':factory['globals'],'foreign':m['foreign']}
    assert call('call','status')['balancing'] is False
    p=plan('',1,False); assert execute('',1,False,p['preview'])['ok']
    assert get('network')==network and get('firewall')==firewall
    put('mwan3',factory);p=plan('wan',2,True)
    r=execute('wan',2,True,p['preview'],fail_start=True);assert r['warning']=='MWAN3_START_UNCONFIRMED',r
    assert call('call','status')['balance_configured'] is True and not call('call','status')['balance_active']
    p=plan('',1,False);assert execute('',1,False,p['preview'])['ok']
    put('mwan3',factory); n=dict(network);n['primary']=n.pop('wan');put('network',n)
    f=json.loads(json.dumps(firewall));f['b']['network']=['primary','dhcpwan'];put('firewall',f)
    p=plan('primary',8,True);assert p['ok'],p
    r=execute('primary',8,True,p['preview']);assert r['ok'],r
    m=get('mwan3');assert 'wan' not in m and m['primary']['enabled']=='1'
    assert len(m['jrccp_md_bal']['use_member'])==8 and len(call('call','status')['sessions'])==7
    p=plan('',1,False);assert execute('',1,False,p['preview'])['ok']
    assert get('network')==n and get('firewall')==f
    print('PASS RPC legacy, 1/2/3/8 sessions, non-wan primary, owner-only removal, stale/replayed preview, no secret output, foreign preservation, proxy refusal, runtime failure and explicit enable/disable.')
