#!/usr/bin/env python3
"""Host fixture: real pinned rc.common enable/boot/start + AGH staged sources.

Only procd transport/jail and network/UCI process state are synthetic. No
device, real root directory, existing configuration, or network is touched.
"""
from pathlib import Path
import os, subprocess, tempfile, sys, hashlib, json, shutil
root=Path(sys.argv[1]).resolve()
pkg=root/'package/wood/adguardhome/files'
native=root/'package/base-files/files'
view=root/'package/wood/luci-app-adguardhome/htdocs/luci-static/resources/view/adguardhome/config.js'
migration=pkg/'jrccp-adguardhome-autostart.defaults'
helper=pkg/'jrccp-agh-web-status'
assert migration.is_file() and helper.is_file()
checks=0
def check(cond,label):
    global checks
    assert cond,label
    checks+=1
    print('PASS',label)
with tempfile.TemporaryDirectory(prefix='openonu-agh-migration-') as td:
    t=Path(td);(t/'etc/rc.d').mkdir(parents=True);(t/'etc/init.d').mkdir();(t/'lib/functions').mkdir(parents=True);(t/'bin').mkdir()
    shutil.copy(native/'etc/rc.common',t/'etc/rc.common')
    shutil.copy(native/'lib/functions.sh',t/'lib/functions.sh')
    shutil.copy(native/'lib/functions/service.sh',t/'lib/functions/service.sh')
    # Use native rc.common verbatim. Only low-level procd transport/UCI and
    # network state are mocked; actual enable creates real fixture symlinks.
    with (t/'lib/functions.sh').open('a') as f:
        f.write(r'''
config_load() { :; }
uci_validate_section() {
    [ "$MODE" != invalid ] || return 1
    enabled="$ENABLED"; config_file="$CFG"; work_dir="$WORK"; user=adguardhome; group=adguardhome
    verbose=0; gc=0; maxprocs=0; memlimit=0; config=""; workdir=""
}
config_list_foreach() { :; }
chown() { :; }
''')
    (t/'lib/functions/procd.sh').write_text(r'''
procd_open_service() { echo "SERVICE_OPEN $*"; }
procd_close_service() { service_triggers; echo SERVICE_CLOSE; }
procd_open_instance() { echo "INSTANCE_OPEN $*"; }
procd_close_instance() { echo INSTANCE_CLOSE; }
procd_set_param() { echo "PARAM $*"; }
procd_append_param() { echo "APPEND $*"; }
procd_add_jail() { echo "JAIL $*"; }
procd_add_jail_mount() { echo "MOUNT $*"; }
procd_add_jail_mount_rw() { echo "MOUNT_RW $*"; }
procd_add_reload_trigger() { echo "RELOAD_TRIGGER $*"; }
procd_add_raw_trigger() { echo "RAW_TRIGGER $*"; }
procd_add_interface_trigger() { echo "IF_TRIGGER $*"; }
procd_running() { [ "$RUNNING" = 1 ]; }
''')
    nw=t/'lib/functions/network.sh';nw.write_text('network_get_ipaddr() { [ "$LAN" = 1 ] || return 1; eval "$1=192.0.2.185"; }\n')
    # OpenONU's pinned native OpenWrt init conditionally enables ujail only
    # when the binary exists. Host fixture has no /sbin/ujail; simulate just
    # target file presence (real native gate separately proves actual jail).
    ujail=t/'sbin-ujail';ujail.write_text('#!/bin/sh\n: # fixture presence only\n');ujail.chmod(0o755)
    data=(pkg/'adguardhome.init').read_text()
    assert data.count("if [ -x '/sbin/ujail' ]; then")==1
    init=t/'etc/init.d/adguardhome';init.write_text(data.replace('/lib/functions/network.sh',str(nw)).replace("'/sbin/ujail'","'"+str(ujail)+"'"));init.chmod(0o755)
    wrapper=t/'bin/agh-init'
    wrapper.write_text(f'#!/bin/sh\nexec sh "{t}/etc/rc.common" "{init}" "$@"\n');wrapper.chmod(0o755)
    for name,data in {
        'uci':'#!/bin/sh\ncase "$*" in "-q get adguardhome.config.enabled") printf "%s\\n" "$ENABLED";; "-q get adguardhome.config.config_file") printf "%s\\n" "$CFG";; "-q get adguardhome.config.config") printf "%s\\n" "$LEGACY";; *) exit 1;; esac\n',
        'logger':'#!/bin/sh\n: # no host syslog\n',
        'netstat':'#!/bin/sh\nprintf "%s\\n" "$LISTEN_ROWS"\n',
        'readlink':'#!/bin/sh\ncase "$1" in /proc/42/exe) printf "%s\\n" "$EXE";; *) /usr/bin/readlink "$@";; esac\n'
    }.items():
        f=t/'bin'/name;f.write_text(data);f.chmod(0o755)
    mig=t/'migrate';mig.write_text(migration.read_text().replace('init=/etc/init.d/adguardhome','init='+str(wrapper)).replace('/lib/functions/network.sh',str(nw)))
    h=t/'web';h.write_text(helper.read_text().replace('/lib/functions/network.sh',str(nw)))
    cfg=t/'cfg/adguardhome.yaml';cfg.parent.mkdir();work=t/'work'
    base={**os.environ,'IPKG_INSTROOT':str(t),'PATH':str(t/'bin')+':'+os.environ['PATH'],'CFG':str(cfg),'WORK':str(work),'ENABLED':'1','MODE':'valid','LAN':'1','RUNNING':'0','LEGACY':'','EXE':'/usr/bin/AdGuardHome','LISTEN_ROWS':''}
    def run(path,*args,**opts):
        return subprocess.run(['sh',str(path),*args],env={**base,**opts},text=True,capture_output=True)
    def links():
        return all((t/'etc/rc.d'/n).is_symlink() for n in ['S19adguardhome','K89adguardhome'])
    def reset():
        for x in (t/'etc/rc.d').glob('*'): x.unlink()
    def assert_launch(p,web=None):
        check(p.returncode==0 and 'INSTANCE_OPEN adguardhome' in p.stdout and 'INSTANCE_CLOSE' in p.stdout,'native rc.common + patched start_service registered instance')
        assert ('--web-addr '+web in p.stdout) if web else '--web-addr' not in p.stdout
        assert 'PARAM user adguardhome' in p.stdout and 'PARAM group adguardhome' in p.stdout and 'PARAM no_new_privs 1' in p.stdout
        assert 'PARAM capabilities /etc/capabilities/adguardhome.json' in p.stdout and 'JAIL adguardhome log procfs' in p.stdout
        assert 'PARAM respawn 3600 10 3' in p.stdout
        assert '--dns' not in p.stdout and '--port 53' not in p.stdout
    # Retained overlay effectively lacks links; native enable restores both.
    cfg.write_text('http:\n  address: 127.0.0.1:8080\ndns:\n  port: 5353\nusers:\n  - name: sentinel\n')
    digest=hashlib.sha256(cfg.read_bytes()).hexdigest()
    p=run(mig);assert_launch(p)
    check(links() and run(wrapper,'enabled').returncode==0,'same boot recovered exact native S19/K89 symlinks using real rc.common')
    check(all(os.readlink(t/'etc/rc.d'/n)=='../init.d/adguardhome' for n in ['S19adguardhome','K89adguardhome']),'native symlink targets preserved')
    check(hashlib.sha256(cfg.read_bytes()).hexdigest()==digest,'retained YAML including DNS/users exact bytes preserved')
    p=run(mig);check(p.returncode==0 and p.stdout=='' and links(),'idempotent: valid links no repeated service start')
    p=run(wrapper,'boot',LAN='0');check('RAW_TRIGGER interface.*.up 5000 /etc/init.d/adguardhome restart' in p.stdout and 'INSTANCE_OPEN' not in p.stdout,'next boot native deferred interface trigger; no premature bind')
    assert_launch(run(wrapper,'start'))
    reset(); p=run(mig,LAN='0');check(links() and 'RAW_TRIGGER interface.*.up' in p.stdout and 'INSTANCE_OPEN' not in p.stdout,'same boot no LAN restores links and registers boot trigger')
    assert_launch(run(wrapper,'start'))
    reset();p=run(mig,RUNNING='1');check(links() and p.stdout=='' ,'already running never restarted; links still restored')
    reset();p=run(mig,ENABLED='0');check(not links() and p.returncode==0 and p.stdout=='','explicit disabled remains disabled')
    reset();p=run(mig,ENABLED='garbage');check(not links() and p.returncode==0,'invalid enabled never forces service')
    reset();p=run(mig,MODE='invalid');check(links() and 'INSTANCE_OPEN' not in p.stdout,'invalid UCI can never open instance; existing native link policy remains')
    # Fresh install first-run, and no-LAN deferral via real init.
    cfg.unlink();reset();p=run(mig,LAN='1');assert_launch(p,'192.0.2.185:8080')
    check(not cfg.exists(),'migration/init fixture never writes YAML or DNS preseed')
    reset(); p=run(mig,LAN='0');check(links() and 'RAW_TRIGGER interface.*.up' in p.stdout and 'INSTANCE_OPEN' not in p.stdout,'fresh missing LAN defers wizard until LAN is ready')
    assert_launch(run(wrapper,'start'), '192.0.2.185:8080')
    # Read-only management endpoint: only canonical http address, exact PID
    # executable match, no user credentials; wildcard produces no firewall change.
    def get(**opts):
        r=run(h,**opts); assert r.returncode==0 and not r.stderr,r; return json.loads(r.stdout)
    s=get();check(s=={'address':'192.0.2.185:8080','source':'wizard','lan_ip':'192.0.2.185','listening':False,'observed_listener':''},'fresh wizard expected LAN endpoint, not claimed listening')
    s=get(LAN='0');check(s['source']=='unknown' and s['address']=='','no LAN unknown rather than wildcard')
    cfg.write_text('http:\n  address: 127.0.0.1:8080\ndns:\n  port: 5353\nusers:\n  - name: secret_sentinel\n')
    row='tcp        0      0 127.0.0.1:8080 0.0.0.0:* LISTEN 42/AdGuardHome'
    s=get(LISTEN_ROWS=row);check(s['address']=='127.0.0.1:8080' and s['listening'] is True and 'secret_sentinel' not in json.dumps(s),'loopback only and exact AGH executable TCP listener confirms, credentials never exported')
    check(get(LISTEN_ROWS=row,EXE='/usr/bin/unrelated')['listening'] is False,'wrong executable never represented as AGH listener')
    cfg.write_text('http:\n  address: "0.0.0.0:8080"\n')
    check(get()['address']=='0.0.0.0:8080','wildcard configured address retained, no automatic widening')
    tcp6='tcp6       0      0 :::8080 :::* LISTEN 42/AdGuardHome'
    observed=get(LISTEN_ROWS=tcp6)
    check(observed['observed_listener']==':::8080' and observed['listening'] is False,'strict known AGH TCP6 wildcard literal, no IPv4 listener inference')
    check(get(LISTEN_ROWS=tcp6,EXE='/usr/bin/unrelated')['observed_listener']=='','unrelated PID never reported as TCP6 AGH listener')

    cfg.write_text('http:\n  address: \'[::1]:8080\'\n')
    check(get()['address']=='[::1]:8080','IPv6 loopback accepted from canonical YAML')
    cfg.write_text('http:\n  address: 192.0.2.185:99999\n')
    check(get()['source']=='unknown','invalid port rejected')
    cfg.write_text('http:\n  address: 192.0.2.185:8080\n  address: 127.0.0.1:8080\n')
    check(get()['source']=='unknown','duplicate address is unknown')
    cfg.write_text('http:\n  address: fake<script>:8080\n')
    check(get()['address']=='','unsafe or hostname bind rejected rather than injected')
    check(run(h,'extra').returncode!=0,'helper rejects arbitrary argument')
    # Run actual official staged UI format function in JS, with safe strings.
    js=t/'ui.cjs';js.write_text(r"""
const fs=require('fs'),assert=require('assert');
const s=fs.readFileSync(process.argv[2],'utf8');
const b=s.slice(s.indexOf('/* JRCCP_AGH_WEB_BEGIN */'),s.indexOf('/* JRCCP_AGH_WEB_END */'));
const format=new Function('fs',b+'\nreturn formatWebInfo;')({});
assert(format({address:'127.0.0.1:8080',listening:true}).includes('仅设备本机回环'));
assert(format({address:'0.0.0.0:8080',lan_ip:'192.0.2.185',listening:true}).includes('http://192.0.2.185:8080'));
assert(format({address:'0.0.0.0:8080',lan_ip:'192.0.2.185',listening:false,observed_listener:':::8080'}).includes('IPv4 可达性未单凭此判定'));
assert(format({address:'[::1]:8080',listening:false}).includes('不能从其他设备直接访问'));
assert(format({address:'192.0.2.185:8080',source:'wizard',listening:false}).includes('尚未确认监听'));
assert(format({address:'<script>'}).includes('无法读取'));
console.log('PASS actual staged official LuCI URL/loopback/wildcard/unknown text');
""")
    subprocess.run(['node',str(js),str(view)],check=True)
print(f'PASS {checks} migration/status checks plus JS; procd transport, ujail, LAN and listener input are fixture only, not real daemon test')
