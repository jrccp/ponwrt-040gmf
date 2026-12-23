#!/bin/sh /etc/rc.common
# SPDX-License-Identifier: GPL-2.0-only

START=18
USE_PROCD=1

apply_line() {
	local section="$1"
	local device mode serial registration

	config_get device "$section" device
	config_get mode "$section" mode
	config_get serial "$section" serial_number
	config_get registration "$section" registration_id

	[ -n "$device" ] || {
		echo "xpon section '$section' has no device" >&2
		return 1
	}
	[ -n "$serial" ] || serial=default
	[ -n "$registration" ] || registration=default

	if [ -n "$mode" ]; then
		/usr/sbin/ponctl --device "$device" mode set "$mode" || return 1
	fi
	/usr/sbin/ponctl --device "$device" identity set \
		--serial "$serial" \
		--registration-id "$registration"
}


jrccp_select_040_line() {
 local section type device count=0
 JRCCP_LINE=
 config_load pon || return 1
 for section in $CONFIG_SECTIONS; do
  config_get type "$section" TYPE
  [ "$type" = xpon ] || continue
  config_get device "$section" device
  [ "$device" = pon0 ] || { echo "PON configuration: missing or wrong line device" >&2; return 1; }
  count=$((count+1)); JRCCP_LINE="$section"
 done
 [ "$count" -eq 1 ] || { echo "PON configuration: expected exactly one xpon section" >&2; return 1; }
}

apply_all_lines() {
 jrccp_select_040_line || return 1
 apply_line "$JRCCP_LINE"
}


start_service() {
	apply_all_lines
}

reload_service() {
	apply_all_lines
}

service_triggers() {
	procd_add_reload_trigger pon
}
