#!/usr/bin/env python3
"""Exercise real extracted ARM64 binaries in isolated loopback fixtures under qemu."""
import contextlib,json,os,pathlib,re,signal,socket,subprocess,sys,tempfile,time,urllib.request,urllib.error
root=pathlib.Path(sys.argv[1]).resolve()
def qemu(binary,*args):return ['qemu-aarch64','-L',str(root),str(root/binary),*map(str,args)]
def run(binary,*args):
    r=subprocess.run(qemu(binary,*args),text=True,capture_output=True,timeout=20)
    return r.returncode,r.stdout+r.stderr
for path,version in [('usr/bin/AdGuardHome','1.0.3'),('usr/bin/dae','2026.12.15'),('usr/bin/ttyd','1.7.7')]:
    rc,s=run(path,'--version')
    assert rc==0 and version in s,(path,rc,s[:2000])
    print('PASS actual extracted ARM64 --version',path,version)
with tempfile.TemporaryDirectory() as t:
    t=pathlib.Path(t)
    # Synthetic direct-only configuration, no subscriptions/credentials or
    # network changes. Validate only; never invoke dae run against the host.
    good=t/'direct.dae'; bad=t/'invalid.dae'
    good.write_text('global {\n    log_level: info\n}\nrouting {\n    fallback: direct\n}\n')
    bad.write_text('global { this is deliberately not a valid config\n')
    # DAE deliberately rejects world-readable config files; don't make a valid fixture fail permissions.
    good.chmod(0o600); bad.chmod(0o600)
    for path,ok in ((good,True),(bad,False)):
        result=subprocess.run(qemu('usr/bin/dae','validate','-c',path),env=dict(os.environ,DAE_LOCATION_ASSET=str(root/'usr/share/v2ray')),text=True,capture_output=True,timeout=30)
        assert (result.returncode==0)==ok,(path,result.returncode,result.stdout,result.stderr)
    print('PASS actual DAE validates synthetic direct-only config and rejects malformed config; never starts proxy')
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
    # Model the actual procd non-root launch with the two official ambient
    # capabilities. Never run the AGH process as root, including in the smoke.
    # GitHub's runner grants sudo only for preparing the UID/GID/cap set.
    def agh_args(work,listen,caps):
        uid,gid=os.getuid(),os.getgid()
        assert uid!=0 and gid!=0,'refusing root AGH smoke fixture'
        suffix=',+net_bind_service,+net_raw' if caps else ''
        caphex='0000000000002400' if caps else '0000000000000000'
        guard=r''' 
test "$(id -u)" -ne 0 && test "$(id -g)" -ne 0 || exit 77
for f in CapInh CapPrm CapEff CapBnd CapAmb; do
  test "$(awk -v k="$f:" '$1==k {print $2}' /proc/self/status)" = "$1" || exit 77
done
test "$(awk '$1=="NoNewPrivs:" {print $2}' /proc/self/status)" = 1 || exit 77
echo VERIFIED_NONROOT_CAPS:$1
shift
exec "$@"
'''
        return ['sudo','-n','setpriv','--reuid='+str(uid),'--regid='+str(gid),'--clear-groups',
                '--inh-caps=-all'+suffix,'--ambient-caps=-all'+suffix,'--bounding-set=-all'+suffix,
                '--no-new-privs','--','sh','-ec',guard,'agh-cap-fixture',caphex,
                *qemu('usr/bin/AdGuardHome','--config',work/'absent.yaml','--work-dir',work,
                      '--web-addr',f'127.0.0.1:{listen}','--no-check-update')]
    negative=t/'agh-nocap';negative.mkdir();listen=port()
    with server('agh-nocap',agh_args(negative,listen,False)) as p:
        rc=p.wait(timeout=15)
        msg=(t/'agh-nocap.log').read_text(errors='replace')
        assert rc!=0 and 'VERIFIED_NONROOT_CAPS:0000000000000000' in msg and 'must run it as administrator' in msg,(rc,msg)
        print('PASS no-capability non-root launch rejected by official AGH')
    a=t/'agh';a.mkdir();listen=port()
    with server('agh',agh_args(a,listen,True)) as p:
        status,url,body=wait_http(p,listen)
        msg=(t/'agh.log').read_text(errors='replace')
        assert 'VERIFIED_NONROOT_CAPS:0000000000002400' in msg,msg
        assert status==200 and ('install' in url or b'AdGuard' in body),(status,url,body[:100])
        print('PASS actual AGH official first-run loopback wizard with exact non-root ambient caps and no-new-privs; no production config or DNS port')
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
