
# Validate archive before writing restored files. No execution or extraction.
# Require regular files/directories, normalized member paths, no critical firmware code.
jrccp_validate_archive() (
    local archive="$1" format="$2" board="${3:-unknown}" d
    [ -f "$archive" ] && [ ! -L "$archive" ] || return 1
    umask 077
    d="$(mktemp -d /tmp/jrccp-archive.XXXXXX)" || return 1
    trap 'rm -rf -- "$d"' EXIT
    case "$format" in
      gzip) gzip -t "$archive" >/dev/null 2>&1 || return 1
            tar -tzf "$archive" > "$d/names" 2>"$d/names.err" || return 1
            tar -tvzf "$archive" > "$d/types" 2>"$d/types.err" || return 1 ;;
      plain) tar -tf "$archive" > "$d/names" 2>"$d/names.err" || return 1
             tar -tvf "$archive" > "$d/types" 2>"$d/types.err" || return 1 ;;
      *) return 1;;
    esac
    [ ! -s "$d/names.err" ] && [ ! -s "$d/types.err" ] || return 1
    # Reject unsafe legacy archives rather than restoring old boot/init executables.
    # Standard generated 10_disable_services is the sole exception and is parsed as data.
    # Duplicate *directories* are allowed by upstream tar construction; duplicate files are not.
    awk -v board="$board" '
      NR==FNR {
        ty[++n]=substr($0,1,1); detail[n]=$0;
        if(ty[n]!="-" && ty[n]!="d" && ty[n]!="l") bad=1;
        if(ty[n]!="l" && (index($0," -> ") || index($0," link to "))) bad=1;
        next
      }
      {
        k=FNR; p=$0; while(sub(/^\.\//,"",p)){}
        sub(/\/+$/,"",p);
        if(p=="" || p=="." || p~/^\// || p~/(^|\/)\.\.?($|\/)/ || p~/[[:cntrl:]\\]/ || index(p,"?") || k>n) {bad=1;next}
        if (p~/^(bin|sbin|lib|www|tmp|run|proc|sys|dev|overlay|rom)(\/|$)|^var\/(run|lock|tmp)(\/|$)|^usr\/(bin|sbin|lib|libexec)(\/|$)|^usr\/share\/(rpcd|ucode|luci)(\/|$)|^etc\/(init\.d|rc\.d|board\.d|hotplug\.d|rc\.button)(\/|$)/) bad=1;
        if(p~/^etc\/uci-defaults(\/|$)/ && !(p=="etc/uci-defaults"&&ty[k]=="d") && !(p=="etc/uci-defaults/10_disable_services"&&ty[k]=="-")) bad=1;
        if(p~/^etc\/jrccp-retention\/(boot-state\.v1|last-service-plan\.v1|service-plan-applied\.v1|quarantine)(\/|$)/) bad=1;
        if(ty[k]=="l") {
            # The one stock 233-generated Samba runtime link is known data+template-derived.
            # Older stock archives may include it. No other old link is permitted.
            marker=" -> /var/etc/smb.conf";
            if(board!="jdcloud,re-cs-02" || p!="etc/samba/smb.conf" ||
               substr(detail[k],length(detail[k])-length(marker)+1)!=marker) bad=1;
        }
        if(ty[k]!="d" && seen[p]++) bad=1;
        # Prevent parent/child collision even if tar extraction order differs.
        if(p in types && types[p]!=ty[k]) bad=1;
        types[p]=ty[k]; count++;
        if(p=="etc/config/network"&&ty[k]=="-") network=1;
      }
      END {
        for(p in types) {
            m=split(p,parts,"/"); q=parts[1]; for(i=2;i<=m;i++) { if((q in types) && types[q]!="d") bad=1; q=q "/" parts[i] }
        }
        exit !(n>0 && count==n && !bad && network)
      }' "$d/types" "$d/names"
)



# Verify stock sysupgrade file listing is leaf-only; do not accept arbitrary directories.
# For the stock Samba runtime symlink ONLY, omit generated /var/etc data that will be rebuilt
# from retained UCI/template. Other symlinks and missing data require local migration.
jrccp_select_current_data() {
    local r="$1" board="$2" p rel full
    while IFS= read -r p; do
        case "$p" in /*) rel="${p#/}";; ./*) rel="${p#./}";; *) rel="$p";; esac
        [ -n "$rel" ] || return 1
        full="$r/$rel"
        if [ -L "$full" ]; then
            if [ "$board" = jdcloud,re-cs-02 ] && [ "$rel" = etc/samba/smb.conf ] &&
               [ "$(readlink "$full")" = /var/etc/smb.conf ]; then
                continue
            fi
            return 1
        fi
        [ -f "$full" ] || return 1
        printf '/%s\n' "$rel"
    done
}
