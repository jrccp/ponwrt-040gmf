#!/usr/bin/env python3
"""Strict UBI board-target metadata/DTB validation; never reads calibration contents."""
from pathlib import Path
import importlib.util,re,struct,sys
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("dt",HERE/"audit-openonu-040-native.py")
dt=importlib.util.module_from_spec(spec);spec.loader.exec_module(dt)
def u(*x):return struct.pack(">"+str(len(x))+"I",*x)
def check_targets(board_script,dtb):
    s=board_script.read_text()
    # Native 03_pon_data declares storage in a first case and identity
    # codec/fields in a second case for the same board. Never conflate them.
    target_cases=re.findall(r'(?ms)^json_add_object pon_data\n\nboard="\$\(board_name\)"\ncase "\$board" in\n(.*?)^esac\n',s)
    assert len(target_cases)==1,'expected unique native pon_data case scope'
    board_case=r'(?m)^([^\n\t#]*nokia,xg-040g-mf-ubi[^\n]*)\)\n((?:\t[^\n]*\n)+?)\t;;'
    matches=re.findall(board_case,target_cases[0])
    assert len(matches)==1,'expected exact unique MF UBI storage case'
    assert 'nokia,xg-040g-mf-ubi' in matches[0][0].split('|')
    block=matches[0][1]
    assert re.findall(r'(?m)^\tpon_data_target (\S+) (\S+) (\d+)\s*$',block)==[('bosa','ubi','262144'),('ri','ubi','262144')],block
    identity_cases=re.findall(r'(?ms)^json_close_object\n\ncase "\$board" in\n(.*?)^esac\n',s)
    assert len(identity_cases)==1,'expected unique native identity case scope'
    identity=re.findall(board_case,identity_cases[0])
    assert len(identity)==1 and 'nokia,xg-040g-mf-ubi' in identity[0][0].split('|')
    ident=identity[0][1]
    for value in ('identity_available=1','json_add_object identity','json_add_object targets','json_add_object ri',
                  'json_add_string codec nokia-ri-v1','identity_field pon_sn pon-sn 26 12 pon-ascii12 88',
                  'identity_field board_mac mac 62 6 mac-binary6'):
        assert ident.count('\t'+value+'\n')==1,(value,ident)
    assert '\tjson_add_object bosa\n' not in ident and '\tpon_data_target ' not in ident,ident
    print('PASS distinct native BOSA/RI target and RI identity scopes; declared logical capacities 262144 each; runtime guard separately checks UBI LEB capacity')
    nodes=dt.fdt_nodes(dtb.read_bytes())
    assert dt.st(nodes['/']['compatible'])[0]=='nokia,xg-040g-mf-ubi'
    def one(predicate,what):
        vals=[(p,d) for p,d in nodes.items() if predicate(p,d) and dt.active(nodes,p)]
        assert len(vals)==1,(what,[x[0] for x in vals]);return vals[0]
    bp,b=one(lambda p,d:dt.st(d.get('volname',b''))==['bosa'],'bosa UBI')
    rp,r=one(lambda p,d:dt.st(d.get('volname',b''))==['ri'],'ri UBI')
    assert bp!=rp and bp.rsplit('/',1)[0]==rp.rsplit('/',1)[0],(bp,rp)
    parent=bp.rsplit('/',2)[0];assert 'linux,ubi' in dt.st(nodes[parent].get('compatible',b'')),parent
    assert not any(dt.st(d.get('label',b'')) in (['bosa'],['ri']) and 'reg' in d for d in nodes.values()),'stock MTD BOSA/RI in UBI DTB'
    cp,cal=one(lambda p,d:p==bp+'/nvmem-layout/calibration@2','BOSA optical cell')
    sp,ser=one(lambda p,d:p==rp+'/nvmem-layout/pon-serial@1a','RI serial cell')
    mp,mac=one(lambda p,d:p==rp+'/nvmem-layout/macaddr@3e','RI MAC cell')
    assert cal.get('reg')==u(2,0x200) and ser.get('reg')==u(0x1a,0xc) and mac.get('reg')==u(0x3e,6)
    assert dt.st(nodes['/aliases'].get('pon-calibration',b''))==[bp],'PON-calibration alias must refer to BOSA UBI volume'
    p,frontend=one(lambda p,d:'airoha,en7572' in dt.st(d.get('compatible',b'')),'optical frontend')
    assert frontend.get('nvmem-cells')==cal.get('phandle') and cal.get('phandle'),'frontend references BOSA calibration'
    print('PASS actual FIT MF UBI board: BOSA/RI distinct 256KiB logical targets, correct FDT aliases and NVMEM calibration/serial/MAC cells')
if __name__=='__main__':
    root=Path(sys.argv[1]); board=root/'etc/board.d/03_pon_data'
    assert board.is_file() and board.stat().st_mode&0o111
    helper=root/'usr/libexec/airoha-pon-data'
    assert helper.is_file() and helper.stat().st_mode&0o111
    check_targets(board,Path(sys.argv[2]))
