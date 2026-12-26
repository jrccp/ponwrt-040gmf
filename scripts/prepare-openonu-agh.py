#!/usr/bin/env python3
"""OpenONU AGH: official GUI semantics, default-on, first-run LAN-only wizard."""
from pathlib import Path
import subprocess, sys, tempfile
root=Path(sys.argv[1])/'package/wood/adguardhome/files'
def replace(path, old, new):
    p=root/path; data=p.read_text(); assert data.count(old)==1,(path,old)
    p.write_text(data.replace(old,new,1))
replace('adguardhome.conf',"config adguardhome 'config'\n", "config adguardhome 'config'\n\toption enabled '1'\n")
replace('adguardhome.init','\tlocal gc maxprocs memlimit\n','\tlocal enabled gc maxprocs memlimit lan_ip\n')
replace('adguardhome.init',"\t\t'config:string' \\\n","\t\t'enabled:bool:1' \\\n\t\t'config:string' \\\n")
replace('adguardhome.init',"\t\t'work_dir:string:/var/lib/adguardhome'\n", "\t\t'work_dir:string:/var/lib/adguardhome' || return 1\n\n\t[ \"$enabled\" = 1 ] || return 1\n")
# Only for a truly missing config: bind the upstream setup wizard to the
# actual management LAN IP, never a hard-coded 192.168.1.186/wildcard.  Preserve
# a retained config and its exact Web/DNS binding.  No preconfigured blank user.
replace('adguardhome.init','\tprocd_open_instance adguardhome\n', '''\tif [ ! -f "$config_file" ]; then
\t\t. /lib/functions/network.sh
\t\tnetwork_get_ipaddr lan_ip lan && [ -n "$lan_ip" ] || {
\t\t\tlogger -t adguardhome 'first-run wizard waits for LAN IPv4 address'
\t\t\treturn 1
\t\t}
\tfi
\tprocd_open_instance adguardhome
''')
replace('adguardhome.init','\tprocd_append_param command --config "$config_file"\n', '''\tprocd_append_param command --config "$config_file"
\tif [ -n "$lan_ip" ]; then
\t\tprocd_append_param command --web-addr "$lan_ip:8080"
\t\tprocd_append_param env ADGUARD_HOME_DEFAULT_WEB_PORT=8080
\tfi
''')
replace('adguardhome.init','\tprocd_set_param respawn\n','\t# Bounded and delayed retries; do not churn on a fatal DNS bind failure.\n\tprocd_set_param respawn 3600 10 3\n')
replace('adguardhome.init',"\tprocd_add_reload_trigger adguardhome\n\n\tif [ -n \"$ADGUARDHOME_BOOT\" ]; then\n\t\t# Wait for interfaces to be up before starting AdGuard Home for real.\n\t\t# Prevents issues like https://github.com/openwrt/packages/issues/21868.\n\t\tprocd_add_raw_trigger 'interface.*.up' 5000 /etc/init.d/adguardhome restart\n\tfi", "\tprocd_add_reload_trigger adguardhome\n\tif [ -n \"$ADGUARDHOME_BOOT\" ]; then\n\t\t# Preserve native deferred boot on interface-up, including retained topology.\n\t\tprocd_add_raw_trigger 'interface.*.up' 5000 /etc/init.d/adguardhome restart\n\telse\n\t\t# If the first event preceded management LAN readiness, retry on LAN up.\n\t\tprocd_add_interface_trigger 'interface.*.up' lan /etc/init.d/adguardhome restart\n\tfi")
# Migration never overrides an explicit disabled value.  Fresh setup is not
# complete until the user creates credentials and chooses DNS port 5353.
replace('adguardhome.defaults','start_service() {\n', '''start_service() {
\tcase "$(uci -q get adguardhome.config.enabled)" in
\t\t0|off|false|no|disabled) return 0 ;;
\t\t1|on|true|yes|enabled|'') ;;
\t\t*) return 1 ;;
\tesac
''')
for f in ('adguardhome.init','adguardhome.defaults'):
    subprocess.run(['sh','-n',str(root/f)],check=True)
# Test the real patched init, not a detached reimplementation. The mocked
# network.sh stands in for OpenWrt only, and no real service is started.
with tempfile.TemporaryDirectory() as t:
    t=Path(t); test_init=t/'init'; network=t/'network.sh'
    network.write_text('network_get_ipaddr() { [ "$MODE" != no_lan ] || return 1; eval "$1=192.0.2.186"; }\n')
    test_init.write_text((root/'adguardhome.init').read_text().replace('/lib/functions/network.sh',str(network)))
    retained=t/'retained.yaml'; retained.write_text('http:\n  address: 192.0.2.99:9000\n')
    harness=r'''
MODE=$2; . "$1"
config_load() { :; }
uci_validate_section() {
    case "$MODE" in 0) enabled=0;; invalid) return 1;; *) enabled=1;; esac
    config_file=$3; work_dir=/scratch/mock-work
    user=adguardhome group=adguardhome; verbose=0 gc=0 maxprocs=0 memlimit=0
}
mkdir() { :; }; chown() { :; }; logger() { :; }
procd_open_instance() { echo OPEN_INSTANCE; }
procd_set_param() { printf '%s\n' "$*"; }
procd_append_param() { printf '%s\n' "$*"; }
procd_add_jail() { :; }; procd_add_jail_mount() { :; }; procd_add_jail_mount_rw() { :; }
config_list_foreach() { :; }; procd_close_instance() { echo CLOSE_INSTANCE; }
start_service
'''
    # uci_validate_section's positional $3 is section name, use a separate env var
    harness=harness.replace('config_file=$3;', 'config_file=$CFG;').replace('MODE=$2; . "$1"','MODE=$2; CFG=$3; . "$1"')
    for mode in ('0','invalid','fresh','retained','no_lan'):
        cfg=retained if mode=='retained' else t/'absent.yaml'
        p=subprocess.run(['sh','-c',harness,'agh',str(test_init),mode,str(cfg)],text=True,capture_output=True)
        if mode in ('fresh','retained'):
            assert p.returncode==0 and 'OPEN_INSTANCE' in p.stdout and 'CLOSE_INSTANCE' in p.stdout,(mode,p)
            assert ('--web-addr 192.0.2.186:8080' in p.stdout)==(mode=='fresh'),(mode,p)
            assert 'respawn 3600 10 3' in p.stdout,(mode,p)
        else: assert p.returncode!=0 and 'OPEN_INSTANCE' not in p.stdout,(mode,p)
        print('PASS actual AGH init fixture:',mode)
print('PASS AGH default-on; explicit off preserved; LAN-only 8080 setup wizard; retained YAML unchanged')

# Official Chinese LuCI remains the management UI. Expose only one constrained
# read-only executable, not arbitrary YAML/file read or service-control ACL.
import json, hashlib
luci=Path(sys.argv[1])/'package/wood/luci-app-adguardhome'
web=luci/'htdocs/luci-static/resources/view/adguardhome/config.js'
acl=luci/'root/usr/share/rpcd/acl.d/luci-app-adguardhome.json'
assert hashlib.sha256(web.read_bytes()).hexdigest()=='e7977883a2c5f852837db5b2892eb830837d24729a22c516dda8fe7c01f5b161'
assert hashlib.sha256(acl.read_bytes()).hexdigest()=='d0ce67493c96bfa956d511c6d0e9ee535a507c756b493030e9b89e2ca5d053cb'
s=web.read_text()
def patch(old,new):
    global s
    assert s.count(old)==1,old
    s=s.replace(old,new,1)
patch('function updateStatus(node) {',r'''
/* JRCCP_AGH_WEB_BEGIN */
async function getWebInfo() {
    try {
        const result = await fs.exec('/usr/libexec/jrccp-agh-web-status', []);
        const info = JSON.parse(result.stdout);
        return info && typeof info === 'object' ? info : {};
    } catch (e) { return {}; }
}
function formatWebInfo(info) {
    const a = info && typeof info.address === 'string' ? info.address : '';
    if (!/^(?:[0-9.]+|\[[0-9a-fA-F:.]+\]):[0-9]{1,5}$/.test(a))
        return '无法读取 Web 地址（不猜测，不修改原配置）';
    const i = a.lastIndexOf(':'), host=a.slice(0,i), port=a.slice(i+1);
    if (+port < 1 || +port > 65535) return '无法读取 Web 地址';
    const state = info.listening === true ? '（已确认 AGH TCP 监听）' :
        host === '0.0.0.0' && info.observed_listener === ':::' + port
            ? '（发现 AGH TCP6 通配监听 ' + info.observed_listener + '；IPv4 可达性未单凭此判定）' :
        info.source === 'wizard' ? '（预计首次向导地址，尚未确认监听）' : '（配置地址，尚未确认监听）';
    if (/^127\./.test(host) || host === '[::1]')
        return 'http://' + a + state + '；仅设备本机回环，不能从其他设备直接访问。';
    if (host === '0.0.0.0') {
        const lan = typeof info.lan_ip === 'string' && /^[0-9.]+$/.test(info.lan_ip) ? info.lan_ip : '';
        return (lan ? 'http://' + lan + ':' + port + '（绑定 ' + a + '）' : '绑定 ' + a) +
            state + '；仍受现有防火墙限制。';
    }
    if (host === '[::]') return '绑定 ' + a + state + '；IPv6 通配，不猜测远端访问地址。';
    return 'http://' + a + state;
}
function updateWebStatus(node) {
    const output = node?.querySelector('output');
    return output ? async () => { output.textContent = formatWebInfo(await getWebInfo()); } : () => {};
}
/* JRCCP_AGH_WEB_END */
function updateStatus(node) {''')
patch('''            getStatus(),
            getVersion(),'''.replace('            ','\t\t\t'),'\t\t\tgetStatus(),\n\t\t\tgetVersion(),\n\t\t\tgetWebInfo(),')
patch('async render([isRunning, version]) {','async render([isRunning, version, webInfo]) {')
patch('\t\tstatusOpt.cfgvalue = () => getStatusValue(isRunning);','''\t\tstatusOpt.cfgvalue = () => getStatusValue(isRunning);
\t\tconst webOpt = statusSect.option(form.DummyValue, '_jrccp_web', '原生 Web 管理地址');
\t\twebOpt.cfgvalue = () => formatWebInfo(webInfo);''')
patch('\t\tpoll.add(updateStatus(statusNode), POLL_INTERVAL);','''\t\tpoll.add(updateStatus(statusNode), POLL_INTERVAL);
\t\tconst webNode = map.findElement('data-field', webOpt.cbid('status_section'));
\t\tpoll.add(updateWebStatus(webNode), 30);''')
web.write_text(s)
permissions=json.loads(acl.read_text())
files=permissions['luci-app-adguardhome']['read']['file']
assert files=={'/usr/bin/AdGuardHome --version':['exec']}
files['/usr/libexec/jrccp-agh-web-status']=['exec']
acl.write_text(json.dumps(permissions,indent=2,ensure_ascii=False)+'\n')
subprocess.run(['node','--check',str(web)],check=True)
print('PASS official LuCI fixed read-only Web status helper; loopback/wildcard/unverified addresses are explicitly labelled')
