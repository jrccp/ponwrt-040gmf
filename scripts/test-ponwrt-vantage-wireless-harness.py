#!/usr/bin/env python3
"""Run actual FIT Vantage backend in pinned upstream persistent ucode VM harness."""
from pathlib import Path
import hashlib,json,re,subprocess,sys,tempfile
backend,tests_repo,ucode=map(Path,sys.argv[1:4])
PIN='5cd698786d6ea05954f37c52282dac779933b460'
assert subprocess.check_output(['git','-C',str(tests_repo),'rev-parse','HEAD'],text=True).strip()==PIN
tests=tests_repo/'tests/ucode'
harness=(tests/'harness.uc').read_text()
stub=(tests/'stubs/ubus.uc').read_text()
assert 'if (global.STUB.bus_open)' in harness and 'left a connection open' in harness
assert 'global.STUB.bus_open = true' in stub and 'global.STUB.bus_open = false' in stub
actual=backend.read_bytes()
before='075f861a579bd1511852b210e788f44aafc5b78cfc5e55b4eb5194677b4c7a52'
after='21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e'
assert hashlib.sha256(actual).hexdigest()==after,'actual FIT backend must match official fix'
old=b"\t\t\tlet reply = connect()?.call('network.wireless', 'status');\n"
new=b"\t\t\t// rpcd keeps this VM alive across dashboard polls.\n\t\t\tconst conn = connect();\n\t\t\tlet reply = conn?.call('network.wireless', 'status');\n\t\t\tconn?.disconnect();\n\n"
negative=actual.replace(new,old,1)
assert hashlib.sha256(negative).hexdigest()==before,'negative fixture must reproduce exact leaking source'
cases=[
    {'method':'wireless','ubus':{'network.wireless status':{'radio0':{'up':True,'config':{},'interfaces':[]}}}},
    {'method':'wireless','ubus':{'network.wireless status':{}}},
    {'method':'wireless','ubus':False},
    {'method':'wireless','ubus':{}}
]
def run(src,selected):
    with tempfile.TemporaryDirectory() as t:
        d=Path(t); net=d/'net';net.mkdir();board=d/'board.json';names=d/'vantage';override=d/'override';plugin=d/'luci.vantage';f=d/'cases.json'
        s=src.decode()
        for key,value in {'NET':net,'BOARD':board,'CONFIG_FILE':names,'CONFIG_OVERRIDE':override}.items():
            s,n=re.subn(r'(?m)^const '+key+r' = .*$',lambda m:'const '+key+' = '+json.dumps(str(value))+';',s)
            assert n==1,(key,n)
        plugin.write_text(s)
        f.write_text(json.dumps(selected))
        args=[str(ucode),'-L',str(tests/'stubs')]
        lib=ucode.parent.parent/'lib/ucode'
        if lib.is_dir():args+=['-L',str(lib)]
        args+=['-D','PLUGIN='+str(plugin),'-D','CASES='+str(f),'-D','NET='+str(net),'-D','VANTAGE_FILE='+str(names),'-D','OVERRIDE='+str(override),str(tests/'harness.uc')]
        return subprocess.run(args,text=True,capture_output=True,timeout=120)
bad=run(negative,cases[:1])
assert bad.returncode!=0 and 'ubus stub: wireless left a connection open' in bad.stderr,(bad.returncode,bad.stderr[:1000])
print('PASS exact original backend negative control exposes leaked ubus stub connection')
good=run(actual,cases*512)
assert good.returncode==0,(good.returncode,good.stderr[:2000])
out=json.loads(good.stdout)
assert len(out)==2048 and all(x['status']==0 for x in out)
assert any(x['reply'] for x in out), 'successful status fixture must actually expose a radio'
print('PASS actual FIT backend 2048 wireless polls in one persistent ucode VM, per-poll ubus disconnect assertion; upstream test doubles, physical FD validation separate')
