from pathlib import Path
import tempfile,sys,subprocess,os
s=Path(sys.argv[1]).read_text()
f=s[s.index('device_identity() {'):s.index('device_eligible() {')]
with tempfile.TemporaryDirectory(prefix='usbip-stat-contract-') as t:
 r=Path(t);p=r/'usb'/'1-1';p.mkdir(parents=True)
 for n,v in [('devnum','2'),('idVendor','1234'),('idProduct','5678')]: (p/n).write_text(v+'\n')
 f=f.replace('/sys/bus/usb/devices',str(r/'usb'))
 body='device_real(){ return 0; }; '+f+'\nreason=unsupported\nif device_identity 1-1; then printf "OK %s\\n" "$inode"; else printf "%s\\n" "$reason"; exit 1; fi'
 b=r/'fakebin';b.mkdir()
 q=subprocess.run(['/bin/sh','-c',body],env=dict(os.environ,PATH=str(b)),capture_output=True,text=True);assert q.returncode==1 and q.stdout.strip()=='stat_missing'
 print('PASS missing stat fails closed with explicit error')
 st=b/'stat';st.write_text('#!/bin/sh\nexit 1\n');st.chmod(0o755)
 q=subprocess.run(['/bin/sh','-c',body],env=dict(os.environ,PATH=str(b)),capture_output=True,text=True);assert q.returncode==1 and q.stdout.strip()=='stat_failed'
 print('PASS unsuccessful stat fails closed with explicit error')
 q=subprocess.run(['/bin/sh','-c',body],capture_output=True,text=True);assert q.returncode==0 and q.stdout.strip()=='OK '+str(p.stat().st_ino)
 print('PASS host oracle only: exact inode retained; candidate target stat must be verified in final image')
 print('TOTAL USBIP stat contract 3')
