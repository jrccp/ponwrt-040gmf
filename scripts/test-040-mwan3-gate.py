#!/usr/bin/env python3
"""Exercise actual generated hotplug guard and proxy wrapper without host changes."""
from pathlib import Path
import os,sys,tempfile,subprocess
root=Path(sys.argv[1])
with tempfile.TemporaryDirectory() as d:
    p=Path(d);marker=p/'mwan3.active'
    for hook in ('15-mwan3','16-mwan3-user'):
        actual=(root/'feeds/packages/net/mwan3/files/etc/hotplug.d/iface'/hook).read_text()
        lines=actual.splitlines()
        assert lines[1]=='[ -f /var/run/jrccp-mwan3.active ] || exit 0'
        # Execute exact pre-import prefix; never source real system scripts.
        h=p/hook;h.write_text('\n'.join(lines[:2]).replace('/var/run/jrccp-mwan3.active',str(marker))+'\nprintf "INIT"\n')
        run=lambda: subprocess.check_output(['sh',h],text=True)
        assert run()=='',hook
        marker.touch()
        assert run()=='INIT',hook
        marker.unlink()
    # A read-only mwan3 command may create a stale status directory. It must
    # not prevent the real proxy execution when no activation or rules exist.
    (p/'mwan3').mkdir()
    for name,code in [('pidof','exit 1'),('iptables','[ -f "$JRCCP_TEST_HOOK" ]'),('ip6tables','exit 1'),('logger','exit 0'),('fake-dae','printf "DAE"')]:
        f=p/name;f.write_text('#!/bin/sh\n'+code+'\n');f.chmod(0o755)
    w=p/'wrapper';actual=(root/'files/usr/libexec/jrccp-proxy-exclusive').read_text()
    offload='jrccp-proxy-offload block' in actual
    if offload:
        h=p/'offload';h.write_text('#!/bin/sh\n[ "$1" = block ] && [ ! -f "$JRCCP_TEST_BLOCK" ]\n');h.chmod(0o755)
        actual=actual.replace('/usr/libexec/jrccp-proxy-offload',str(h))
    w.write_text(actual.replace('/var/run/jrccp-mwan3.active',str(marker)).replace('/usr/bin/dae',str(p/'fake-dae')))
    env=dict(os.environ,PATH=str(p)+':'+os.environ['PATH'],JRCCP_TEST_HOOK=str(p/'hook.present'),JRCCP_TEST_BLOCK=str(p/'offload-fail'))
    def run():return subprocess.run(['sh',w,p/'fake-dae'],env=env,capture_output=True,text=True)
    r=run();assert r.returncode==0 and r.stdout=='DAE'
    if offload:
        (p/'offload-fail').touch();r=run();assert r.returncode!=0 and not r.stdout;(p/'offload-fail').unlink()
        print('PASS final wrapper prevents core exec when runtime offload guard refuses')
    marker.touch();r=run();assert r.returncode!=0 and not r.stdout;marker.unlink()
    (p/'hook.present').touch();r=run();assert r.returncode!=0 and not r.stdout
    print('PASS exact hotplug prefix: disabled no init; active init; stale status dir does not block proxy; active marker or residual nft hook blocks proxy')
