
# Restore a previously enabled *boot link* while every relevant UCI service switch
# is explicitly OFF. Never start the service here. Actual final-image init guard
# is separately audited; unknown/ON/missing data remain pending.
jrccp_explicit_off() {
    case "$1" in 0|off|false|no|disabled) return 0;; esac
    return 1
}
jrccp_old_uci() {
    local root="$1"; shift
    uci -q -c "$root/etc/config" get "$@" 2>/dev/null
}
jrccp_all_old_off() {
    local root="$1" package="$2" type="$3" i=0 value
    while jrccp_old_uci "$root" "$package.@$type[$i]" >/dev/null; do
        [ "$i" -lt 128 ] || return 1
        value="$(jrccp_old_uci "$root" "$package.@$type[$i].enabled")" || return 1
        jrccp_explicit_off "$value" || return 1
        i=$((i+1))
    done
    [ "$i" -gt 0 ]
}
jrccp_safe_off_link() {
    local root="$1" board="$2" svc="$3" value key
    case "$board:$svc" in
      nokia,xg-040g-mf-ubi:dae) key=dae.config.enabled;;
      nokia,xg-040g-mf-ubi:honk) key=honk.config.enabled;;
      nokia,xg-040g-mf-ubi:adguardhome) key=adguardhome.config.enabled;;
      jdcloud,re-cs-02:nikki) key=nikki.config.enabled;;
      jdcloud,re-cs-02:lucky) jrccp_all_old_off "$root" lucky lucky; return $?;;
      *) return 1;;
    esac
    value="$(jrccp_old_uci "$root" "$key")" || return 1
    jrccp_explicit_off "$value"
}

