#!/usr/bin/env python3
"""Board-specific staging of a conservative common P0 candidate.
No flash/host settings. This is a safety candidate, not completed positive-service restoration.
Inputs: exact locked PonWrt/ImmortalWrt source after package staging.
"""
from pathlib import Path
import argparse, hashlib, shutil, subprocess
P=argparse.ArgumentParser();P.add_argument("tree",type=Path);P.add_argument("--board",choices=["040","233"],required=True);P.add_argument("--fixture",action="store_true");A=P.parse_args()
H=Path(__file__).resolve().parent;ROOT=A.tree.resolve();BASE=ROOT/"package/base-files/files";OVER=ROOT/"files"
board={"040":"nokia,xg-040g-mf-ubi","233":"jdcloud,re-cs-02"}[A.board]
services_common="network firewall dnsmasq odhcpd dropbear rpcd uhttpd cron sysntpd"
services_extra={"040":"pon airoha-pond airoha-pon-debug airoha-irq-affinity ponwrt-net-tune ubihealthd dae honk adguardhome mwan3 usbipd usbip-control-gateway usbip-control-watchdog appfilter omcproxy lucky ttyd p910nd cupsd",
                "233":"lucky appfilter samba4 wsdd2 ttyd autoreboot vlmcsd nikki https-dns-proxy collectd luci_statistics usbmuxd xl2tpd p910nd cupsd"}[A.board]
sensitive={"040":"dae honk adguardhome mwan3 usbipd usbip-control-gateway usbip-control-watchdog appfilter omcproxy lucky ttyd p910nd cupsd",
           "233":services_extra}[A.board]
# Exact stock files common to both pinned source trees.
checks={"etc/init.d/boot":"c0ae7cf1c94a6b4170f190059049a0387b56969f5a21d137f61a50107a5cf8dd",
        "lib/preinit/80_mount_root":"49dd41d36e10a3d6d0c2d7598ba84c13f20a72236aeb2999b65866e5994cebe6",
        "sbin/sysupgrade":"89ae066aeaebe56f8b8b2059f6e11b7eb0fef5f2f028a11e1eee6fd42e8a1bd8",
        "etc/sysupgrade.conf":"9e87b05fe2f12c84d1c465b396322748479f64bc40e5bab061887f0bd95020a6"}
def sha(b):return hashlib.sha256(b).hexdigest()
def exact(p,d):
 b=p.read_bytes();assert sha(b)==d,(p,sha(b),d);return b.decode()
def once(s,a,b):
 assert s.count(a)==1,repr(a);return s.replace(a,b,1)
old={k:exact(BASE/k,v) for k,v in checks.items()}
def safe_write(p,s,mode=None):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s)
 if mode is not None:p.chmod(mode)
 print("PATCH",p.relative_to(ROOT),sha(p.read_bytes()))
helper=exact(H/"jrccp-retention-common.sh","d19c4c633c077a0fe5b0f4d50333d0f92e72200b038bc966509a66da603d160a")
helper=helper.replace("# RE-SS-01 generic retained-config gate.","# "+board+" generic retained-config gate.")
lines=helper.splitlines()
for i,s in enumerate(lines):
 if s.startswith("jrccp_services="):lines[i]="jrccp_services='"+services_common+" "+services_extra+"'"
 if s.startswith("jrccp_sensitive="):lines[i]="jrccp_sensitive='"+sensitive+"'"
helper="\n".join(lines)+"\n"
helper=once(helper,'[ "$board" = jdcloud,re-ss-01 ] || return 1','[ "$board" = '+board+' ] || return 1')
helper=once(helper,'local file="$1" board="$2"\n    [ -f "$file" ]','local file="$1" board="$2"\n    [ "$board" = '+board+' ] || return 1\n    [ -f "$file" ]')
helper=once(helper,'local neg\n    neg=','local neg\n    [ "$board" = '+board+' ] || return 1\n    neg=')
# Only data file paths. Deny ambiguous parent dirs that could recursively include executable subtrees.
helper=once(helper,'{ p=normalized($0);','{ p=normalized($0);\n        if(p=="etc" || p=="etc/" || p=="usr" || p=="usr/" || p=="overlay" || p=="overlay/") {bad=1;next}')
# Preserve interrupted transaction state; reject symlink parents and targets.
helper=once(helper,'local target="$1" value="$2" tmp\n    umask 077\n    mkdir -p','local target="$1" value="$2" tmp\n    umask 077\n    [ ! -L "$target" ] && [ ! -L "${target%/*}" ] || return 1\n    mkdir -p'.replace('\\$','$'))
# Older default hooks that change configuration, permissions or activate services are NOT run unconditionally
# on retained settings. Missing/old schema stays preserved in pending mode pending specific migration proof.
extra_defaults={"040":"90-luci-app-daede-init|99-usbip-control-no-boot",
                "233":"99_init_nikki|99_firewall_nikki|99_migrate_nikki"}[A.board]
helper=once(helper,"991_custom_settings|992_set-wifi-uci.sh",extra_defaults+"|991_custom_settings|992_set-wifi-uci.sh")
# Deduplicate factory selector cases from shared original when injected.
if A.board=="040":
 helper=once(helper,"90-luci-app-daede-init|99-usbip-control-no-boot|991_custom_settings","90-luci-app-daede-init|991_custom_settings")
if A.board=="233":
 helper=once(helper,"99_init_nikki|99_firewall_nikki|99_migrate_nikki|991_custom_settings","99_init_nikki|99_migrate_nikki|991_custom_settings")
helper=once(helper,'function normalized(p){sub(/^\\//,"",p);return p}','function normalized(p){while(sub(/^\\.\\//,"",p)){};sub(/^\\//,"",p);return p}')
helper=once(helper,'if(p~/^(etc','if(p~/^(tmp|run|proc|sys|dev|overlay|rom)(\\/|$)|^var\\/(run|lock|tmp)(\\/|$)|^usr\\/share\\/(rpcd|ucode|luci)(\\/|$)/) next;\n        if(p~/^(etc')
helper=once(helper,'*" $svc "*) printf \'%s %s %s\\n\' "$svc" "$state" pending-verified-restore-off ;;', 
                 '*" $svc "*) if jrccp_safe_off_link "$r" "$board" "$svc"; then printf \'%s %s %s\\n\' "$svc" "$state" restore-link-uci-off; else printf \'%s %s %s\\n\' "$svc" "$state" pending-verified-restore-off; fi ;;')
helper=once(helper,'restore-link)', 'restore-link|restore-link-uci-off)')
if A.board=="040":
 # Stock keep.d explicitly preserves only static Argon branding/background. Keep
 # accepted data names; unsupported files in those directories require local migration.
 helper=once(helper,'if(p~/^(etc',r'''if(p~/^www\/luci-static\/argon\/(branding|background)\//) {
          q=p; sub(/^.*\//,"",q);
          if(p=="www/luci-static/argon/background/README.md" ||
             p=="www/luci-static/argon/branding/current.json" ||
             (p~/^www\/luci-static\/argon\/branding\/image-[0-9a-f]+\.(png|webmanifest)$/ && ((length(q)==74 && q~/\.png$/) || (length(q)==82 && q~/\.webmanifest$/))) ||
             p~/^www\/luci-static\/argon\/background\/[A-Za-z0-9][A-Za-z0-9._ -]*\.(jpg|jpeg|png|gif|webp|mp4|webm)$/) {print $0;next}
          bad=1;next
        }
        if(p~/^(etc''')
 # Retained settings are never overwritten by these verified actual prior
 # firstboot scripts. Put their untouched copies into private escrow for migration audit.
 helper=once(helper,'90-luci-app-daede-init|991_custom_settings','90-luci-app-daede-init|90-honk-autostart|30_luci-theme-argon|30_luci-theme-bootstrap|50-root-passwd|50-dropbear|00_uhttpd_ubus|10-fstab|10_migrate-shadow|11_network-migrate-bridges|12_network-generate-ula|14_migrate-dhcp-release|14_network-generate-duid|15_migrate-time-zonename|50-dnsmasq-migrate-ipset.sh|50-dnsmasq-migrate-resolv-conf-auto.sh|50-migrate-rpcd-ubus-sock.sh|60_luci-mwan3|mwan3-migrate-flush_conntrack|adguardhome|991_custom_settings')
 helper=once(helper,r'boot-state\.v1|last-service-plan\.v1',r'boot-state\.v1|migration-status\.v1|deferred-defaults(\/.*)?|last-service-plan\.v1')
 helper += r'''

# A verified new-ROM hook already has an immutable copy in /rom. Record only
# basename+hash as held migration evidence, not a second program copy.
jrccp_defer_known_rom_default() {
 local r="$1" name="$2" hash
 jrccp_default_provenance "$r" "$name" || return 1
 hash="$(sha256sum "$r/rom/etc/uci-defaults/$name")" || return 1
 jrccp_atomic "$r/etc/jrccp-retention/deferred-defaults/$name" "${hash%% *}" || return 1
 rm -f -- "$r/etc/uci-defaults/$name"
}
# Preserve legacy service intent without executing or deleting its original bytes.
jrccp_escrow_legacy_intent() {
  local r="$1" from target d
  from="$r/etc/uci-defaults/10_disable_services"
  [ -e "$from" ] || return 0
  [ -f "$from" ] && [ ! -L "$from" ] || return 1
  umask 077
  d="$r/etc/jrccp-retention/quarantine"
  [ ! -L "$d" ] && mkdir -p "$d" || return 1
  target="$(mktemp "$d/legacy-disable.XXXXXX")" || return 1
  cp -p "$from" "$target" && cmp -s "$from" "$target" && chmod 0600 "$target" || return 1
  # Remove the active default-hook pathname only after byte-identical escrow.
  rm -f -- "$from" || return 1
  jrccp_atomic "$r/etc/jrccp-retention/migration-status.v1" pending-full-verification
}
'''
helper += exact(H/"safe-off-link.sh","f28e9e0531ba52a2feb1198e211bc11c6782ab4852324ed90a55243579c09db6")
helper += exact(H/"archive-guard.sh","580b2182b4d41dda310c82d5e7769c65a1b1302cb22128bd558404c3bb6143b5")
safe_write(OVER/"usr/libexec/jrccp-retention.sh",helper,0o755)
p="lib/preinit/80_mount_root";s=old[p]
s=once(s,'\tmount_root start "$(compose_rootfs_mount_options)"\n\tboot_run_hook preinit_mount_root','''\tmount_root start "$(compose_rootfs_mount_options)"
\t# Use the new firmware helper, not a helper shadowed by a restored overlay.
\tif [ -r /rom/usr/libexec/jrccp-retention.sh ]; then . /rom/usr/libexec/jrccp-retention.sh; else . /usr/libexec/jrccp-retention.sh; fi
\tlocal jrccp_class
\tjrccp_class="$(jrccp_preinit_class "")"
\tboot_run_hook preinit_mount_root''')
s=once(s,'\t\tsync\n\t}\n}','''\t\tsync
\t}
\tjrccp_preinit_note "" "$jrccp_class" || echo "jrccp retention: classification write failed; defaults blocked"
}''')
s=once(s,'\t[ -f /sysupgrade.tgz -o -f /tmp/sysupgrade.tar ] && {','\t# A malformed or untrusted archive is never extracted into the new root.\n\t# A rejected archive stays present locally for maintenance/recovery; no factory defaults run.\n\tif [ "$jrccp_class" = archive ]; then\n\t\tif { [ -e /sysupgrade.tgz ] && [ -e /tmp/sysupgrade.tar ]; } ||\n\t\t   { [ -e /sysupgrade.tgz ] && ! jrccp_validate_archive /sysupgrade.tgz gzip "$(cat /tmp/sysinfo/board_name)"; } ||\n\t\t   { [ -e /tmp/sysupgrade.tar ] && ! jrccp_validate_archive /tmp/sysupgrade.tar plain "$(cat /tmp/sysinfo/board_name)"; } ||\n\t\t   { [ ! -f /sysupgrade.tgz ] && [ ! -f /tmp/sysupgrade.tar ]; }; then\n\t\t\tjrccp_preinit_note "" archive || :\n\t\t\techo "jrccp retention: backup rejected, manual recovery required"\n\t\t\treturn 0\n\t\tfi\n\tfi\n\t[ -f /sysupgrade.tgz -o -f /tmp/sysupgrade.tar ] && {')
if A.board=="040":
 s=once(s,'echo "jrccp retention: backup rejected, manual recovery required"','jrccp_atomic /etc/jrccp-retention/migration-status.v1 archive-rejected || :\n\t\t\techo "jrccp retention: backup rejected, manual recovery required"')
 s=once(s,'[ -f /sysupgrade.tgz ] && tar xzf /sysupgrade.tgz\n\t\t[ -f /tmp/sysupgrade.tar ] && tar xf /tmp/sysupgrade.tar','''if { [ -f /sysupgrade.tgz ] && ! tar xzf /sysupgrade.tgz; } || { [ -f /tmp/sysupgrade.tar ] && ! tar xf /tmp/sysupgrade.tar; }; then
            jrccp_preinit_note "" archive || :
            jrccp_atomic /etc/jrccp-retention/migration-status.v1 extraction-failed || :
            echo "jrccp retention: extraction failed; preserve backup and recover locally"
            return 0
        fi''')
safe_write(BASE/p,s)
p="etc/init.d/boot";s=old[p]
a=s.index("uci_apply_defaults() {");b=s.index("\nboot() {",a)
s=s[:a]+'''uci_apply_defaults() {
	. /lib/functions/system.sh
	cd /etc/uci-defaults || return 1
	local failed=0 action file path
	# Do not word-split filenames or execute a restored arbitrary script.
	# Keep legacy negative-list data available until planning has finished.
	for path in ./*; do
		[ -e "$path" ] || [ -L "$path" ] || continue
		file="${path#./}"
		action="$(jrccp_default_action "$file")"
		if [ "$action" != parse ] && ! jrccp_default_provenance "" "$file"; then
			logger -t jrccp-retention "Unverified default script quarantined"
			jrccp_quarantine_default "" "$file" || failed=1
			continue
		fi
		case "$action" in
			parse) :;;
			skip) rm -f -- "$path" || failed=1;;
			run) if ( . "$path" ); then rm -f -- "$path" || failed=1; else failed=1; fi;;
			*) failed=1;;
		esac
	done
	if [ "$JRCCP_BOOT_MODE" = retained ]; then
		jrccp_apply_negative_plan "" "$(cat /tmp/sysinfo/board_name)" || failed=1
	fi
	uci commit || failed=1
	sync
	if [ "$failed" = 0 ]; then
		[ ! -e ./10_disable_services ] || rm -f -- ./10_disable_services || failed=1
		jrccp_boot_finish "" || logger -t jrccp-retention "Completion marker failed"
	else
		echo "jrccp retention: first boot incomplete; no factory reset on retry"
	fi
}
'''+s[b:]
s=once(s,'\t# update wifi config before additional ieee80211 hotplug events','''\tif [ -r /rom/usr/libexec/jrccp-retention.sh ]; then . /rom/usr/libexec/jrccp-retention.sh; else . /usr/libexec/jrccp-retention.sh; fi
\tJRCCP_BOOT_MODE=retained
\tjrccp_boot_prepare "" || JRCCP_BOOT_MODE=retained
\t# update wifi config before additional ieee80211 hotplug events''')
s=once(s,'\t[ -f /etc/board.json ] && /sbin/wifi config','\t[ "$JRCCP_BOOT_MODE" != retained ] && [ -f /etc/board.json ] && /sbin/wifi config')
if A.board=="040":
 s=once(s,'local failed=0 action file path','local failed=0 action file path\n\tif [ "$JRCCP_BOOT_MODE" = normal ]; then set -- ./*; [ -e "$1" ] || [ -L "$1" ] || return 0; fi\n\tcase "$(cat /etc/jrccp-retention/migration-status.v1 2>/dev/null)" in archive-rejected|extraction-failed) echo "jrccp retention: restore error, defaults held"; return 1;; esac')
 s=once(s,'skip) rm -f -- "$path" || failed=1;;','skip) jrccp_defer_known_rom_default "" "$file" || failed=1;;')
 s=once(s,'[ ! -e ./10_disable_services ] || rm -f -- ./10_disable_services || failed=1','jrccp_escrow_legacy_intent "" || failed=1')
 s=once(s,'jrccp_boot_finish "" || logger','if [ "$JRCCP_BOOT_MODE" = retained ]; then jrccp_atomic /etc/jrccp-retention/migration-status.v1 pending-full-verification || failed=1; fi\n\t\tjrccp_boot_finish "" || logger')
safe_write(BASE/p,s)
p="sbin/sysupgrade";s=old[p]
s=once(s,'include /lib/upgrade\n','''include /lib/upgrade
. /usr/libexec/jrccp-retention.sh
jrccp_filter_current_backup() {
    local clean
    clean="$(mktemp /tmp/jrccp-conffiles.XXXXXX)" || return 1
    local confirmed
    confirmed="$(mktemp /tmp/jrccp-confirmed.XXXXXX)" || { rm -f "$clean"; return 1; }
    if jrccp_filter_backup_list < "$CONFFILES" > "$clean" &&
       jrccp_select_current_data "" "$(cat /tmp/sysinfo/board_name)" < "$clean" > "$confirmed" &&
       mv -f "$confirmed" "$CONFFILES"; then
        rm -f "$clean"
        return 0
    fi
    rm -f "$clean" "$confirmed"
    echo "jrccp retention: backup data path preflight failed; inspect local file list before upgrading" >&2
    return 1
}
''')
s=once(s,'\task_bool 0 "Edit config file list" && vi "$CONFFILES"\n','\task_bool 0 "Edit config file list" && vi "$CONFFILES"\n\tjrccp_filter_current_backup || return 1\n')
s=once(s,'\tlocal disabled\n\tlocal err','\tlocal disabled intent\n\tlocal err')
s=once(s,'\t\tif [ $ret -eq 0 ]; then\n\t\t\tfor service in /etc/init.d/*; do','''\t\tif [ $ret -eq 0 ]; then
\t\t\tintent="$(jrccp_capture_manifest "" "$(cat /tmp/sysinfo/board_name)")" || ret=1
\t\t\tif [ $ret -eq 0 ]; then
\t\t\t\ttar_print_member "/etc/jrccp-retention/service-intent.v1" "$intent" "$(date -r /etc/rc.d "+%s")" || ret=1
\t\t\tfi
\t\tfi
\t\tif [ $ret -eq 0 ]; then
\t\t\tfor service in /etc/init.d/*; do''')
s=once(s,'if [ $CONF_BACKUP_LIST -eq 1 ]; then\n\trun_hooks "$CONFFILES" $sysupgrade_init_conffiles','if [ $CONF_BACKUP_LIST -eq 1 ]; then\n\trun_hooks "$CONFFILES" $sysupgrade_init_conffiles\n\tjrccp_filter_current_backup || exit 1')
s=once(s,'\terr=$?\n\tset +o pipefail','\terr=$?\n\tset +o pipefail\n\tif [ "$err" = 0 ] && [ -n "$conf_tar" ]; then\n\t\tjrccp_validate_archive "$conf_tar" gzip "$(cat /tmp/sysinfo/board_name)" || err=1\n\tfi')
s=once(s,'\tget_image "$CONF_IMAGE" "cat" > "$CONF_TAR"','\tget_image "$CONF_IMAGE" "cat" > "$CONF_TAR" || exit 1\n\tjrccp_validate_archive "$CONF_TAR" gzip "$(cat /tmp/sysinfo/board_name)" || {\n\t\techo "Unsafe or incomplete config archive; upgrade blocked" >&2\n\t\texit 1\n\t}')
safe_write(BASE/p,s)
# Additive paths, never replace /etc/sysupgrade.conf. User custom external data remains an explicit local preflight.
keep_common="/etc/sysupgrade.conf\n/etc/config/network\n/etc/config/wireless\n/etc/config/firewall\n/etc/config/dhcp\n/etc/config/fstab\n/etc/config/system\n/etc/config/dropbear\n"
extra={"040":"/etc/config/pon\n/etc/config/daede\n/etc/config/dae\n/etc/config/honk\n/etc/config/adguardhome\n/etc/config/mwan3\n/etc/adguardhome/\n/etc/AdGuardHome.yaml\n/etc/adguardhome.yaml\n/etc/dae/config.dae\n/etc/honk/config.dae\n/etc/honk/data/\n/etc/config/iptv\n",
       "233":"/etc/config/lucky\n/etc/config/lucky.daji/\n/etc/config/nikki\n/etc/nikki/profiles/\n/etc/nikki/subscriptions/\n/etc/nikki/mixin.yaml\n/etc/config/appfilter\n/etc/config/user_info\n/etc/appfilter/feature.cfg\n/etc/config/samba4\n/etc/samba/smb.conf.template\n/etc/samba/smb.conf\n/etc/samba/smbpasswd\n/etc/samba/secrets.tdb\n/etc/samba/passdb.tdb\n/etc/samba/lmhosts\n"}[A.board]
safe_write(OVER/"lib/upgrade/keep.d/98-jrccp-retention","# Data-only, no previous boot scripts or /var/run leases.\n"+keep_common+extra)
# AGH upstream default migration can directly start even when service was disabled.
if A.board=="040":
 agh=ROOT/"package/wood/adguardhome/files/adguardhome.defaults"
 x=exact(agh,"377cef453ad26592623dda10c7028f2203fd4d3b073631368650117df9f71b70")
 x=once(x,"start_service() {\n",'''start_service() {
\t# The service plan restores only validated intent, never start in this migration.
\t[ "$(cat /tmp/jrccp-boot-mode.v1 2>/dev/null)" != retained ] || return 0
''')
 x=once(x,'\t\tmv "$OLD_CONFIG_FILE" "$NEW_CONFIG_FILE"','''\t\t# Existing destination means ambiguous owner config. Never overwrite it.
\t\tif [ -e "$NEW_CONFIG_FILE" ] || [ -L "$NEW_CONFIG_FILE" ]; then
\t\t\tlogger -t jrccp-retention "AGH data migration held: both paths exist"
\t\t\texit 1
\t\tfi
\t\tmv "$OLD_CONFIG_FILE" "$NEW_CONFIG_FILE" || exit 1''')
 safe_write(agh,x)
# 233 Nikki hooks and 040 daede hook are intercepted by boot planner on retained settings.
# Schema migration remains a separate required stage; do not pretend restored service is operating.
for p in [BASE/"etc/init.d/boot",BASE/"lib/preinit/80_mount_root",BASE/"sbin/sysupgrade",OVER/"usr/libexec/jrccp-retention.sh"]+([agh] if A.board=="040" else []):
 subprocess.run(["sh","-n",str(p)],check=True)
print("CANDIDATE staged, shell syntax PASS. Positive service restoration and hardware upgrade NOT verified.")

