#!/usr/bin/env python3
"""Synthetic FDT regression for exact UBI board metadata; no real hardware access."""
from pathlib import Path
import importlib.util,tempfile,struct,copy,sys
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('old',HERE/'test-audit-openonu-040-native.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
spec=importlib.util.spec_from_file_location('new',HERE/'audit-openonu-pon-targets.py')
new=importlib.util.module_from_spec(spec);spec.loader.exec_module(new)
u=new.u; base='/soc/flash/partitions/partition@20000/volumes'
bosa=base+'/bosa';ri=base+'/ri'
b=lambda x:x.encode()+b'\0'
def fixture():
    return {'compatible':b('nokia,xg-040g-mf-ubi')+b('airoha,an7583')+b('airoha,en7583'),
      'aliases':{'pon-calibration':b(bosa)},
      'soc':{'frontend@50':{'compatible':b('airoha,en7572'),'nvmem-cells':u(1)},
        'flash':{'partitions':{'partition@20000':{'compatible':b('linux,ubi'),'volumes':{
          'bosa':{'volname':b('bosa'),'nvmem-layout':{'calibration@2':{'reg':u(2,0x200),'phandle':u(1)}}},
          'ri':{'volname':b('ri'),'nvmem-layout':{'pon-serial@1a':{'reg':u(0x1a,0xc)},'macaddr@3e':{'reg':u(0x3e,6)}}}
        }}}}}}
meta="json_add_object pon_data\n\nboard=\"$(board_name)\"\ncase \"$board\" in\nnokia,xg-040g-md-ubi|nokia,xg-040g-mf-ubi)\n\tpon_data_target bosa ubi 262144\n\tpon_data_target ri ubi 262144\n\t;;\nnokia,xg-040g-mf)\n\tpon_data_target bosa mtd 262144\n\tpon_data_target ri mtd 262144\n\t;;\nesac\n\njson_close_object\n\ncase \"$board\" in\nnokia,xg-040g-md-ubi|nokia,xg-040g-mf-ubi|nokia,xg-040g-mf)\n\tidentity_available=1\n\tjson_add_object identity\n\tjson_add_object targets\n\tjson_add_object ri\n\tjson_add_string codec nokia-ri-v1\n\tidentity_field pon_sn pon-sn 26 12 pon-ascii12 88\n\tidentity_field board_mac mac 62 6 mac-binary6\n\t;;\nesac\n"
with tempfile.TemporaryDirectory() as t:
    t=Path(t); p=t/'board';f=t/'fit.dtb'
    def run(m,d,ok):
        p.write_text(m);f.write_bytes(old.dtb(d))
        try:new.check_targets(p,f)
        except (AssertionError,ValueError):
            assert not ok;return
        assert ok
    run(meta,fixture(),True)
    if len(sys.argv)==2:
        run(Path(sys.argv[1]).read_text(),fixture(),True)
        print('PASS actual pinned native board script scopes against synthetic DTB')
    elif len(sys.argv)!=1:
        raise SystemExit('usage: test-audit-openonu-pon-targets.py [native-board-script]')
    run(meta.replace('json_add_object pon_data','json_add_object wrong'),fixture(),False)
    run(meta.replace('json_add_string codec nokia-ri-v1','json_add_string codec wrong'),fixture(),False)
    run(meta.replace('json_add_object ri','json_add_object bosa'),fixture(),False)
    run(meta.replace('identity_field board_mac mac 62 6','identity_field board_mac mac 63 6'),fixture(),False)
    run(meta.replace('bosa ubi 262144','bosa mtd 262144'),fixture(),False)
    run(meta.replace('ri ubi 262144','bosa ubi 262144'),fixture(),False)
    run(meta.replace('ri ubi 262144','ri ubi 131072'),fixture(),False)
    x=fixture();x['compatible']=b('nokia,xg-040g-mf');run(meta,x,False)
    x=fixture();x['aliases']['pon-calibration']=b(ri);run(meta,x,False)
    x=fixture();x['soc']['frontend@50']['nvmem-cells']=u(2);run(meta,x,False)
    x=fixture();x['soc']['flash']['partitions']['partition@20000']['volumes']['ri']['nvmem-layout']['pon-serial@1a']['reg']=u(0x1b,0xc);run(meta,x,False)
print('PASS 12 PON UBI target/identity/DTB regression fixtures')
