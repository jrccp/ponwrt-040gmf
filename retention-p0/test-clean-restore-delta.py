from pathlib import Path
import tempfile,shutil,subprocess
h=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as t:
 r=Path(t);a=r/'fresh';b=r/'retained';a.mkdir()
 def put(root,p,data):
  f=root/p;f.parent.mkdir(exist_ok=True,parents=True);f.write_text(data);return f
 for p in ('bin/busybox','etc/init.d/pon','usr/libexec/usbip-control/server.sh','lib/modules/new.ko','etc/config/network','etc/config/pon','etc/config/firewall','lib/apk/db/installed'):
  put(a,p,'NEW:'+p)
 shutil.copytree(a,b)
 allowed=r/'allow';allowed.write_text('etc/config/network\netc/config/pon\netc/config/firewall\n')
 for p in ('etc/config/network','etc/config/pon','etc/config/firewall'):put(b,p,'synthetic retained data')
 def run(ok):
  q=subprocess.run(['python',h/'verify-clean-restore-delta.py',a,b,allowed],capture_output=True,text=True);assert (q.returncode==0)==ok,q.stdout
 run(True); print('PASS same new system, explicit user data only')
 for p in ('bin/busybox','etc/init.d/old','lib/modules/old.ko','usr/share/rpcd/old.uc','usr/share/unknown-script','lib/apk/db/installed','etc/config/unlisted'):
  f=put(b,p,'old or unauthorized')
  run(False)
  f.unlink()
  if (a/p).exists():shutil.copy2(a/p,f)
  print('PASS blocked unexpected delta',p)
 p=b/'etc/config/pon';p.unlink();p.symlink_to('network');run(False);p.unlink();put(b,'etc/config/pon','synthetic retained data');print('PASS rejected link replacing allowed config')
 allowed.write_text(allowed.read_text()+'etc/init.d/old\n');run(False);print('PASS cannot authorize old init by arbitrary manifest')
 allowed.write_text('etc/config/network\netc/config/pon\netc/config/firewall\n')
 intent=r/'services';intent.write_text('pon enabled\n')
 (b/'etc/rc.d').mkdir(parents=True);(b/'etc/rc.d/S18pon').symlink_to('../init.d/pon')
 def service_run(ok):
  q=subprocess.run(['python',h/'verify-clean-restore-delta.py',a,b,allowed,intent],capture_output=True,text=True);assert (q.returncode==0)==ok,q.stdout
 service_run(True);print('PASS explicit enabled state via identical new init link')
 (b/'etc/rc.d/S18pon').unlink();(b/'etc/rc.d/S18pon').symlink_to('/tmp/old-pon');service_run(False);print('PASS rejects old or wrong service link target')
 (b/'etc/rc.d/S18pon').unlink();service_run(False);print('PASS enabled but no new link rejected')
 (a/'etc/rc.d').mkdir(parents=True);(a/'etc/rc.d/S18pon').symlink_to('../init.d/pon');intent.write_text('pon disabled\n');service_run(True);print('PASS explicit disabled service removes prior default link, does not copy script')
 allowed.write_text('usr/share/unknown-script\n');service_run(False);print('PASS explicit unknown usr/share program cannot be user data')
 print('TOTAL clean delta isolated fixture 15')
