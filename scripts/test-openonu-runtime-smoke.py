#!/usr/bin/env python3
"""Exercise real extracted ARM64 binaries in isolated loopback fixtures under qemu."""
import contextlib,json,os,pathlib,re,signal,socket,subprocess,sys,tempfile,time,urllib.request,urllib.error
root=pathlib.Path(sys.argv[1]).resolve()
honk=pathlib.Path(sys.argv[2]).resolve()
def qemu(binary,*args):return ['qemu-aarch64','-L',str(root),str(honk/binary if binary=='usr/bin/honk-core' else root/binary),*map(str,args)]
def run(binary,*args,env=None):
    r=subprocess.run(qemu(binary,*args),text=True,capture_output=True,timeout=20,env=env)
    return r.returncode,r.stdout+r.stderr
for path,version in [('usr/bin/AdGuardHome','1.0.3'),('usr/bin/dae','2026.12.15'),('usr/bin/honk-core','0.1.0-beta.8'),('usr/bin/ttyd','1.7.7')]:
    rc,s=run(path,'--version')
    assert rc==0 and version in s,(path,rc,s[:2000])
    print('PASS actual extracted ARM64 --version',path,version)
with tempfile.TemporaryDirectory() as t:
    t=pathlib.Path(t)
    env=dict(os.environ,DAE_LOCATION_ASSET=str(root/'usr/share/v2ray'))
    for fallback,valid in [('direct',True),('not_defined',False)]:
        cfg=t/('dae-'+fallback+'.dae')
        cfg.write_text('global {\n log_level: info\n}\nrouting {\n fallback: '+fallback+'\n}\n')
        cfg.chmod(0o600)
        rc,output=run('usr/bin/dae','validate','-c',cfg,env=env)
        assert (rc==0)==valid,(fallback,rc,output[:2000])
    rc,output=run('usr/sbin/dnsmasq','--test','--conf-file=/dev/null')
    assert rc==0,(rc,output[:2000])
    print('PASS actual patched DNSMasq syntax-only smoke, no network listener')
    print('PASS actual DAE parser: valid config accepted, invalid outbound rejected; no daemon')
    for label,nft in [('empty',[{'metainfo':{'json_schema_version':1}}]),('full',[{'metainfo':{'json_schema_version':1}},{'flowtable':{'name':'ft','family':'inet'}}])]:
        p=t/(label+'.json');p.write_text(json.dumps({'nftables':nft}))
        rc,s=run('usr/bin/jsonfilter','-i',p,'-e','@.nftables[0].metainfo.json_schema_version')
        assert rc==0 and s.strip()=='1',(label,rc,s)
        rc,s=run('usr/bin/jsonfilter','-i',p,'-e','@.nftables[*].flowtable.name')
        assert (rc in (0,1) and not s.strip()) if label=='empty' else (rc==0 and s.strip()=='ft'),(label,rc,s)
    print('PASS actual target jsonfilter syntax and empty-flowtable semantics')
    def port():
        with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
    @contextlib.contextmanager
    def server(name,args):
        log=t/(name+'.log')
        with open(log,'wb') as f:
            p=subprocess.Popen(args,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
            try:yield p
            except BaseException:
                f.flush();print(name,'failure log:',log.read_text(errors='replace')[-4000:]);raise
            finally:
                if p.poll() is None:
                    os.killpg(p.pid,signal.SIGTERM)
                    try:p.wait(timeout=5)
                    except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=5)
    def wait_http(p,listen):
        last=None
        for _ in range(25):
            if p.poll() is not None:raise RuntimeError(f'service exited: {p.returncode}')
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{listen}/',timeout=1) as r:
                    return r.status,r.geturl(),r.read(150000)
            except (OSError,urllib.error.URLError) as e:last=e;time.sleep(0.5)
        raise RuntimeError(f'loopback web never responds: {last}')
    a=t/'agh';a.mkdir();listen=port()
    # The official v1.0.3 Linux permission check explicitly queries
    # PR_CAP_AMBIENT_IS_SET(CAP_NET_BIND_SERVICE), OR administrator rights.
    # Firmware preserves a non-root user, two native ambient capabilities
    # CAP_NET_BIND_SERVICE and CAP_NET_RAW, and no_new_privs=1.
    assert os.geteuid()!=0,'run the test harness as the normal unprivileged runner'
    status_text=pathlib.Path('/proc/self/status').read_text()
    assert re.search(r'(?m)^CapAmb:\s*0+$',status_text),status_text
    args=['--config',a/'absent.yaml','--work-dir',a,'--web-addr',f'127.0.0.1:{listen}','--no-check-update']
    rc,output=run('usr/bin/AdGuardHome',*args)
    assert rc!=0 and 'first launch' in output and 'administrator' in output,(rc,output[:2000])
    assert not (a/'absent.yaml').exists()
    print('PASS actual AGH non-root without ambient capability rejected first launch as expected')
    # Emulate the actual non-root service privilege set on the disposable CI
    # runner only; do not run AGH itself as root or add any device settings.
    uid,gid=os.getuid(),os.getgid()
    caps=['sudo','-n','--','/usr/bin/setpriv','--reuid',str(uid),'--regid',str(gid),
          '--clear-groups','--inh-caps=-all,+net_bind_service,+net_raw',
          '--ambient-caps=-all,+net_bind_service,+net_raw',
          '--bounding-set=-all,+net_bind_service,+net_raw','--no-new-privs']
    # Inspect the actual launch wrapper itself, not an assumed setpriv exit.
    check="""set -eu
test "$(id -u)" = "$1"
test "$(id -g)" = "$2"
for k in CapInh CapPrm CapEff CapBnd CapAmb; do
    grep -Eq "^$k:[[:space:]]*0*2400$" /proc/$$/status
done
grep -Eq '^NoNewPrivs:[[:space:]]*1$' /proc/$$/status
shift 2
exec /usr/bin/timeout -k 2 40 "$@"
"""
    with server('agh',caps+['sh','-c',check,'agh-fixture',str(uid),str(gid)]+qemu('usr/bin/AdGuardHome',*args)) as p:
        status,url,body=wait_http(p,listen)
        assert status==200 and ('install' in url or b'AdGuard' in body),(status,url,body[:100])
        print('PASS actual non-root AGH first-run loopback wizard with exactly the two native ambient capabilities and no_new_privs; no production config or DNS listener')
    listen=port()
    with server('ttyd',qemu('usr/bin/ttyd','-p',listen,'-i','lo','-O','/bin/true')) as p:
        status,url,body=wait_http(p,listen)
        assert status==200 and body,(status,url)
        # Ttyd's own UI opens /ws with subprotocol tty; a handshake tests
        # the real server/origin path without exposing or accessing a shell.
        req=(f'GET /ws HTTP/1.1\r\nHost: 127.0.0.1:{listen}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
             'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: tty\r\n'
             f'Origin: http://127.0.0.1:{listen}\r\n\r\n').encode()
        with socket.create_connection(('127.0.0.1',listen),timeout=3) as s:s.sendall(req);response=s.recv(4096)
        assert response.startswith(b'HTTP/1.1 101'),response[:300]
        print('PASS actual ttyd loopback HTTP and same-origin WebSocket handshake; production LuCI/login/interface pending physical device')
print('PASS real ARM64 qemu smoke; no physical NPU, PON, production network or credentials exercised')
