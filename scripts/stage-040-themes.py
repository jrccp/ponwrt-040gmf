#!/usr/bin/env python3
"""Stage exact public LuCI themes and preserve administrator theme choices."""
from pathlib import Path
import hashlib,subprocess,sys
if len(sys.argv)==2:
    app_release='1'  # preserve historical workflow/default for other branches
elif len(sys.argv)==3 and sys.argv[2]=='--vantage-app-release=2':
    app_release='2'
else:
    raise SystemExit('usage: stage-040-themes.py ROOT [--vantage-app-release=2]')
root=Path(sys.argv[1])
argon=root/'package/wood/luci-theme-argon'
vantage=root/'feeds/vantage/luci-theme-vantage'
app=root/'feeds/vantage/luci-app-vantage'
bootstrap=root/'feeds/luci/themes/luci-theme-bootstrap'

def edit(p,old,new):
    s=p.read_text()
    assert s.count(old)==1,(p,old,s.count(old))
    p.write_text(s.replace(old,new,1))

assert 'PKG_VERSION:=3.2.3\nPKG_RELEASE:=20261222' in (argon/'Makefile').read_text()
assert 'PKG_VERSION:=1.4.1\nPKG_RELEASE:=1\n' in (vantage/'Makefile').read_text()
assert ('PKG_VERSION:=1.4.1\nPKG_RELEASE:='+app_release+'\n') in (app/'Makefile').read_text()
if app_release=='2':
    assert hashlib.sha256((app/'root/usr/share/rpcd/ucode/luci.vantage').read_bytes()).hexdigest()=='21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e'
    assert 'PKG_PO_VERSION:=$(PKG_VERSION)-r$(PKG_RELEASE)' in (app/'Makefile').read_text()
    print('PASS Vantage theme r1 and app/Chinese r2 exact RPC disconnect patch')
# Avoid any duplicate dynamic theme recipe.
for link in (root/'package/feeds').glob('*/luci-theme-argon'):
    assert link.is_symlink(),link
    link.unlink()
# New system defaults to Argon; upgrade preserves previous user setting.
edit(root/'feeds/luci/modules/luci-base/root/etc/config/luci',
     '/luci-static/bootstrap','/luci-static/argon')
a=argon/'root/etc/uci-defaults/30_luci-theme-argon'
# Register both themes on fresh boot AND package upgrade without changing user's selected theme.
edit(root/'feeds/luci/modules/luci-base/root/etc/config/luci',
     "config internal 'themes'\n",
     "config internal 'themes'\n\toption Argon '/luci-static/argon'\n\toption Bootstrap '/luci-static/bootstrap'\n")
edit(a,'''if [ "$PKG_UPGRADE" != 1 ]; then
\tuci get luci.themes.Argon >/dev/null 2>&1 || \\
\tuci batch <<-EOF
\t\tset luci.themes.Argon=/luci-static/argon
\t\tset luci.main.mediaurlbase=/luci-static/argon
\t\tcommit luci
\tEOF
fi''','''if ! uci -q get luci.themes.Argon >/dev/null; then
\tuci set luci.themes.Argon=/luci-static/argon || exit 1
\tuci commit luci || exit 1
fi''')
v=vantage/'root/etc/uci-defaults/30_luci-theme-vantage'
edit(v,'''if [ "$PKG_UPGRADE" != 1 ] && [ "$new" = 1 ]; then
	uci -q set luci.main.mediaurlbase=/luci-static/vantage || undo
	staged="$staged luci.main.mediaurlbase"
fi''','''# Let the owner explicitly select the optional theme; preserve current choice.''')
for p in (a,v):
    subprocess.run(['sh','-n',p],check=True)
    assert 'set luci.main.mediaurlbase=' not in p.read_text()
# The user observed a saved Vantage selection with no Vantage assets in the
# actual ROM. Restore ONLY an invalid selection; preserve every usable theme.
fallback=argon/'root/etc/uci-defaults/31_luci-theme-validity'
fallback.write_text('''#!/bin/sh
selected="$(uci -q get luci.main.mediaurlbase)"
theme_valid=0
case "$selected" in
    /luci-static/*) [ -d "/www$selected" ] && theme_valid=1 ;;
esac
if [ "$theme_valid" != 1 ]; then
    [ -d /www/luci-static/argon ] || exit 1
    uci set luci.main.mediaurlbase=/luci-static/argon || exit 1
    uci commit luci || exit 1
fi
exit 0
''')
fallback.chmod(0o755)
subprocess.run(['sh','-n',fallback],check=True)
# Execute the real shell decision, replacing the root asset path with a fixture.
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    fixture=Path(tmp)
    for theme in ('argon','bootstrap'):
        (fixture/'www/luci-static'/theme).mkdir(parents=True)
    test=fallback.read_text().replace('/www',str(fixture/'www'))
    mock='''
uci() {
    case "$1 $2 $3" in
        "-q get luci.main.mediaurlbase") printf '%s\\n' "$SELECTED" ;;
        "set luci.main.mediaurlbase=/luci-static/argon ") echo SET_ARGON ;;
        "commit luci ") echo COMMIT ;;
        *) return 1 ;;
    esac
}
'''
    import os
    for selected in ('/luci-static/argon','/luci-static/bootstrap','/luci-static/vantage',''):
        proc=subprocess.run(['sh','-c',mock+test],env={**os.environ,'SELECTED':selected},text=True,capture_output=True,check=True)
        expected='SET_ARGON\nCOMMIT\n' if selected in ('/luci-static/vantage','') else ''
        assert proc.stdout==expected,(selected,proc.stdout,proc.stderr)
print('PASS missing selection fallback; valid Argon and Bootstrap preserved')
badge='<span class="jrccp-build-by">build by jrccp</span>'
for name,base,anchor in (
    ('argon',argon,'<!-- Logo End -->'),
    ('vantage',vantage,'<script src="{{ media }}/login.js"></script>'),
    ('bootstrap',bootstrap,'<button class="btn cbi-button-positive important">'),
):
    p=base/'ucode/template/themes'/name
    edit(p/'sysauth.ut',anchor,badge+'\n'+anchor)
    edit(p/'footer.ut','</footer>',badge+'\n</footer>')
    assert (p/'sysauth.ut').read_text().count(badge)==1
    assert (p/'footer.ut').read_text().count(badge)==1
banner=root/'package/base-files/files/etc/banner'
s=banner.read_text();assert 'build by jrccp' not in s
banner.write_text(s+' build by jrccp\n')
# Always keep the compact recovery theme; Vantage remains same-build offline
# APK to protect the original 60MiB FIT partition cap.
for p in (argon/'htdocs/luci-static/argon/css/cascade.css',
          bootstrap/'htdocs/luci-static/bootstrap/cascade.css',
          vantage/'htdocs/luci-static/vantage/vantage.css',
          vantage/'htdocs/luci-static/vantage/login.js'):
    assert p.is_file() and p.stat().st_size>0,p
subprocess.run(['node','--check',vantage/'htdocs/luci-static/vantage/login.js'],check=True)
print('PASS pinned Argon 3.2.3, Vantage 1.4.1, Bootstrap fallback, factory theme default and owner choice preserved, branded login/footer/banner')
