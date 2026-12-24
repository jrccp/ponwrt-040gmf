#!/usr/bin/env python3
"""OpenONU-only safety guard for existing native update frontends; no new UI."""
from pathlib import Path
import sys

def edit(path, before, after):
    old = path.read_text()
    if old.count(before) != 1:
        raise SystemExit(f"unexpected updater source {path}: {old.count(before)} matches")
    path.write_text(old.replace(before, after))
    print("PASS updater guard", path.name)

def main(root):
    a = root / "feeds/daede/luci-app-daede/root/usr/share/luci-app-daede/update-pkg.sh"
    edit(a,
'''			if ! apk add -s "$constraint" 2>&1; then
				echo "note: apk 预检失败，通常是系统上其它软件包的问题，继续尝试升级"
			fi''',
'''			plan="$(apk add -s "$constraint" 2>&1)"
			preflight_rc=$?
			printf '%s\\n' "$plan"
			if [ "$preflight_rc" -ne 0 ]; then
				echo "result: OpenONU online update refused: APK simulation failed; no changes made"
				exit 1
			fi
			if printf '%s\\n' "$plan" | grep -Eiq '(^|[[:space:]])(kernel([[:space:]-]|$)|kmod-|vmlinux-btf)'; then
				echo "result: OpenONU online update refused: kernel/kmod/BTF changes require a matched firmware build"
				exit 1
			fi''')
    h = root / "package/wood/luci-lib-daeuniverse/root/usr/libexec/daeuniverse-pkg"
    edit(h,
'''		trap '' HUP
		/usr/bin/apk --interactive=no --progress=no upgrade "$@"''',
'''		trap '' HUP
		plan=$(/usr/bin/apk --interactive=no --progress=no upgrade -s "$@" 2>&1)
		preflight_rc=$?
		printf '%s\\n' "$plan"
		if [ "$preflight_rc" -ne 0 ]; then
			echo "OpenONU online update refused: APK simulation failed; no changes made."
			write_result 1
			exit 1
		fi
		if printf '%s\\n' "$plan" | grep -Eiq '(^|[[:space:]])(kernel([[:space:]-]|$)|kmod-|vmlinux-btf)'; then
			echo "OpenONU online update refused: kernel/kmod/BTF changes require a matched firmware build."
			write_result 1
			exit 1
		fi
		/usr/bin/apk --interactive=no --progress=no upgrade "$@"''')
if __name__=="__main__":
    main(Path(sys.argv[1]))

