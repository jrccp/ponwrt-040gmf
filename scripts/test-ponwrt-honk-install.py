#!/usr/bin/env python3
"""Exercise staged Honk package-operation guard and actual defaults/postinst in isolation."""
from pathlib import Path
import subprocess,tempfile,sys
root=Path(sys.argv[1]);pkg=root/'package/wood/honk'
init=(pkg/'files/honk.init').read_text()
defaults=(pkg/'files/honk.uci-defaults').read_text()
postinst=(pkg/'Makefile').read_text().split('define Package/honk/postinst\n',1)[1].split('\nendef',1)[0].replace('$$','$')
with tempfile.TemporaryDirectory() as t:
    d=Path(t); initfile=d/'init';initfile.write_text(init)
    mock=d/'mock-init'; mock.write_text('#!/bin/sh\nprintf "%s\\n" "$1" >> "$LOG"\nexit 0\n');mock.chmod(0o755)
    state=d/'state'; log=d/'log'; marker=d/'honk-autostart'
    defaults=defaults.replace('/etc/init.d/honk',str(mock)).replace('/tmp/honk-autostart',str(marker))
    postinst=postinst.replace('/etc/init.d/honk',str(mock))
    harness=r'''
    uci() {
      case "$1:$2" in
       -q:get) cat "$STATE";;
       -q:set) printf '%s\n' "${3##*=}" > "$STATE";;
       commit:*) :;;
       *) return 1;;
      esac
    }
    logger() { :; }
    config_load() { :; }
    procd_open_instance() { echo UNEXPECTED_PROC; return 77; }
    ubus() { echo UNEXPECTED_UBUS; return 77; }
    '''
    import os
    env=dict(os.environ,STATE=str(state),LOG=str(log),pkgname='honk',IPKG_INSTROOT='')
    for upgrade,before,want in [('0','1','0'),('0','0','0'),('1','1','1'),('1','0','0')]:
        state.write_text(before+'\n');log.write_text('')
        e=dict(env,PKG_UPGRADE=upgrade)
        q=subprocess.run(['sh','-c',harness+'\n'+defaults],env=e,text=True,capture_output=True)
        assert q.returncode==0,(q.stdout,q.stderr)
        # Model native default_postinst auto-enable + start, then package hook.
        if upgrade=='0':subprocess.run([str(mock),'enable'],env=e,check=True)
        q=subprocess.run(['sh','-c',harness+'\n. "$1"\nstart_service','test',str(initfile)],env=e,text=True,capture_output=True)
        assert q.returncode==0 and 'UNEXPECTED' not in q.stdout,(q.stdout,q.stderr)
        q=subprocess.run(['sh','-c',harness+'\n'+postinst],env=e,text=True,capture_output=True)
        assert q.returncode==0 and state.read_text().strip()==want,(upgrade,before,want,q.stdout,q.stderr)
        if want=='0':assert log.read_text().splitlines()[-1]=='disable',log.read_text()
        assert 'start' not in log.read_text() and 'restart' not in log.read_text(),log.read_text()
        print('PASS Honk package-operation no-start and proper explicit permission:',upgrade,before,want)
print('PASS native APK postinst order fixtures: no daemon start, no first-install autostart, existing upgrade permission preserved')
# Native Daede UI is independent from the executable's safety gate.
dae=(root/'feeds/daede/dae/files/dae.init').read_text()
with tempfile.TemporaryDirectory() as t:
    d=Path(t);mock=d/'dae';mock.write_text('#!/bin/sh\n[ "$1" = validate ] || exit 99\n[ "$MODE" = valid ]\n');mock.chmod(0o755)
    script=d/'dae-init';script.write_text(dae.replace('PROG="/usr/bin/dae"','PROG="'+str(mock)+'"'))
    h=r'''
    config_load() { :; }
    config_get_bool() { eval "$1=$ENABLED"; }
    config_get() { eval "$1=1"; }
    pidof() { return 1; }
    procd_open_instance() { echo VERIFIED_VALID_CONFIG; }
    procd_set_param() { :; }
    procd_append_param() { :; }
    procd_close_instance() { :; }
    uci() { :; }
    extra_command() { :; }
    logger() { :; }
    . "$1"
    start_service
    '''
    for enabled,mode,expect in [('0','valid',False),('1','invalid',False),('1','valid',True)]:
        r=subprocess.run(['sh','-c',h,'test',str(script)],env=dict(os.environ,ENABLED=enabled,MODE=mode),text=True,capture_output=True)
        assert ('VERIFIED_VALID_CONFIG' in r.stdout)==expect and (r.returncode==0)==expect,(enabled,mode,r)
        print('PASS DAE actual init requires explicit permission and valid configuration:',enabled,mode)
