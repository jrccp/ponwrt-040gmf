#!/usr/bin/env python3
"""Add a fail-closed MF-UBI metadata guard to the pinned PON helpers only."""
from pathlib import Path
import hashlib, sys

BASE = Path('feeds/pon_userspace/luci-app-pon/root/usr/libexec')
GUARD = r'''# jrccp: validate MF UBI target metadata before touching any device/lock.
validate_mf_ubi_layout()
{
	local actual model keys item type size parent mtd parent_dir candidate found n eb leb
	actual=$(tr '\000' '\n' < /proc/device-tree/compatible | sed -n '1p')
	[ "$actual" = 'nokia,xg-040g-mf-ubi' ] && [ "$(board_name)" = "$actual" ] ||
		fail 'MF UBI board mismatch; verify firmware and board mapping. No board data accessed.'
	json_load "$(cat /etc/board.json)" && json_select model ||
		fail 'Invalid MF UBI board layout; no board data accessed.'
	json_get_var model id
	[ "$model" = "$actual" ] && json_select .. && json_select pon_data ||
		fail 'Stale MF UBI board mapping; verify board metadata. No board data accessed.'
	json_get_keys keys
	case "$keys" in 'bosa ri'|'ri bosa') ;; *) fail 'Unexpected MF UBI board targets; no board data accessed.';; esac
	for item in bosa ri; do
		json_select "$item" || fail 'Missing MF UBI board target.'
		json_get_var type type
		json_get_var size size
		json_get_var parent parent
		[ "$type" = ubi ] && [ "$size" = 262144 ] && [ "$parent" = ubi ] ||
			fail 'Stale MF UBI storage type, capacity or parent; no board data accessed.'
		json_select .. || fail 'Invalid MF UBI target layout.'
	done
	# Inspect only sysfs metadata. nand_find_ubi/nand_find_volume can mknod;
	# do not call them or attach/create volumes during this guard.
	mtd=$(find_mtd_index ubi)
	case "$mtd" in ''|*[!0-9]*) fail 'Missing or ambiguous MF UBI parent MTD.';; esac
	parent_dir=
	for candidate in /sys/class/ubi/ubi*; do
		[ -r "$candidate/mtd_num" ] || continue
		[ "$(cat "$candidate/mtd_num")" = "$mtd" ] || continue
		[ -z "$parent_dir" ] || fail 'Ambiguous MF UBI parent.'
		parent_dir=$candidate
	done
	[ -n "$parent_dir" ] || fail 'MF UBI parent is not attached; no board data accessed.'
	for item in bosa ri; do
		found=
		for candidate in "${parent_dir}"_*; do
			[ -r "$candidate/name" ] || continue
			[ "$(cat "$candidate/name")" = "$item" ] || continue
			[ -z "$found" ] || fail 'Duplicate MF UBI board volume.'
			found=$candidate
		done
		[ -n "$found" ] || fail 'Missing MF UBI board volume; no board data accessed.'
		eb=$(cat "$found/reserved_ebs") && leb=$(cat "$found/usable_eb_size") || fail 'Unreadable MF UBI volume capacity.'
		case "$eb" in ''|*[!0-9]*) fail 'Invalid MF UBI reserved block count.';; esac
		case "$leb" in ''|*[!0-9]*) fail 'Invalid MF UBI eraseblock size.';; esac
		# Decimal normalization and bounds avoid octal interpretation and overflow.
		case "$eb:$leb" in 0*|*:0*) fail 'Invalid MF UBI volume geometry.';; esac
		[ "${#eb}" -le 6 ] && [ "${#leb}" -le 7 ] && [ "$eb" -gt 0 ] && [ "$leb" -gt 0 ] ||
			fail 'Invalid MF UBI volume geometry.'
		[ "$eb" -ge "$(( (262144 + leb - 1) / leb ))" ] || fail 'MF UBI board volume is too small.'
	done
}

'''

def replace_one(text, old, new):
    if text.count(old) != 1:
        raise ValueError('pinned helper context changed: ' + repr(old))
    return text.replace(old,new,1)

def transform(data, identity):
    if 'validate_mf_ubi_layout()' in data:
        raise ValueError('guard already present; expected clean pinned source')
    data=replace_one(data, 'fail()\n{\n\techo "$*" >&2\n\texit 1\n}\n\n', 'fail()\n{\n\techo "$*" >&2\n\texit 1\n}\n\n'+GUARD)
    # On this MF-UBI-only image, never attach or create a missing data volume.
    # Guard checks metadata first; repeat absence checks in the native locator
    # in case the layout changes between validation and the actual operation.
    if identity:
        data=replace_one(data, '\t\tif [ -z "$ubidev" ]; then\n\t\t\tindex="$(find_mtd_index "$parent")"\n\t\t\t[ -n "$index" ] || fail "UBI parent $parent is missing"\n\t\t\tubiattach -m "$index" >&2 || fail "Cannot attach UBI on $parent"\n\t\t\tubidev="$(nand_find_ubi "$parent")"\n\t\tfi\n', '\t\t[ -n "$ubidev" ] || fail "MF UBI parent is not attached; refusing automatic attach."\n')
    else:
        data=replace_one(data, '\tif [ -z "$ubidev" ]; then\n\t\tlocal index="$(find_mtd_index "$parent")"\n\t\t[ -n "$index" ] || fail "UBI parent $parent is missing"\n\t\tubiattach -m "$index" >&2 || fail "Cannot attach UBI on $parent"\n\t\tubidev="$(nand_find_ubi "$parent")"\n\tfi\n', '\t[ -n "$ubidev" ] || fail "MF UBI parent is not attached; refusing automatic attach."\n')
        data=replace_one(data, '\t[ -n "$volume" ] || return 0\n', '\t[ -n "$volume" ] || fail "MF UBI volume $name is missing; refusing creation."\n')
        data=replace_one(data, '\tif [ -z "$target" ]; then\n\t\tubimkvol "/dev/$ubidev" -N "$name" -s "$capacity" -t static >&2 ||\n\t\t\tfail "Cannot create $name; check free UBI space"\n\t\tlocate_target\n\tfi\n', '\t[ -n "$target" ] || fail "MF UBI target is missing; refusing automatic creation."\n')
    if identity:
        data=replace_one(data,'action="$1"\n','validate_mf_ubi_layout\n\naction="$1"\n')
        data=replace_one(data, '\tvalid_name "$name" || exit 2\n', '\tvalid_name "$name" || exit 2\n\t[ "$name" = ri ] || fail "Unexpected MF UBI identity target."\n')
        data=replace_one(data,'\t[ "$capacity" -gt 0 ] || fail "Invalid target size"\n','\t[ "$capacity" -gt 0 ] || fail "Invalid target size"\n\t[ "$name" = ri ] && [ "$storage" = ubi ] && [ "$parent" = ubi ] && [ "$capacity" = 262144 ] || fail "MF UBI identity target changed."\n')
    else:
        data=replace_one(data,'case "$1" in\nlist)\n','validate_mf_ubi_layout\n\ncase "$1" in\nlist)\n')
        data=replace_one(data,'\t[ "$capacity" -gt 0 ] || fail "Invalid target size"\n','\t[ "$capacity" -gt 0 ] || fail "Invalid target size"\n\tcase "$name" in bosa|ri) ;; *) fail "Unexpected MF UBI target.";; esac\n\t[ "$storage" = ubi ] && [ "$parent" = ubi ] && [ "$capacity" = 262144 ] || fail "MF UBI target changed."\n')
    return data

def prepare(root):
    files=[root/BASE/'airoha-pon-data',root/BASE/'pon-board-identity']
    changed=[]
    for i,p in enumerate(files):
        old=p.read_text(); new=transform(old,bool(i)); changed.append((p,new))
    for p,new in changed:
        p.write_text(new)
        print('guarded',p,hashlib.sha256(new.encode()).hexdigest())
if __name__=='__main__':
    if len(sys.argv)!=2: raise SystemExit('usage: prepare-ponwrt-pon-target-guard.py OPENWRT_ROOT')
    prepare(Path(sys.argv[1]))
