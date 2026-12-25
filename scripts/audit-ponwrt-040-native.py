#!/usr/bin/env python3
"""Read-only supplemental gate for actual PonWrt AN7583 6.18.67 FIT rootfs, config and FDT.
Exit 0 complete; 1 failed evidence; 2 incomplete optional CONFIG/FDT evidence.
Does not replace signed APK, BTF, or actual device/runtime acceptance.
Pinned native upstream: pbs05/ponwrt 22ef18f93797d21144bf9d47aac69e314372ee30.
"""
import argparse, hashlib, pathlib, re, shlex, struct, sys

REQUIRED_PACKAGES = (
    'firewall4 kmod-nft-fullcone kmod-nf-conntrack kmod-nf-conntrack-bridge '
    'kmod-nf-conntrack-netlink kmod-nf-flow kmod-nf-nat kmod-nft-bridge kmod-nft-offload '
    'kmod-phy-airoha-en8811h airoha-en8811h-firmware airoha-an7583-npu-firmware '
    'airoha-ponctl airoha-pond kmod-airoha-xpon kmod-airoha-pon-frontend kmod-airoha-en7572 kmod-tcp-bbr '
    'wifi-scripts wpad-openssl iw iwinfo wireless-regdb kmod-mt7601u kmod-rt2800-usb '
    'kmod-ath9k-htc kmod-mt76x0u kmod-mt76x2u kmod-mt7921u kmod-rtl8xxxu '
    'kmod-rtw88-8812au kmod-rtw88-8821au kmod-rtw88-8822bu kmod-rtw88-8821cu '
    'kmod-rtw88-8822cu rtl8188eu-firmware rtl8188fu-firmware rtl8192cu-firmware '
    'rtl8192eu-firmware rtl8723bu-firmware rtl8723au-firmware'
).split()
REQUIRED_MODULES = (
    'nft_fullcone nf_conntrack nf_conntrack_bridge nf_conntrack_netlink '
    'nft_meta_bridge nft_reject_bridge nft_flow_offload nf_flow_table nf_flow_table_inet nf_nat '
    'air_en8811h airoha-xpon airoha-pon-frontend-core airoha-en7572 tcp_bbr mt7601u rt2800usb ath9k_htc mt76x0u mt76x2u '
    'mt7921u rtl8xxxu rtw88_8812au rtw88_8821au rtw88_8822bu rtw88_8821cu rtw88_8822cu'
).split()
REQUIRED_FIRMWARE = [
    'airoha/EthMD32.dm.bin','airoha/EthMD32.DSP.bin',
    'airoha/an7583_npu_data.bin','airoha/an7583_npu_rv32.bin',
    'airoha/en7572/A60993.elf.pm','airoha/en7572/A60993.elf.dm',
] + ['rtlwifi/'+x for x in (
    'rtl8188eufw.bin rtl8188fufw.bin rtl8192cufw.bin rtl8192cufw_A.bin '
    'rtl8192cufw_B.bin rtl8192cufw_TMSC.bin rtl8192eu_nic.bin rtl8723bu_nic.bin '
    'rtl8723aufw_A.bin rtl8723aufw_B.bin rtl8723aufw_B_NoBT.bin'
).split()]
BUILTIN_CONFIG = (
    'ARM64 ARCH_AIROHA NET_AIROHA NET_AIROHA_NPU NET_VENDOR_AIROHA NET_DSA '
    'NET_DSA_MT7530 NET_DSA_MT7530_MMIO NET_DSA_TAG_MTK PCS_AIROHA_AN7583 '
    'PHY_AIROHA_AN7583_PCIE PHY_AIROHA_AN7583_USB PINCTRL_AIROHA_AN7583 '
    'AIROHA_THERMAL THERMAL THERMAL_OF THERMAL_GOV_STEP_WISE '
    'ARM_AIROHA_SOC_CPUFREQ CPU_FREQ CPU_FREQ_GOV_ONDEMAND CPU_FREQ_GOV_PERFORMANCE CPU_FREQ_DEFAULT_GOV_ONDEMAND AIROHA_WATCHDOG DEBUG_FS CRYPTO_ECB CRYPTO_LIB_SHA1 CRYPTO_LIB_SHA1_ARCH CRYPTO_LIB_SHA256_ARCH CRYPTO_CRC32C'
).split()
MODULE_CONFIG = (
    'NF_CONNTRACK NF_CONNTRACK_BRIDGE NF_CT_NETLINK NFT_BRIDGE_META NFT_BRIDGE_REJECT '
    'AIR_EN8811H_PHY NF_FLOW_TABLE NF_FLOW_TABLE_INET NFT_FLOW_OFFLOAD NF_NAT'
).split()
SYSCTL = dict(nf_conntrack_acct='1',nf_conntrack_checksum='0',nf_conntrack_helper='1',
              nf_conntrack_tcp_timeout_established='7440',nf_conntrack_udp_timeout='60',
              nf_conntrack_udp_timeout_stream='180')
SYSCTL = {'net.netfilter.'+k:v for k,v in SYSCTL.items()}
RULES = [
    'meta nfproto ipv4 meta l4proto { tcp, udp } ip daddr != 224.0.0.0/4 meta mark & 0x1 != 0x1 meta mark != 0xff flow offload @ft;',
    'meta nfproto ipv6 meta l4proto { tcp, udp } ip6 daddr != ff00::/8 meta mark & 0x1 != 0x1 meta mark != 0xff flow offload @ft;',
    'meta l4proto { tcp, udp } meta mark & 0x1 != 0x1 meta mark != 0xff flow offload @fb;',
]
class Gate:
    def __init__(self): self.errors=[]; self.incomplete=[]
    def check(self, ok, msg):
        if ok: print('PASS',msg)
        else: self.errors.append(msg); print('FAIL',msg)
    def missing(self,msg): self.incomplete.append(msg); print('INCOMPLETE',msg)

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def rootpath(root, rel):
    p=root/rel
    # Never follow a symlink outside the extracted filesystem.
    if not p.resolve().is_relative_to(root.resolve()): raise ValueError('out-of-root symlink: '+rel)
    return p
def content(root, rel): return rootpath(root,rel).read_text(encoding='utf-8')
def file_ok(root,rel):
    p=rootpath(root,rel)
    return p.is_file() and p.stat().st_size>0

def uci(text):
    sections=[]; current=None
    for line in text.splitlines():
        t=shlex.split(line,comments=True,posix=True)
        if not t: continue
        if t[0]=='config':
            if len(t) not in (2,3): raise ValueError('malformed UCI config')
            current=(t[1],t[2] if len(t)==3 else None,{})
            sections.append(current)
        elif t[0]=='option':
            if current is None or len(t)!=3: raise ValueError('malformed UCI option')
            current[2].setdefault(t[1],[]).append(t[2])
    return sections
def options(g,text,kind,name,expected):
    sections=[v for k,n,v in uci(text) if k==kind and (name is None or n==name)]
    g.check(len(sections)==1,f'UCI section {kind} {name or "(unique)"}')
    if len(sections)==1:
        for k,v in expected.items(): g.check(sections[0].get(k)==[v],f'UCI {kind}.{k}={v} exactly once')

def cfg_map(text):
    cfg={}
    for l in text.splitlines():
        m=re.fullmatch(r'(CONFIG_[A-Z0-9_]+)=(.*)',l)
        d=re.fullmatch(r'# (CONFIG_[A-Z0-9_]+) is not set',l)
        if m: k,v=m.groups()
        elif d: k,v=d.group(1),'n'
        else: continue
        cfg.setdefault(k,[]).append(v)
    return cfg
def kconfig(g,path):
    s=path.read_text(); cfg=cfg_map(s)
    g.check(bool(re.search(r'^# Linux/arm64 6\.18\.67 Kernel Configuration\s*$',s,re.M)), 'actual kernel configuration header arm64 6.18.67')
    for k in BUILTIN_CONFIG: g.check(cfg.get('CONFIG_'+k)==['y'],'kernel CONFIG_'+k+'=y')
    for k in MODULE_CONFIG: g.check(cfg.get('CONFIG_'+k)==['m'],'kernel CONFIG_'+k+'=m')
    for k in ('DEBUG_INFO_BTF','DEBUG_INFO_BTF_MODULES'):
        g.check(cfg.get('CONFIG_'+k)==['y'],'kernel CONFIG_'+k+'=y')
    g.check(cfg.get('CONFIG_MODULE_ALLOW_BTF_MISMATCH') in (None,['n']), 'kernel does not allow BTF mismatch')
    g.check(cfg.get('CONFIG_CPU_FREQ_DEFAULT_GOV_PERFORMANCE') in (None,['n']), 'native PonWrt default is not forced performance')
    g.check(cfg.get('CONFIG_NET_AIROHA_SOC_WED') in (None,['n']), 'native no WED overlay')
    for k in ('CRYPTO_AES_ARM64_CE','CRYPTO_AES_ARM64_CE_BLK','CRYPTO_AES_ARM64_CE_CCM','CRYPTO_GHASH_ARM64_CE','CRYPTO_DEV_EIP93'):
        print('INFO native optional crypto',k,cfg.get('CONFIG_'+k,['n']), '(not forcibly imported from OpenONU)')
def active_ucode(s):
    # Strip C/ucode comments and whole-line nft comments, not quoted string literals.
    pat=r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|/\*[\s\S]*?\*/|//[^\n]*|\{#[\s\S]*?#\}"""
    return re.sub(r'(?m)^\s*#.*$', '', re.sub(pat,lambda m:m.group(1) or '',s))
def squashspace(s): return ' '.join(s.split())
def firewall(g,root):
    options(g,content(root,'etc/config/firewall'),'defaults',None,
        dict(flow_offloading='1',flow_offloading_hw='1',fullcone='1',fullcone6='0'))
    rules=squashspace(active_ucode(content(root,'usr/share/firewall4/templates/ruleset.uc')))
    for r in RULES: g.check(rules.count(r)==1,'active template '+r)
    g.check(rules.count('flow offload @ft;')==2,'no additional unguarded routed flowtable rule')
    g.check(rules.count('flow offload @fb;')==1,'no additional unguarded bridge flowtable rule')
    for r in ('fw4.resolve_bridge_devices(flowtable_devices)','fw4.check_bridge_flowtable()','table bridge fw4 {','flowtable fb {','delete flowtable bridge fw4 fb','fw4.default_option("flow_offloading_hw")','flags offload;'):
        g.check(r in rules,'native bridge template '+r)
    fw=squashspace(active_ucode(content(root,'usr/share/ucode/fw4.uc')))
    for r in ('check_bridge_flowtable: function()', 'resolve_bridge_devices: function(devices)',
        'sort(uniq(filter(devices, d => !match(d, /^(tun|utun|tap|dae)[0-9*]*$/))))',
        'return sort(uniq(filter(bridge_devs, d => !match(d, /^(tun|utun|tap|dae)[0-9*]*$/))));',
        'let hw_devices = filter(devices, device => nft_try_hw_offload([device]));',
        'if (length(hw_devices) && nft_try_hw_offload(hw_devices)) { devices = hw_devices; } else {',
        'this.state.defaults.flow_offloading_hw = false;', 'nft_try_fullcone()'):
        g.check(r in fw,'native fw4 logic '+r)
    z=squashspace(active_ucode(content(root,'usr/share/firewall4/templates/zone-fullcone.uc')))
    g.check('fullcone' in z and 'fw4.nfproto(family)' in z,'native fullcone zone template')
    for r in ('fw4.default_option("fullcone")','fw4.default_option("fullcone6")'):
        g.check(r in rules,'native fullcone template '+r)
def audit_root(g,root,manifest):
    names=[line.split()[0] for line in manifest.read_text().splitlines() if line.strip()]
    for name in REQUIRED_PACKAGES: g.check(names.count(name)==1,'manifest '+name)
    g.check('airoha-an7583-clanker-npu-firmware' not in names,'native AN7583 NPU firmware, no alternative overlay in FIT rootfs')
    mods=rootpath(root,'lib/modules/6.18.67')
    g.check(mods.is_dir(),'actual /lib/modules/6.18.67')
    for mod in REQUIRED_MODULES:
        paths=list(mods.rglob(mod+'.ko'))
        ok=False; digest=''
        if len(paths)==1 and paths[0].resolve().is_relative_to(root.resolve()) and paths[0].is_file():
            with paths[0].open('rb') as f: h=f.read(64)
            if len(h)==64 and h[:6]==b'\x7fELF\x02\x01':
                fields=struct.unpack('<16sHHIQQQIHHHHHH',h)
                ok=(fields[1:3]==(1,183) and fields[11]==64 and 0<fields[13]<fields[12]
                    and fields[6]>=64 and fields[6]+fields[11]*fields[12]<=paths[0].stat().st_size)
            if ok:digest=' sha256='+sha(paths[0])
        g.check(ok,'actual AArch64 ET_REL module '+mod+'.ko'+digest)
    for rel in REQUIRED_FIRMWARE:
        rel='lib/firmware/'+rel
        g.check(file_ok(root,rel),'actual firmware '+rel)
    for rel in ('sbin/fw4','usr/sbin/nft'):
        g.check(file_ok(root,rel),'actual firewall executable '+rel)
    firewall(g,root)
    raw=content(root,'etc/sysctl.d/11-nf-conntrack.conf'); obtained={}
    for l in raw.splitlines():
        l=l.split('#',1)[0].strip()
        if not l:continue
        k,sep,v=l.partition('=')
        if not sep:raise ValueError('malformed conntrack sysctl')
        obtained.setdefault(k.strip(),[]).append(v.strip())
    g.check(obtained=={k:[v] for k,v in SYSCTL.items()},'exact six native conntrack sysctl values')
    g.check(not rootpath(root,'etc/config/cpufreq').exists(),'native PonWrt no imported CPU turbo UCI overlay')
    print('INFO conntrack max intentionally not set in native 11-nf-conntrack.conf; runtime memory sizing separate')
    pon=content(root,'etc/config/pon')
    options(g,pon,'xpon','line0',dict(device='pon0',xgpon_stock_bwmap='default'))
    options(g,pon,'omci','line0_omci',dict(line='line0',omcc_version='0xb0'))
    line=[v for k,n,v in uci(pon) if k=='xpon' and n=='line0']
    g.check(len(line)==1 and not any(k in line[0] for k in ('multicast_gem_rx','reopen_on_boot')),
            'native staged r77 userspace, no imported OpenONU multicast/reopen UCI options')
    # KernelPackage.ModParams is rendered by PonWrt include/kernel.mk ModuleAutoLoad.
    # Inspect installed /etc/modules.d once (modules-boot.d may link same file).
    rows=[]
    for f in sorted(rootpath(root,'etc/modules.d').glob('*')):
        if f.is_file() and f.resolve().is_relative_to(root.resolve()):
            for l in f.read_text().splitlines():
                parts=shlex.split(l,comments=True,posix=True)
                if parts and parts[0].replace('-','_')=='airoha_xpon':rows.append(parts[1:])
    g.check(len(rows)==1 and [x for x in rows[0] if x.startswith('xgpon_stock_bwmap=')]==['xgpon_stock_bwmap=1'],
            'installed r77 AN7583 module autoload xgpon_stock_bwmap=1 exactly once')

def fdt_nodes(raw):
    if len(raw)<40: raise ValueError('short DTB header')
    magic,total,off_struct,off_strings,off_mem,ver,last,boot,sz_strings,sz_struct=struct.unpack_from('>10I',raw)
    if magic!=0xd00dfeed or total>len(raw) or ver<17 or last>17:
        raise ValueError('invalid FDT header')
    if not(40<=off_struct<=off_struct+sz_struct<=total and 40<=off_strings<=off_strings+sz_strings<=total):
        raise ValueError('invalid FDT block limits')
    data=raw[off_struct:off_struct+sz_struct]; strings=raw[off_strings:off_strings+sz_strings]
    i=0; stack=[]; nodes={}; end=False
    def cstr(d,o):
        j=d.find(b'\x00',o)
        if j<0:raise ValueError('unterminated FDT string')
        return d[o:j].decode('ascii'),j+1
    while i+4<=len(data):
        t=struct.unpack_from('>I',data,i)[0];i+=4
        if t==1:
            name,i=cstr(data,i);i=(i+3)&~3
            if not stack and name:raise ValueError('FDT root name nonempty')
            stack.append(name); p='/'.join(stack) or '/'
            if p in nodes:raise ValueError('duplicate FDT node '+p)
            nodes[p]={}
        elif t==2:
            if not stack:raise ValueError('unexpected FDT END_NODE')
            stack.pop()
        elif t==3:
            if not stack or i+8>len(data):raise ValueError('unexpected FDT PROP')
            sz,o=struct.unpack_from('>II',data,i);i+=8
            if i+sz>len(data) or o>=len(strings):raise ValueError('invalid FDT PROP')
            k,_=cstr(strings,o);p='/'.join(stack) or '/'
            if k in nodes[p]:raise ValueError('duplicate FDT property '+k)
            nodes[p][k]=data[i:i+sz];i=(i+sz+3)&~3
        elif t==4:continue
        elif t==9:
            if stack:raise ValueError('unclosed FDT node')
            end=True;break
        else:raise ValueError('invalid FDT token')
    if not end or '/' not in nodes:raise ValueError('FDT incomplete')
    return nodes
def st(v):
    if not v or not v.endswith(b'\x00'):return []
    return v[:-1].decode('ascii').split('\x00')
def active(nodes,p):
    parts=p.split('/')
    return all(st(nodes['/'.join(parts[:i]) or '/'].get('status',b'okay\x00')) in (['okay'],['ok'])
               for i in range(1,len(parts)+1))
def dtaudit(g,path):
    nodes=fdt_nodes(path.read_bytes())
    g.check(st(nodes['/'].get('compatible',b''))==['nokia,xg-040g-mf-ubi','airoha,an7583','airoha,en7583'],
            'actual FIT FDT root exact Nokia XG-040G-MF UBI AN7583 compatible')
    def choose(what,pred):
        out=[(p,d) for p,d in nodes.items() if pred(p,d) and active(nodes,p)]
        g.check(len(out)==1,'FDT active unique '+what)
        return out[0] if len(out)==1 else ('',{})
    def ph(d):
        v=d.get('phandle',d.get('linux,phandle',b''))
        return v if len(v)==4 and v!=b'\0'*4 else None
    np,nd=choose('AN7583 NPU',lambda p,d:'airoha,an7583-npu' in st(d.get('compatible',b'')))
    ep,ed=choose('AN7583 Ethernet',lambda p,d:'airoha,an7583-eth' in st(d.get('compatible',b'')))
    pp,pd=choose('EN8811H PHY',lambda p,d:'ethernet-phy-id03a2.a411' in st(d.get('compatible',b'')))
    lp,ld=choose('lan1 2.5G',lambda p,d:st(d.get('openwrt,netdev-name',b''))==['lan1'])
    rp,rd=choose('NPU reserved binary memory',lambda p,d:p=='/reserved-memory/npu-binary@84000000')
    g.check(rd.get('reg')==struct.pack('>4I',0,0x84000000,0,0xa00000) and 'no-map' in rd,
            'FDT native NPU 0x84000000 10MiB reservation')
    g.check(bool(ph(rd)) and nd.get('memory-region')==ph(rd) and st(nd.get('memory-region-names',b''))==['binary'],
            'FDT NPU uses correct binary memory phandle')
    g.check(bool(ph(nd)) and ed.get('airoha,npu')==ph(nd),'FDT Ethernet references correct NPU')
    g.check(bool(ph(pd)) and ld.get('phy-handle')==ph(pd) and st(ld.get('phy-mode',b''))==['2500base-x'],
            'FDT lan1 2500base-x references correct EN8811H PHY')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for opt,required in [('rootfs',True),('manifest',True),('kernel-config',False),('dtb',False)]:
        p.add_argument('--'+opt,type=pathlib.Path,required=required)
    a=p.parse_args(argv);g=Gate()
    for name,fn in [
        ('rootfs and manifest',lambda:audit_root(g,a.rootfs,a.manifest)),
        ('kernel config',lambda:kconfig(g,a.kernel_config) if a.kernel_config else g.missing('actual same-build kernel .config not supplied')),
        ('FIT DTB',lambda:dtaudit(g,a.dtb) if a.dtb else g.missing('actual FIT DTB not supplied'))]:
        try:fn()
        except (OSError,ValueError,struct.error) as e:g.check(False,name+': '+str(e))
    print(f'SUMMARY failed={len(g.errors)} incomplete={len(g.incomplete)}; static artifacts only, runtime NPU/offload/PHY/O5 not tested')
    return 1 if g.errors else 2 if g.incomplete else 0
if __name__=='__main__': sys.exit(main())
