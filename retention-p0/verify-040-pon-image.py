from pathlib import Path
import sys, tempfile, subprocess, os, shutil
root=Path(sys.argv[1]).resolve(); qemu=shutil.which('qemu-aarch64'); assert qemu
with tempfile.TemporaryDirectory(prefix='040-pon-read-') as tmp:
 r=Path(tmp);cfgdir=r/'config';cfgdir.mkdir();log=r/'pon.log';cfg=cfgdir/'pon'
 def put(p,s,mode=0o600):p.write_text(s);p.chmod(mode);return p
 uci=put(r/'uci-actual','#!/bin/sh\nexec "'+qemu+'" -L "'+str(root)+'" "'+str(root/'sbin/uci')+'" "$@"\n',0o755)
 put(r/'uci-relocated.sh',(root/'lib/config/uci.sh').read_text().replace('/sbin/uci',str(uci)))
 fn=put(r/'functions-relocated.sh',(root/'lib/functions.sh').read_text().replace('/lib/config/uci.sh',str(r/'uci-relocated.sh')))
 stub=put(r/'ponctl-stub','#!/bin/sh\nprintf "%s\\n" "$*" >> "$PON_FIXTURE_LOG"\n[ "$PON_STUB_FAIL" != 1 ]\n',0o755)
 pon=put(r/'pon-relocated.sh',(root/'etc/init.d/pon').read_text().replace('/usr/sbin/ponctl',str(stub)))
 normal="""config xpon 'line0'
 option device 'pon0'
 option mode 'xgpon'
 option serial_number 'TEST12345678'
 option registration_id 'text:synthetic-only'
config omci 'line0_omci'
 option line 'line0'
 option device 'omci0'
config oam 'line0_oam'
 option line 'line0'
 option device 'oam0'
"""
 env=dict(os.environ,UCI_CONFIG_DIR=str(cfgdir),PON_FIXTURE_LOG=str(log))
 def run(text,init,cmd,fail=False):
  cfg.write_text(text);log.unlink(missing_ok=True)
  q=subprocess.run([qemu,'-L',root,root/'bin/busybox','sh','-c','. "$1"; . "$2"; '+cmd,'--',fn,init],env=dict(env,PON_STUB_FAIL='1' if fail else '0'),capture_output=True,text=True)
  return q.returncode,log.read_text().splitlines() if log.exists() else [],q.stderr
 for name,f,rc,num,fail in [('valid',normal,0,2,False),('missing-device',normal.replace(" option device 'pon0'\n",''),1,0,False),('unknown-old-type',normal.replace('config xpon','config oldpon'),1,0,False),('wrong-device',normal.replace("'pon0'","'pon1'"),1,0,False),('duplicate-line',normal+"\nconfig xpon 'other'\n option device 'pon0'\n",1,0,False),('apply-failure',normal,1,1,True)]:
  q,args,e=run(f,pon,'start_service',fail);assert (q,len(args))==(rc,num),(name,q,len(args),e);print('PASS target PON actual UCI + init, stub effect',name,q,num)
  if name=='valid':assert args==['--device pon0 mode set xgpon','--device pon0 identity set --serial TEST12345678 --registration-id text:synthetic-only']
 cmd='ip(){ printf "%s\\n" "ip $*" >> "$PON_FIXTURE_LOG"; [ "$PON_STUB_FAIL" != 1 ]; }; procd_open_instance(){ :; }; procd_set_param(){ [ "$1" != command ] || printf "%s\\n" "$*" >> "$PON_FIXTURE_LOG"; }; procd_close_instance(){ :; }; start_service'
 for n,f,rc,num,fail in [('valid',normal,0,2,False),('missing-control',normal.replace(" option device 'omci0'\n",''),1,0,False),('duplicate-control',normal+"\nconfig omci 'other'\n option line 'line0'\n option device 'omci0'\n",1,0,False),('apply-failure',normal,1,1,True)]:
  q,args,e=run(f,root/'etc/init.d/airoha-pond',cmd,fail);assert (q,len(args))==(rc,num),(n,q,len(args),e);print('PASS target daemon actual UCI + init, stub effect',n,q,num)
 print('TOTAL target actual PON and pond read/effect fixtures 10; no hardware/optical commands')
