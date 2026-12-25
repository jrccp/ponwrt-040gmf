#!/usr/bin/env python3
"""Regression using synthetic proc and command fixtures; never signals host processes."""
from pathlib import Path
import json
import subprocess
import tempfile
import os
import fcntl

ROOT=Path(__file__).resolve().parents[1]
C=ROOT/'src/proxy-switch.c'
SH=ROOT/'root/usr/libexec/rpcd/jrccp.proxyswitch'
PASS=0

def check(condition, label):
    global PASS
    assert condition,label
    PASS+=1
    print('PASS',label)

def run(argv, **kwargs):
    return subprocess.run([str(a) for a in argv],capture_output=True,text=True,**kwargs)

def executable(path, body):
    path.write_text(body)
    path.chmod(0o755)

with tempfile.TemporaryDirectory(prefix='jrccp-proxy-switch-') as d:
    t=Path(d); proc=t/'proc'; proc.mkdir(); lock=t/'life.lock'
    helper=t/'process-helper'
    subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-DJRCCP_SWITCH_TEST',
                    f'-DPROC_ROOT="{proc}"',f'-DCORE_LOCK="{lock}"',str(C),'-o',str(helper)],check=True)
    production=t/'production'
    subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror',str(C),'-o',str(production)],check=True)
    # Production helper includes pidfd syscalls and excludes test strings.
    check(b'mock signal' not in production.read_bytes(),'no mock signal function in compiled production helper')
    def fakeproc(pid, exe, args):
        p=proc/str(pid); p.mkdir(); (p/'exe').symlink_to(exe)
        (p/'cmdline').write_bytes(b'\0'.join(x.encode() for x in args)+b'\0')
    fakeproc(101,'/usr/bin/dae',['/usr/bin/dae','run','-c','/etc/dae/config.dae'])
    fakeproc(102,'/usr/bin/dae',['/usr/bin/dae','check'])
    fakeproc(103,'/usr/bin/dae-helper',['dae','run'])
    fakeproc(104,'/usr/bin/honk-core',['/usr/bin/honk-core','--config','/etc/honk/config.dae'])
    fakeproc(105,'/usr/bin/honk-core (deleted)',['honk-core','--config=/etc/honk/config.dae'])
    fakeproc(106,'/usr/bin/daed',['daed','run'])
    fakeproc(107,'/usr/bin/honk-core',['honk-core','reload'])
    check(run([helper,'count','dae']).stdout.strip()=='1','exact DAE run, not checker or similarly named process')
    check(run([helper,'count','honk']).stdout.strip()=='2','Honk exact daemon args including deleted original image')
    check(run([helper,'count','daed']).stdout.strip()=='1','legacy service detected read-only')
    x=run([helper,'term','dae'])
    check(x.returncode==0 and x.stderr.strip()=='mock signal 15 pid 101','TERM only to target daemon')
    x=run([helper,'kill','honk'])
    check(x.returncode==0 and set(x.stderr.splitlines())=={'mock signal 9 pid 104','mock signal 9 pid 105'},'KILL only exact honk daemons')
    check(run([helper,'kill','daed']).returncode==2 and run([helper,'kill','sh']).returncode==2,'legacy and arbitrary target rejected')
    check(run([helper,'lock']).stdout.strip()=='free','missing lock read-only, no file created')
    check(not lock.exists(),'lock probe does not create missing lock')
    with lock.open('w') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        check(run([helper,'lock']).stdout.strip()=='busy','held lifetime lock is detected')
        fcntl.flock(f,fcntl.LOCK_UN)
    check(run([helper,'lock']).stdout.strip()=='free','released lock detected')

    # Shell RPC fixture. Rewrite only literal path constants in a test copy.
    fixture=t/'fixture'; fixture.mkdir(); init=fixture/'init'; init.mkdir()
    state=fixture/'state'; state.mkdir(); log=fixture/'calls.log'
    bindir=fixture/'bin'; bindir.mkdir()
    for n in ('dae','honk-core'): executable(bindir/n,'#!/bin/sh\nexit 0\n')
    common=f'export FIXTURE={fixture}\n'
    executable(fixture/'helper', '#!/bin/sh\n'+common+r'''
log="$FIXTURE/calls.log"; state="$FIXTURE/state"
case "$1" in
 count) cat "$state/$2.count";;
 lock) cat "$state/lock";;
 term|kill)
    echo "$1:$2" >> "$log"
    [ "$(cat "$state/signal_fail")" != yes ] || exit 3
    if [ "$1" = kill ] || [ "$(cat "$state/term_clears")" = yes ]; then echo 0 > "$state/$2.count"; fi;;
 *) exit 2;;
esac
''')
    executable(fixture/'ubus', '#!/bin/sh\n'+common+r'''
n="$(printf '%s' "$4" | sed -n 's/.*"name":"\([a-z]*\)".*/\1/p')"
case "$n" in dae|honk) ;;*) exit 2;; esac
if [ "$3" = list ]; then
 case "$(cat "$FIXTURE/state/$n.reg")" in
  no) echo '{}';;
  yes) printf '{"%s":{"instances":{}}}\n' "$n";;
  *) exit 1;;
 esac
elif [ "$3" = delete ]; then
 echo "delete:$n" >> "$FIXTURE/calls.log"
 [ "$(cat "$FIXTURE/state/delete_fail")" != yes ] || exit 1
 echo no > "$FIXTURE/state/$n.reg"
else exit 2; fi
''')
    # Fixed restore helper; simulated result, never invokes firewall or UCI.
    restore_body = '#!/bin/sh\n'+common+r'''
[ "$1" = restore ] && [ "$#" = 1 ] || exit 2
echo restore >> "$FIXTURE/calls.log"
case "$(cat "$FIXTURE/state/offload_result")" in
 success) rm -f "$FIXTURE/policy";;
 stale) :;;
 failure) exit 1;;
 *) exit 2;;
esac
'''
    executable(fixture/'offload',restore_body)
    executable(fixture/'uci', '#!/bin/sh\necho 1\n')
    executable(fixture/'timeout', '#!/bin/sh\nif [ "$1" = -k ]; then shift 2; fi\nshift\nexec "$@"\n')
    for n in ['dae','honk']:
        executable(init/n, '#!/bin/sh\n'+common+f'n={n}\n'+r'''
case "$1" in
 enabled) exit 0;;
 stop)
   echo "stop:$n" >> "$FIXTURE/calls.log"
   case "$(cat "$FIXTURE/state/stop_mode")" in
    clear) echo 0 > "$FIXTURE/state/$n.count"; echo no > "$FIXTURE/state/$n.reg";;
    orphan) echo no > "$FIXTURE/state/$n.reg";;
    registered) :;;
   esac;;
 *) exit 2;;
esac
''')
    shell=SH.read_text()
    paths={'HELPER':fixture/'helper','UBUS':fixture/'ubus','UCI':fixture/'uci',
           'FLOCK':Path('/usr/bin/flock'),'TIMEOUT':fixture/'timeout',
           'OPLOCK':fixture/'op.lock','INITDIR':init,'BINDIR':bindir,'NS':fixture/'ns',
           'LINK':fixture/'link','MWAN':fixture/'mwan','OFFLOAD':fixture/'offload','POLICY':fixture/'policy'}
    import re
    for n,v in paths.items():
        shell,nsub=re.subn(r'(?m)^'+n+r'=.*$',n+'='+str(v),shell)
        assert nsub==1
    shell=shell.replace('sleep 1','sleep 0.01')
    rpc=fixture/'rpc'; executable(rpc,shell)
    def setup(**kw):
        vals={'dae.count':1,'honk.count':0,'daed.count':0,'dae.reg':'yes',
              'honk.reg':'no','lock':'free','stop_mode':'clear','term_clears':'yes',
              'signal_fail':'no','delete_fail':'no','offload_result':'success'}
        vals.update(kw)
        for k,v in vals.items(): (state/k).write_text(str(v)+'\n')
        for p in [fixture/'ns',fixture/'link',fixture/'mwan',fixture/'policy']:
            if p.exists(): p.unlink()
        log.write_text('')
    def rpc_call(method):
        x=run([rpc,'call',method],input='{}\n')
        assert x.returncode==0,x
        return json.loads(x.stdout)
    def calls(): return log.read_text().splitlines()
    setup(**{'dae.count':0,'dae.reg':'no'})
    check(rpc_call('status')['honk_installed']=='yes','installed Honk reported')
    (bindir/'honk-core').unlink()
    check(rpc_call('status')['honk_installed']=='unknown','partial Honk install reported unknown')
    saved=(init/'honk').read_text(); (init/'honk').unlink()
    check(rpc_call('status')['honk_installed']=='no' and rpc_call('status')['ready'],'optional absent Honk reported accurately')
    check(rpc_call('force_honk')['code']=='component_missing' and calls()==[],'absent Honk cannot execute force operation')
    executable(init/'honk',saved); executable(bindir/'honk-core','#!/bin/sh\nexit 0\n')
    setup()
    x=rpc_call('stop_dae')
    check(x['ok'] and x['state']['ready'] and calls()==['stop:dae'],'normal stop clears only DAE and marks ready')
    check(x['state']['dae_autostart']=='yes' and x['state']['dae_permit']=='yes','permit/autostart preserved and visible')
    setup(stop_mode='orphan',**{'honk.count':1,'honk.reg':'yes','lock':'busy'})
    x=rpc_call('stop_dae')
    check(not x['ok'] and x['code']=='force_required' and calls()==['stop:dae'],'normal stop does not signal orphan')
    x=rpc_call('force_dae')
    check(x['ok'] and calls()==['stop:dae','stop:dae','term:dae'] and x['state']['honk_count']==1 and not x['state']['ready'],'force TERM only target, other core unchanged, not ready')
    setup(stop_mode='registered',term_clears='no')
    x=rpc_call('stop_dae')
    check(x['code']=='force_required' and 'delete:dae' not in calls(),'normal stop cannot delete registered service')
    x=rpc_call('force_dae')
    check(x['ok'] and calls()==['stop:dae','stop:dae','delete:dae','term:dae','kill:dae'],'force verifies target procd deletion before TERM then KILL')
    setup(stop_mode='registered',delete_fail='yes')
    x=rpc_call('force_dae')
    check(not x['ok'] and x['code']=='procd_registered' and calls()==['stop:dae','delete:dae'],'refuse signals while procd registered')
    setup(stop_mode='registered',**{'dae.reg':'unknown'})
    x=rpc_call('force_dae')
    check(not x['ok'] and calls()==['stop:dae'],'unknown procd prevents deletion and force')
    setup(stop_mode='orphan',signal_fail='yes')
    x=rpc_call('force_dae')
    check(not x['ok'] and x['code']=='signal_failed' and calls()==['stop:dae','term:dae'],'safe signal failure does not fall back or KILL')
    setup(**{'dae.count':0,'dae.reg':'no','honk.count':1,'honk.reg':'yes'})
    x=rpc_call('force_honk')
    check(x['ok'] and calls()==['stop:honk'],'Honk action does not touch DAE')
    setup(**{'dae.count':0,'dae.reg':'no'})
    (fixture/'ns').touch()
    check(not rpc_call('status')['ready'],'stale daens blocks switch indication')
    (fixture/'ns').unlink(); (fixture/'link').touch()
    check(not rpc_call('status')['ready'],'stale dae0 blocks switch indication')
    (fixture/'link').unlink(); (fixture/'mwan').touch()
    check(not rpc_call('status')['ready'],'MWAN3 marker blocks switch indication')
    (fixture/'mwan').unlink(); (state/'lock').write_text('busy\n')
    check(not rpc_call('status')['ready'],'busy shared lifetime lock blocks switch indication')
    setup(**{'dae.count':'bad','dae.reg':'no'})
    check(not rpc_call('status')['ready'] and rpc_call('status')['dae_count']==-1,'unknown process count fail closed')
    setup()
    check(not rpc_call('reboot')['ok'] and calls()==[],'non-allowlisted RPC rejected')
    # The restore action is separate and only calls the fixed helper.
    setup(**{'dae.count':0,'dae.reg':'no'})
    x=rpc_call('status')
    check(x['offload_policy']=='normal' and x['offload_helper'] is True,'no marker describes normal configured policy, not measured offload')
    x=rpc_call('restore_offload')
    check(x['ok'] and x['code']=='already_normal' and calls()==[],'no repeated firewall reload without protection marker')
    (fixture/'policy').touch()
    check(rpc_call('status')['offload_policy']=='blocked' and calls()==[],'marker displayed read-only')
    x=rpc_call('restore_offload')
    check(x['ok'] and x['code']=='restored' and x['state']['offload_policy']=='normal' and calls()==['restore'],'ready restore calls fixed helper and verifies marker absence')
    setup(**{'dae.count':0,'dae.reg':'no','offload_result':'failure'})
    (fixture/'policy').touch()
    x=rpc_call('restore_offload')
    check(not x['ok'] and x['code']=='restore_failed' and x['state']['offload_policy']=='blocked' and calls()==['restore'],'helper failure does not claim restoration')
    setup(**{'dae.count':0,'dae.reg':'no','offload_result':'stale'})
    (fixture/'policy').touch()
    x=rpc_call('restore_offload')
    check(not x['ok'] and x['code']=='restore_unverified' and x['state']['offload_policy']=='blocked' and calls()==['restore'],'success exit with remaining marker is unverified')
    setup()
    (fixture/'policy').touch()
    x=rpc_call('restore_offload')
    check(not x['ok'] and x['code']=='restore_not_ready' and calls()==[],'active DAE blocks restore without helper call')
    x=rpc_call('stop_dae')
    check(x['ok'] and (fixture/'policy').exists() and calls()==['stop:dae'],'successful stop never automatically restores')
    setup(**{'dae.count':0,'dae.reg':'no','honk.count':1,'honk.reg':'yes'})
    (fixture/'policy').touch()
    check(rpc_call('restore_offload')['code']=='restore_not_ready' and calls()==[],'active Honk blocks restore')
    setup(**{'dae.count':0,'dae.reg':'no','honk.reg':'unknown'})
    (fixture/'policy').touch()
    check(rpc_call('restore_offload')['code']=='restore_not_ready' and calls()==[],'unknown procd state blocks restore')
    setup(**{'dae.count':0,'dae.reg':'no','lock':'busy'})
    (fixture/'policy').touch()
    check(rpc_call('restore_offload')['code']=='restore_not_ready' and calls()==[],'busy lifetime lock blocks restore')
    setup(**{'dae.count':0,'dae.reg':'no'})
    (fixture/'ns').touch(); (fixture/'policy').touch()
    check(rpc_call('restore_offload')['code']=='restore_not_ready' and calls()==[],'residue blocks restore')
    setup(**{'dae.count':0,'dae.reg':'no'})
    (fixture/'policy').touch()
    (fixture/'offload').unlink()
    x=rpc_call('restore_offload')
    check(not x['ok'] and x['code']=='offload_missing' and x['state']['offload_helper'] is False and calls()==[],'absent helper fails closed')
    executable(fixture/'offload',restore_body)
    acl=json.loads((ROOT/'root/usr/share/rpcd/acl.d/luci-app-jrccp-proxy-switch.json').read_text())
    methods=json.loads(run([rpc,'list']).stdout)
    check(set(methods)=={'status','stop_dae','stop_honk','force_dae','force_honk','restore_offload'} and
          acl['luci-app-jrccp-proxy-switch']['read']['ubus']['jrccp.proxyswitch']==['status'] and
          set(acl['luci-app-jrccp-proxy-switch']['write']['ubus']['jrccp.proxyswitch'])==set(methods)-{'status'},
          'narrow status/read vs fixed stop/write ACL')
print(f'{PASS} regression checks passed')
