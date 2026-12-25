#!/usr/bin/env python3
import argparse,importlib.util,pathlib,shutil,struct,subprocess,sys,tempfile,unittest
HERE=pathlib.Path(__file__).resolve().parent
SCRIPT=HERE/'audit-ponwrt-040-native.py'
s=importlib.util.spec_from_file_location('g',SCRIPT);g=importlib.util.module_from_spec(s);s.loader.exec_module(g)
CLI=argparse.ArgumentParser(add_help=False); CLI.add_argument('--fw4-fixture',type=pathlib.Path); ARGS,REST=CLI.parse_known_args()
def pad(x):return x+b'\0'*((-len(x))%4)
def dtb(nodes):
    strings=b'';body=b''
    def tok(n):return struct.pack('>I',n)
    def make(name,nd):
        nonlocal strings,body
        body+=tok(1)+pad(name.encode()+b'\0')
        for k,v in nd.items():
            if isinstance(v,dict):continue
            off=len(strings);strings+=k.encode()+b'\0'
            body+=tok(3)+tok(len(v))+tok(off)+pad(v)
        for k,v in nd.items():
            if isinstance(v,dict):make(k,v)
        body+=tok(2)
    make('',nodes);body+=tok(9)
    offset=56;end=offset+len(body)
    return struct.pack('>10I',0xd00dfeed,end+len(strings),offset,end,40,17,16,0,len(strings),len(body))+b'\0'*16+body+strings
def fdt(wrong=False):
    u=lambda n:struct.pack('>I',n)
    return dtb({'compatible':b'nokia,xg-040g-mf-ubi\0airoha,an7583\0airoha,en7583\0',
                'reserved-memory':{'npu-binary@84000000':{'reg':struct.pack('>4I',0,0x84000000,0,0xa00000),'no-map':b'','phandle':u(1)}},
                'soc':{'npu@1e900000':{'compatible':b'airoha,an7583-npu\0','phandle':u(2),'memory-region':u(1),'memory-region-names':b'binary\0'},
                       'eth@1fb50000':{'compatible':b'airoha,an7583-eth\0','airoha,npu':u(99 if wrong else 2),
                                       'mdio':{'ethernet-phy@f':{'compatible':b'ethernet-phy-id03a2.a411\0','phandle':u(3)}},
                                       'mac@1':{'openwrt,netdev-name':b'lan1\0','phy-handle':u(3),'phy-mode':b'2500base-x\0'}}}})
def makeelf():
    ident=b'\x7fELF\x02\x01\x01'+b'\0'*9
    return struct.pack('<16sHHIQQQIHHHHHH',ident,1,183,1,0,0,64,0,64,0,0,64,2,1)+b'\0'*128
class T(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();p=pathlib.Path(self.tmp.name)
        self.root=p/'root'
        def wr(rel,data=b'x'):
            x=self.root/rel;x.parent.mkdir(parents=True,exist_ok=True);x.write_bytes(data)
        firewall_files={
            'etc/config/firewall': "config defaults\noption flow_offloading 1\noption flow_offloading_hw\t1\noption fullcone 1\noption fullcone6 0\n",
            'usr/share/firewall4/templates/ruleset.uc': '\n'.join(g.RULES)+'''
fw4.resolve_bridge_devices(flowtable_devices)
fw4.check_bridge_flowtable()
table bridge fw4 {
flowtable fb {
delete flowtable bridge fw4 fb
fw4.default_option("flow_offloading_hw")
flags offload;
fw4.default_option("fullcone")
fw4.default_option("fullcone6")
''',
            'usr/share/firewall4/templates/zone-fullcone.uc':'fw4.nfproto(family) fullcone',
            'usr/share/ucode/fw4.uc':'''
check_bridge_flowtable: function()
resolve_bridge_devices: function(devices)
return sort(uniq(filter(bridge_devs, d => !match(d, /^(tun|utun|tap|dae)[0-9*]*$/))));
sort(uniq(filter(devices, d => !match(d, /^(tun|utun|tap|dae)[0-9*]*$/))))
let hw_devices = filter(devices, device => nft_try_hw_offload([device]));
if (length(hw_devices) && nft_try_hw_offload(hw_devices)) { devices = hw_devices; } else {
this.state.defaults.flow_offloading_hw = false;
nft_try_fullcone()
'''
        }
        # Default is a self-contained synthetic regression. --fw4-fixture points
        # to exact real root files after the pinned six upstream patches.
        for rel,txt in firewall_files.items():
            wr(rel,(ARGS.fw4_fixture/rel).read_bytes() if ARGS.fw4_fixture else txt.encode())
        for m in g.REQUIRED_MODULES:wr('lib/modules/6.18.67/'+m+'.ko',makeelf())
        for f in g.REQUIRED_FIRMWARE:wr('lib/firmware/'+f)
        for f in ('sbin/fw4','usr/sbin/nft'):wr(f)
        wr('etc/sysctl.d/11-nf-conntrack.conf',''.join(k+'='+v+'\n' for k,v in g.SYSCTL.items()).encode())
        wr('etc/modules.d/airoha-xpon',b"airoha-xpon xgpon_stock_bwmap=1\n")
        wr('etc/config/pon',b"""config xpon 'line0'
option device 'pon0'
option xgpon_stock_bwmap 'default'
config omci 'line0_omci'
option line 'line0'
option omcc_version '0xb0'
""")
        self.manifest=p/'manifest';self.manifest.write_text(''.join(x+' 1\n' for x in g.REQUIRED_PACKAGES))
        self.kernel=p/'kernel.config';self.kernel.write_text('# Linux/arm64 6.18.67 Kernel Configuration\n'+''.join('CONFIG_'+k+'=y\n' for k in g.BUILTIN_CONFIG+['DEBUG_INFO_BTF','DEBUG_INFO_BTF_MODULES'])+''.join('CONFIG_'+k+'=m\n' for k in g.MODULE_CONFIG)+'# CONFIG_MODULE_ALLOW_BTF_MISMATCH is not set\n')
        self.dtb=p/'fit.dtb';self.dtb.write_bytes(fdt())
    def tearDown(self):self.tmp.cleanup()
    def run_gate(self,k=True,d=True):
        cmd=[sys.executable,str(SCRIPT),'--rootfs',str(self.root),'--manifest',str(self.manifest)]
        if k:cmd+=['--kernel-config',str(self.kernel)]
        if d:cmd+=['--dtb',str(self.dtb)]
        r=subprocess.run(cmd,capture_output=True,text=True)
        return r.returncode,r.stdout+r.stderr
    def test_positive(self):
        code,out=self.run_gate();self.assertEqual(code,0,out)
    def test_missing_evidence(self):
        for k,d in [(False,True),(True,False),(False,False)]:
            code,out=self.run_gate(k,d);self.assertEqual(code,2,out)
    def test_missing_wifi_module(self):
        (self.root/'lib/modules/6.18.67/rtw88_8821cu.ko').unlink()
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL actual AArch64 ET_REL module rtw88_8821cu',o)
    def test_missing_firmware(self):
        (self.root/'lib/firmware/airoha/EthMD32.DSP.bin').unlink()
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL actual firmware',o)
    def test_manifest_missing(self):
        self.manifest.write_text(self.manifest.read_text().replace('kmod-nft-bridge 1\n',''))
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL manifest kmod-nft-bridge',o)
    def test_comment_fake_rule(self):
        p=self.root/'usr/share/firewall4/templates/ruleset.uc'
        p.write_text(p.read_text().replace(g.RULES[0],'# '+g.RULES[0]))
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL active template meta nfproto ipv4',o)
    def test_unguarded_bridge(self):
        p=self.root/'usr/share/firewall4/templates/ruleset.uc'
        p.write_text(p.read_text()+'\nmeta l4proto { tcp, udp } flow offload @fb;\n')
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL no additional unguarded bridge',o)
    def test_uci_duplicate(self):
        p=self.root/'etc/config/firewall'
        p.write_text(p.read_text().replace('option flow_offloading_hw\t1','option flow_offloading_hw\t1\n option flow_offloading_hw 0'))
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL UCI defaults.flow_offloading_hw',o)
    def test_missing_bwmap_autoload(self):
        p=self.root/'etc/modules.d/airoha-xpon';p.write_text('airoha-xpon xgpon_stock_bwmap=0\n')
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL installed r77 AN7583 module autoload',o)
    def test_wrong_stock_default(self):
        p=self.root/'etc/config/pon';p.write_text(p.read_text().replace("xgpon_stock_bwmap 'default'","xgpon_stock_bwmap '0'"))
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL UCI xpon.xgpon_stock_bwmap',o)
    def test_added_crossline_sysctl(self):
        p=self.root/'etc/sysctl.d/11-nf-conntrack.conf';p.write_text(p.read_text()+'net.netfilter.nf_conntrack_max=65536\n')
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL exact six native conntrack sysctl values',o)
    def test_forced_cpu_governor(self):
        self.kernel.write_text(self.kernel.read_text().replace('CONFIG_CPU_FREQ_DEFAULT_GOV_ONDEMAND=y','CONFIG_CPU_FREQ_DEFAULT_GOV_PERFORMANCE=y'))
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL kernel CONFIG_CPU_FREQ_DEFAULT_GOV_ONDEMAND=y',o)
    def test_kernel_disabled(self):
        self.kernel.write_text(self.kernel.read_text().replace('CONFIG_NET_AIROHA_NPU=y','# CONFIG_NET_AIROHA_NPU is not set'))
        c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL kernel CONFIG_NET_AIROHA_NPU=y',o)
    def test_wrong_dtb_phandle(self):
        self.dtb.write_bytes(fdt(True));c,o=self.run_gate();self.assertEqual(c,1,o);self.assertIn('FAIL FDT Ethernet references correct NPU',o)
if __name__=='__main__':unittest.main(argv=[sys.argv[0]]+REST,verbosity=2)
