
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
    awk -v board="$board" -v theme="$d/theme-members" '
      function theme_path(p,k, perm,size,base) {
        if(k=="d") return p~/^www(\/luci-static(\/argon(\/(branding|background))?)?)?$/;
        if(k!="-") return 0;
        if(p=="www/luci-static/argon/background/README.md") return 1;
        if(p~/^www\/luci-static\/argon\/branding\/(current\.json|image-[0-9a-f]+\.(png|webmanifest))$/) {
           base=p; sub(/^.*\//,"",base); if(base=="current.json") return 1; sub(/^image-/,"",base); sub(/\.(png|webmanifest)$/,"",base); return length(base)==64;
        }
        return p~/^www\/luci-static\/argon\/background\/[A-Za-z0-9][A-Za-z0-9._ -]*\.(jpg|jpeg|png|gif|webp|mp4|webm)$/;
      }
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
        if (p~/^(bin|sbin|lib|tmp|run|proc|sys|dev|overlay|rom)(\/|$)|^var\/(run|lock|tmp)(\/|$)|^usr\/(bin|sbin|lib|libexec)(\/|$)|^usr\/share\/(rpcd|ucode|luci)(\/|$)|^etc\/(init\.d|rc\.d|board\.d|hotplug\.d|rc\.button)(\/|$)/) bad=1;
        if(p~/^www(\/|$)/) {
          if(board!="nokia,xg-040g-mf-ubi" || !theme_path(p,ty[k])) bad=1;
          if(ty[k]=="-") {
            split(detail[k],meta,/[[:space:]]+/);
            size=meta[3];
            if(substr(detail[k],1,10)~/[xstST]/ || size!~/^[0-9]+$/ || size<1 || size>33554432) bad=1;
            if(p=="www/luci-static/argon/background/README.md" && size!=60) bad=1;
            if(p~/^www\/luci-static\/argon\/branding\/.*\.(json|webmanifest)$/ && size>1024) bad=1;
            if(p~/^www\/luci-static\/argon\/branding\/.*\.png$/ && (size<67 || size>1048576)) bad=1;
            total_theme+=size; if(total_theme>33554432) bad=1;
            print $0 >> theme;
          }
        }
        if(p~/^etc\/uci-defaults(\/|$)/ && !(p=="etc/uci-defaults"&&ty[k]=="d") && !(p=="etc/uci-defaults/10_disable_services"&&ty[k]=="-")) bad=1;
        if(p~/^etc\/jrccp-retention\/(boot-state\.v1|migration-status\.v1|deferred-defaults|last-service-plan\.v1|service-plan-applied\.v1|quarantine)(\/|$)/) bad=1;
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
        if(board=="nokia,xg-040g-mf-ubi" && p~/^etc\/config\/(network|pon|firewall|dhcp)$/ && ty[k]=="-") {
          split(detail[k],meta,/[[:space:]]+/); if(meta[3]!~/^[0-9]+$/ || meta[3]<1) bad=1;
        }
        if(p~/^etc\/config\/(pon|firewall|dhcp)$/&&ty[k]=="-") required[p]=1;
      }
      END {
        for(p in types) {
            m=split(p,parts,"/"); q=parts[1]; for(i=2;i<=m;i++) { if((q in types) && types[q]!="d") bad=1; q=q "/" parts[i] }
        }
        exit !(n>0 && count==n && !bad && network && (board!="nokia,xg-040g-mf-ubi" || (required["etc/config/pon"] && required["etc/config/firewall"] && required["etc/config/dhcp"])))
      }' "$d/types" "$d/names" || return 1
    [ ! -f "$d/theme-members" ] || jrccp_validate_theme_members "$archive" "$format" "$d/theme-members" "$d"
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

# Only static data in two Argon theme directories. Never restore arbitrary WWW code.
jrccp_validate_theme_members() (
    local archive="$1" format="$2" members="$3" d="$4" member p f size headhex ending hash asset value stem want
    umask 077
    : >"$d/theme-assets"; : >"$d/theme-refs"
    while IFS= read -r member; do
        p="$member"; while [ "${p#./}" != "$p" ]; do p="${p#./}"; done
        # Background media can be large. Read its 12-byte magic in a streaming
        # pipeline, drain the remainder, and retain tar's actual status.
        # No second 32-MiB copy on router tmpfs. tar listing+gzip -t already
        # checked size/CRC; actual tar extraction still must succeed.
        case "$p" in
          www/luci-static/argon/background/README.md) ;;
          www/luci-static/argon/background/*)
            rm -f "$d/tar.rc" "$d/magic"
            (
              case "$format" in
                gzip) tar -xOzf "$archive" "$member" 2>"$d/body.err";;
                plain) tar -xOf "$archive" "$member" 2>"$d/body.err";;
              esac
              printf '%s\n' "$?" >"$d/tar.rc"
            ) | { hexdump -v -n 12 -e '1/1 "%02x"' >"$d/magic" && cat >/dev/null; } || return 1
            [ "$(cat "$d/tar.rc")" = 0 ] && [ ! -s "$d/body.err" ] || return 1
            headhex="$(cat "$d/magic")"
            case "$p:$headhex" in
              *.jpg:ffd8ff*|*.jpeg:ffd8ff*|*.gif:474946383761*|*.gif:474946383961*|*.png:89504e470d0a1a0a*|*.webp:52494646????????57454250|*.mp4:????????66747970*|*.webm:1a45dfa3*) ;;
              *) return 1;;
            esac
            continue;;
        esac
        f="$d/theme-body"; rm -f "$f"
        case "$format" in
            gzip) tar -xOzf "$archive" "$member" >"$f" 2>"$d/body.err" || return 1;;
            plain) tar -xOf "$archive" "$member" >"$f" 2>"$d/body.err" || return 1;;
        esac
        [ ! -s "$d/body.err" ] || return 1
        size="$(wc -c <"$f")" || return 1
        [ "$size" -ge 1 ] && [ "$size" -le 33554432 ] || return 1
        case "$p" in
          www/luci-static/argon/background/README.md)
            hash="$(sha256sum "$f")"; [ "${hash%% *}" = 6a07bf632547bdc22d51acb021c0c09a041e2f39492235ea37862b6ebef58e6e ] || return 1;;
          www/luci-static/argon/branding/current.json)
            [ "$size" -le 1024 ] || return 1
            # The real Argon RPC writes favicon then logo, both empty or hash names.
            tr -d '\r\n' <"$f" | grep -Eq '^[[:blank:]]*\{[[:blank:]]*"favicon"[[:blank:]]*:[[:blank:]]*"(image-[0-9a-f]{64}\.png)?"[[:blank:]]*,[[:blank:]]*"logo"[[:blank:]]*:[[:blank:]]*"(image-[0-9a-f]{64}\.png)?"[[:blank:]]*\}[[:blank:]]*$' || return 1
            grep -Eo 'image-[0-9a-f]{64}\.png' "$f" >>"$d/theme-refs" || :;;
          www/luci-static/argon/branding/image-*.webmanifest)
            [ "$size" -le 1024 ] || return 1
            stem="${p##*/}"; asset="${stem%.webmanifest}.png"
            # Only package-generated manifest schema; no scope/start_url/remote link/script.
            value="$(cat "$f")" || return 1
            printf '%s\n' "$value" | grep -Eq '^\{"name":"OpenWrt","display":"standalone","icons":\[\{"src":"image-[0-9a-f]{64}\.png","sizes":"[0-9]{2,4}x[0-9]{2,4}","type":"image/png"\}\]\}$' || return 1
            case "$value" in *"\"src\":\"$asset\""*) ;; *) return 1;; esac
            printf '%s\n' "$asset" >>"$d/theme-refs";;
          www/luci-static/argon/branding/image-*.png)
            [ "$size" -ge 67 ] && [ "$size" -le 1048576 ] || return 1
            stem="${p##*/}"; want="${stem#image-}"; want="${want%.png}"
            hash="$(sha256sum "$f")"; [ "${hash%% *}" = "$want" ] || return 1
            headhex="$(hexdump -v -n 16 -e '1/1 "%02x"' "$f")" || return 1
            ending="$(tail -c 12 "$f" | hexdump -v -e '1/1 "%02x"')" || return 1
            [ "$headhex" = 89504e470d0a1a0a0000000d49484452 ] && [ "$ending" = 0000000049454e44ae426082 ] && LC_ALL=C grep -q 'IDAT' "$f" || return 1
            printf '%s\n' "$stem" >>"$d/theme-assets";;
          *) return 1;;
        esac
    done <"$members"
    while IFS= read -r asset; do grep -Fxq "$asset" "$d/theme-assets" || return 1; done <"$d/theme-refs"
)
