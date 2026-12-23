#!/usr/bin/env python3
"""Run real candidate shell helpers and collision/boot policy fixtures.
No target devices, no production network. SHA-gated staging is run before tests.
"""
from pathlib import Path
import subprocess, tempfile, hashlib, os, shutil, json
H=Path(__file__).resolve().parent
N=0
def ok(msg,v):
 global N
 assert v,msg
 N+=1;print(f"PASS {N:02} {msg}")
def put(r,path,data,mode=0o600):
 p=r/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data);p.chmod(mode);return p
def sh(helper,r,cmd,inp=None):
 return subprocess.run(["sh","-c",'. "$1"; r="$2"; '+cmd,"--",str(helper),str(r)],text=True,input=inp,capture_output=True)
def stub(r,name,enabled):
 p=put(r,"etc/init.d/"+name,f'#!/bin/sh\ncase "$1" in enabled) exit {0 if enabled else 1};; enable|disable) printf "%s %s\\n" "{name}" "$1" >> "{r}/call.log"; exit 0;; *) exit 7;; esac\n',0o755)
 return p
def config(r,b):
 for k,v in {"network":"config bridge-vlan\n option vlan '123'\n list ports 'eth1:t'\n", "wireless":"config wifi-iface 'fixture'\n option ssid 'test-fixture'\n option key 'not-a-real-password'\n", "firewall":"config zone 'test'\n option input 'REJECT'\n", "dhcp":"config dhcp 'lan'\n option ignore '1'\n", "pon": "config xpon 'fixture'\n option mode 'xgpon'\n", "nikki":"config nikki 'config'\n option enabled '1'\n"}.items():
  if (k=="pon" and b=="233") or (k=="nikki" and b=="040"):continue
  put(r,"etc/config/"+k,v)
 return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/"etc/config").iterdir()}
with tempfile.TemporaryDirectory(prefix="retention-other-") as temp:
 for b,board,positive,negative in [("040","nokia,xg-040g-mf-ubi","dae","honk"),("233","jdcloud,re-cs-02","lucky","appfilter")]:
  stage=Path(temp)/("stage-"+b);base=stage/"package/base-files/files"
  for rel in ["etc/init.d/boot","lib/preinit/80_mount_root","sbin/sysupgrade","etc/sysupgrade.conf"]:
   dst=base/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(H/"pinned-source"/rel,dst)
  if b=="040":
   dst=stage/"package/wood/adguardhome/files/adguardhome.defaults";dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(H/"pinned-source/adguardhome.defaults",dst)
  subprocess.run(["python3",str(H/"stage-p0-retention.py"),str(stage),"--board",b,"--fixture"],check=True)
  helper=stage/"files/usr/libexec/jrccp-retention.sh"
  ok(b+" unchanged user-config file template at build time", (base/"etc/sysupgrade.conf").read_bytes()==(H/"pinned-source/etc/sysupgrade.conf").read_bytes())
  r=Path(temp)/("boot-"+b);(r/"overlay/upper").mkdir(parents=True)
  before=config(r,b)
  q=sh(helper,r,'jrccp_preinit_class "$r"')
  ok(b+" clean overlay classified fresh only with proof",q.stdout.strip()=="clean")
  put(r,"sysupgrade.tgz","not a real tar")
  q=sh(helper,r,'kind="$(jrccp_preinit_class "$r")"; jrccp_preinit_note "$r" "$kind"; jrccp_boot_prepare "$r"; echo "$JRCCP_BOOT_MODE"')
  ok(b+" malformed archive considered retained",q.returncode==0 and q.stdout.strip()=="retained")
  (r/"sysupgrade.tgz").unlink()
  q=sh(helper,r,'kind="$(jrccp_preinit_class "$r")"; jrccp_preinit_note "$r" "$kind"; jrccp_boot_prepare "$r"; echo "$JRCCP_BOOT_MODE"')
  ok(b+" interrupted reboot remains protected",q.stdout.strip()=="retained")
  ok(b+" fixture network/WLAN/firewall/DHCP config not rewritten",before=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (r/"etc/config").iterdir()})
  stub(r,positive,True);stub(r,negative,False);stub(r,"network",True)
  q=sh(helper,r,f'jrccp_capture_manifest "$r" "{board}"')
  ok(b+" service manifest actual enabled/disabled/absent",q.returncode==0 and positive+"=enabled\n" in q.stdout and negative+"=disabled\n" in q.stdout and "network=enabled\n" in q.stdout)
  manifest=put(r,"etc/jrccp-retention/service-intent.v1",q.stdout)
  q=sh(helper,r,f'jrccp_validate_manifest "$r/etc/jrccp-retention/service-intent.v1" "{board}"')
  ok(b+" correct manifest accepted",q.returncode==0)
  q=sh(helper,r,'jrccp_validate_manifest "$r/etc/jrccp-retention/service-intent.v1" "other-board"')
  ok(b+" wrong-board rejection",q.returncode!=0)
  q=sh(helper,r,f'jrccp_plan_service_intent "$r" "{board}"')
  ok(b+" positive sensitive pending and core link explicit", positive+" enabled pending-verified-restore-off" in q.stdout and negative+" disabled disable" in q.stdout and "network enabled restore-link" in q.stdout)
  q=sh(helper,r,f'jrccp_apply_negative_plan "$r" "{board}"')
  log=(r/"call.log").read_text()
  ok(b+" actual protected shell plan never starts sensitive services",q.returncode==0 and positive+" disable" in log and "network enable" in log and positive+" enable" not in log)
  q=sh(helper,r,f'jrccp_apply_negative_plan "$r" "{board}"')
  ok(b+" repeated plan does not replay old links", q.returncode==0 and (r/"call.log").read_text()==log)
  q=sh(helper,r,'jrccp_filter_backup_list',"/etc/config/network\n/etc/rc.d/S99fixture\n/etc/uci-defaults/user-restore\n/etc/sysupgrade.conf\n/usr/bin/old\n")
  ok(b+" data only filter",q.returncode==0 and q.stdout.splitlines()==["/etc/config/network","/etc/sysupgrade.conf"])
  for broad in ("/etc","/usr/","/etc/../usr/bin/old"):
   q=sh(helper,r,'jrccp_filter_backup_list',broad+"\n")
   ok(b+" reject recursive/escape path "+broad,q.returncode!=0)
  f=put(r,"etc/uci-defaults/99_fake","echo SENTINEL")
  q=sh(helper,r,'jrccp_default_provenance "$r" 99_fake')
  ok(b+" reject imported default without immutable ROM copy",q.returncode!=0)
  q=sh(helper,r,'jrccp_quarantine_default "$r" 99_fake')
  ok(b+" quarantine unknown imported script as nonexecuted evidence",q.returncode==0 and not f.exists() and len(list((r/"etc/jrccp-retention/quarantine").glob("default.*/entry")))==1)
  f=put(r,"etc/uci-defaults/99_factory","echo SAFE");put(r,"rom/etc/uci-defaults/99_factory","echo SAFE")
  ok(b+" exact ROM-equivalent recognized",sh(helper,r,'jrccp_default_provenance "$r" 99_factory').returncode==0)
  guarded="90-luci-app-daede-init" if b=="040" else "99_migrate_nikki"
  ok(b+" risky retained migration deferred",sh(helper,r,f'JRCCP_BOOT_MODE=retained; jrccp_default_action "{guarded}"').stdout.strip()=="skip")
  ok(b+" fresh migration allowed",sh(helper,r,f'JRCCP_BOOT_MODE=fresh; jrccp_default_action "{guarded}"').stdout.strip()=="run")
  # Explicit old boot-link on + all relevant UCI switches demonstrably off.
  binpath=r/"mockbin";binpath.mkdir()
  mock=put(r,"mockbin/uci","#!/usr/bin/env python3\nimport json,os,sys\na=json.load(open(os.environ['MOCK_UCI_STATE']));k=sys.argv[-1]\nif k not in a:sys.exit(1)\nprint(a[k])\n",0o755)
  ustate=r/"uci-state.json"
  prior_path=os.environ["PATH"]
  os.environ["PATH"]=str(binpath)+":"+prior_path;os.environ["MOCK_UCI_STATE"]=str(ustate)
  try:
   if b=="040":
    values={"dae.config.enabled":"0","honk.config.enabled":"false","adguardhome.config.enabled":"no"}
    primary="dae.config.enabled"
   else:
    values={"lucky.@lucky[0]":"lucky","lucky.@lucky[0].enabled":"0","lucky.@lucky[1]":"lucky","lucky.@lucky[1].enabled":"off","nikki.config.enabled":"0"}
    primary="lucky.@lucky[1].enabled"
   ustate.write_text(json.dumps(values))
   q=sh(helper,r,f'jrccp_plan_service_intent "$r" "{board}"')
   ok(b+" explicit old on-link and all UCI-off safely preserve link",q.returncode==0 and positive+" enabled restore-link-uci-off" in q.stdout)
   # Reapply only in isolated fixture, never on a router.
   (r/"etc/jrccp-retention/service-plan-applied.v1").unlink()
   (r/"call.log").unlink()
   q=sh(helper,r,f'jrccp_apply_negative_plan "$r" "{board}"')
   log=(r/"call.log").read_text()
   ok(b+" actual old UCI-off plan only enables link; no service start",q.returncode==0 and positive+" enable" in log and " start" not in log)
   values[primary]="1";ustate.write_text(json.dumps(values))
   q=sh(helper,r,f'jrccp_plan_service_intent "$r" "{board}"')
   ok(b+" any ON switch remains protected pending",positive+" enabled pending-verified-restore-off" in q.stdout)
   values.pop(primary);ustate.write_text(json.dumps(values))
   q=sh(helper,r,f'jrccp_plan_service_intent "$r" "{board}"')
   ok(b+" missing UCI switch is not inferred OFF",positive+" enabled pending-verified-restore-off" in q.stdout)
   second="honk" if b=="040" else "nikki"
   q=sh(helper,r,f'jrccp_safe_off_link "$r" "{board}" "{second}"')
   ok(b+" second known init guard explicit OFF detected",q.returncode==0)
   unsupported="usbipd" if b=="040" else "samba4"
   q=sh(helper,r,f'jrccp_safe_off_link "$r" "{board}" "{unsupported}"')
   ok(b+" protected sharing never qualifies from UCI-off link logic",q.returncode!=0)
  finally:
   os.environ["PATH"]=prior_path;os.environ.pop("MOCK_UCI_STATE",None)
  q=sh(helper,r,'jrccp_filter_backup_list',"/tmp/usbip-state\n./tmp/usbip-state\n./var/run/usbip-control-v4/owned\n/etc/config/network\n/usr/share/rpcd/old.uc\n")
  ok(b+" filter excludes runtime leases and stale rpcd code",q.returncode==0 and q.stdout.strip()=="/etc/config/network")
  q=sh(helper,r,f'jrccp_select_current_data "$r" "{board}"',"/etc/config/network\n")
  ok(b+" leaf-only selected ordinary config",q.returncode==0 and q.stdout.strip()=="/etc/config/network")
  q=sh(helper,r,f'jrccp_select_current_data "$r" "{board}"',"/etc/config/\n")
  ok(b+" recursive conffile directory rejected before archive",q.returncode!=0)
  (r/"etc/config/arbitrary-link").symlink_to("network")
  q=sh(helper,r,f'jrccp_select_current_data "$r" "{board}"',"/etc/config/arbitrary-link\n")
  ok(b+" arbitrary configuration symlink requires migration",q.returncode!=0)
  (r/"etc/samba").mkdir(parents=True)
  (r/"etc/samba/smb.conf").symlink_to("/var/etc/smb.conf")
  q=sh(helper,r,f'jrccp_select_current_data "$r" "{board}"',"/etc/samba/smb.conf\n")
  ok(b+" Samba generated runtime link omission only admitted for 233",(q.returncode==0 and not q.stdout) if b=="233" else q.returncode!=0)
  if b=="040":
   # Stock theme backup is preserved, not silently filtered, while unsupported
   # theme files are refused for manual migration.
   q=sh(helper,r,'jrccp_filter_backup_list',"/www/luci-static/argon/background/README.md\n/www/luci-static/argon/background/user image.png\n/etc/config/pon\n")
   ok("040 valid theme data and PON preserved in future backup list",q.returncode==0 and len(q.stdout.splitlines())==3)
   q=sh(helper,r,'jrccp_filter_backup_list',"/www/luci-static/argon/background/code.svg\n")
   ok("040 unsupported theme item is blocked rather than silently discarded",q.returncode!=0)
   q=sh(helper,r,'jrccp_filter_backup_list',"/etc/jrccp-retention/migration-status.v1\n/etc/config/pon\n")
   ok("040 old migration proof is not copied into new backup",q.returncode==0 and q.stdout.strip()=="/etc/config/pon")
   stub(r,"pon",False)
   q=sh(helper,r,f'jrccp_capture_manifest "$r" "{board}"')
   ok("040 explicit old PON init disabled state captured",q.returncode==0 and "pon=disabled\n" in q.stdout)
   legacy=put(r,"etc/uci-defaults/10_disable_services","/etc/init.d/pon disable\nexit 0\n",0o755)
   original=legacy.read_bytes()
   q=sh(helper,r,'jrccp_escrow_legacy_intent "$r"')
   copies=list((r/"etc/jrccp-retention/quarantine").glob("legacy-disable.*"))
   ok("040 legacy intent escrow moves active hook only after exact copy",q.returncode==0 and not legacy.exists() and len(copies)==1 and copies[0].read_bytes()==original and copies[0].stat().st_mode&0o777==0o600)
   ok("040 escrow records only pending full verification", (r/"etc/jrccp-retention/migration-status.v1").read_text().strip()=="pending-full-verification")
   for hook in ("90-honk-autostart","30_luci-theme-argon","30_luci-theme-bootstrap","50-root-passwd","50-dropbear"):
    q=sh(helper,r,f'JRCCP_BOOT_MODE=retained; jrccp_default_action "{hook}"')
    ok("040 hold retained mutator "+hook,q.stdout.strip()=="skip")
   ok("040 staged preinit blocks false success after tar extraction error","migration-status.v1 extraction-failed" in (base/"lib/preinit/80_mount_root").read_text() and "restore error, defaults held" in (base/"etc/init.d/boot").read_text())
   oldhook=put(r,"etc/uci-defaults/90-honk-autostart","safe-ROM-fixture",0o755)
   put(r,"rom/etc/uci-defaults/90-honk-autostart","safe-ROM-fixture",0o755)
   digest=hashlib.sha256(oldhook.read_bytes()).hexdigest()
   q=sh(helper,r,'jrccp_defer_known_rom_default "$r" 90-honk-autostart')
   ok("040 held ROM default leaves only tiny hash, immutable body preserved",q.returncode==0 and not oldhook.exists() and (r/"rom/etc/uci-defaults/90-honk-autostart").read_text()=="safe-ROM-fixture" and (r/"etc/jrccp-retention/deferred-defaults/90-honk-autostart").read_text().strip()==digest)
   ok("040 normal boot with no defaults avoids commit/sync", 'if [ "$JRCCP_BOOT_MODE" = normal ]; then set -- ./*' in (base/"etc/init.d/boot").read_text())
   for hook in "00_uhttpd_ubus|10-fstab|10_migrate-shadow|11_network-migrate-bridges|12_network-generate-ula|14_migrate-dhcp-release|14_network-generate-duid|15_migrate-time-zonename|50-dnsmasq-migrate-ipset.sh|50-dnsmasq-migrate-resolv-conf-auto.sh|50-migrate-rpcd-ubus-sock.sh|60_luci-mwan3|mwan3-migrate-flush_conntrack|adguardhome".split("|"):
    q=sh(helper,r,f'JRCCP_BOOT_MODE=retained; jrccp_default_action "{hook}"')
    ok("040 hold existing core/plugin hook "+hook,q.stdout.strip()=="skip")
    q=sh(helper,r,f'JRCCP_BOOT_MODE=fresh; jrccp_default_action "{hook}"')
    ok("040 fresh generic hook "+hook,q.stdout.strip()=="run")
   # Replay exact patched upstream migration with paths relocated and UCI stub.
   agh=stage/"package/wood/adguardhome/files/adguardhome.defaults"
   qroot=Path(temp)/"agh-collision"
   old=put(qroot,"etc/adguardhome.yaml","OLD-FIXTURE")
   new=put(qroot,"etc/adguardhome/adguardhome.yaml","NEW-FIXTURE")
   put(qroot,"tmp/jrccp-boot-mode.v1","retained\n")
   svc=put(qroot,"etc/init.d/adguardhome","#!/bin/sh\ncase \"$1\" in running) exit 1;; start|stop) printf '%s\\n' \"$1\" >> \""+str(qroot/"service.log")+"\";; esac\n",0o755)
   mock=put(qroot,"mockbin/uci","#!/bin/sh\n[ \"$1\" = -q ] && shift\ncase \"$2\" in adguardhome.config.config) printf '%s\\n' '"+str(old)+"';; *) exit 1;; esac\n",0o755)
   body=agh.read_text().replace("/etc/",str(qroot/"etc")+"/").replace('"/etc"', '"'+str(qroot/"etc")+'"').replace("/tmp/jrccp-boot-mode.v1",str(qroot/"tmp/jrccp-boot-mode.v1"))
   rt=subprocess.run(["sh","-c",body],env=dict(os.environ,PATH=str(mock.parent)+":"+os.environ["PATH"]),text=True,capture_output=True)
   ok("040 actual modified AGH collision leaves both data files unchanged",rt.returncode!=0 and old.read_text()=="OLD-FIXTURE" and new.read_text()=="NEW-FIXTURE")
   start_func=body[body.index("start_service() {"):body.index("\nstop_service()")]
   rt=subprocess.run(["sh","-c",start_func+"\nstart_service"],check=True)
   ok("040 actual modified AGH start helper suppressed during retained boot",not (qroot/"service.log").exists())
 print(f"PASS TOTAL {N}; fixed source staging and shell fixtures only; no hardware upgrade or sensitive service positive activation")

