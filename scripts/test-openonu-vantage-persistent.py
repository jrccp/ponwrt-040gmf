#!/usr/bin/env python3
"""Run the actual FIT Vantage plugin in a persistent ucode VM, with upstream #343 connection tracking."""
import hashlib, os, pathlib, shutil, subprocess, sys, tempfile
feed=pathlib.Path(sys.argv[1]).resolve(); plugin=pathlib.Path(sys.argv[2]).resolve(); ucode=pathlib.Path(sys.argv[3]).resolve()
assert hashlib.sha256(plugin.read_bytes()).hexdigest()=='21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e'
assert ucode.is_file()
def blob(p):
    d=p.read_bytes(); return hashlib.sha1(f'blob {len(d)}\0'.encode()+d).hexdigest()
with tempfile.TemporaryDirectory(prefix='vantage-persistent-vm-') as tmp:
    dst=pathlib.Path(tmp)/'vantage'
    shutil.copytree(feed,dst,ignore=shutil.ignore_patterns('.git'))
    h=dst/'tests/ucode/harness.uc'; u=dst/'tests/ucode/stubs/ubus.uc'; js=dst/'tests/plugin.test.js'
    assert blob(h)=="e6af8d5262e57f4c505d4437d1814639100bc282" and blob(u)=="75957c2cd7443a5819a1e0523a8b9e22f4cb5ea5" and blob(js)=="157cfe3ad44acebd2b3e810789130d19bdf71504"
    source=h.read_text(); marker='\tif (c.override)\n\t\tunlink(OVERRIDE);\n'
    assert source.count(marker)==1
    h.write_text(source.replace(marker,'\tif (global.STUB.bus_open)\n\t\tdie(sprintf(\'ubus stub: %s left a connection open\', c.method));\n\n'+marker,1))
    u.write_text("// Test double for ucode's ubus module: replies from global STUB.ubus,\n// keyed 'object method', or false when the bus is unavailable.\n// Fails closed: any call but network.wireless\n// status stops the run.\n'use strict';\n\nfunction connect() {\n\tif (global.STUB.ubus === false)\n\t\treturn null;\n\tif (global.STUB.bus_open)\n\t\tdie('ubus stub: second connection');\n\n\tglobal.STUB.bus_open = true;\n\treturn {\n\t\tcall: function(obj, method, args) {\n\t\t\tif (!global.STUB.bus_open || obj != 'network.wireless' || method != 'status')\n\t\t\t\tdie(sprintf('ubus stub: call %J %J', obj, method));\n\n\t\t\treturn global.STUB.ubus?.[`${obj} ${method}`];\n\t\t},\n\t\tdisconnect: function() {\n\t\t\tif (!global.STUB.bus_open)\n\t\t\t\tdie('ubus stub: already disconnected');\n\t\t\tglobal.STUB.bus_open = false;\n\t\t}\n\t};\n}\n\nexport { connect };\n")
    extra=r'''
test('jrccp persistent wireless polls actual FIT plugin and old negative control', () => {
    assert.ok(UCODE, 'real host ucode is mandatory');
    const fixed = fs.readFileSync(process.env.VANTAGE_FIT_PLUGIN, 'utf8');
    const old = fixed.replace("\t\t\t// rpcd keeps this VM alive across dashboard polls.\n\t\t\tconst conn = connect();\n\t\t\tlet reply = conn?.call('network.wireless', 'status');\n\t\t\tconn?.disconnect();\n\n", "\t\t\tlet reply = connect()?.call('network.wireless', 'status');\n");
    assert.notEqual(old, fixed);
    const cases = Array.from({length:1024}, (_,i)=>({
        method:'wireless',
        ubus: i%4===0 ? {'network.wireless status':{radio0:{up:true,interfaces:[]}}}
              : i%4===1 ? {} : i%4===2 ? false : {'network.wireless status':null}
    }));
    const negative=spawnUcode(cases.slice(0,8),old);
    assert.notEqual(negative.status,0);
    assert.match(negative.stderr,/left a connection open/);
    const actual=runUcode(cases,fixed);
    assert.equal(actual.length,1024);
    assert.ok(actual.every(r=>r.status===0));
    console.log('PASS JRCCP 1024 polls in one persistent ucode VM, old negative returned leaked connection');
});
'''
    with js.open('a') as f: f.write(extra)
    p=subprocess.run(['node','--test','--test-name-pattern','jrccp persistent',str(js)],env=dict(os.environ,UCODE=str(ucode),VANTAGE_FIT_PLUGIN=str(plugin)),text=True,capture_output=True,timeout=90)
    print(p.stdout);print(p.stderr)
    assert p.returncode==0 and 'PASS JRCCP 1024 polls' in p.stdout
