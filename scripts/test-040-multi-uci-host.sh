#!/bin/sh
# Fixed native UCI parser/commit host test, no device or network operations.
# Usage:
#   sh scripts/test-040-multi-uci-host.sh /source/uci [/package/luci-app-jrccp-multidial] [actual-FIT-backend]
# Source must be upstream 66127cd76c5d0bd46d5a90302cc6110f53a4e2f8.
# gcc (or CC), libc development headers, Python3, POSIX shell/coreutils only.
set -eu
src=$(cd "$1" && pwd)
self=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
pkg=$(cd "${2:-$self/../packages/luci-app-jrccp-multidial}" && pwd)
backend=${3:-}
[ -z "$backend" ] || backend=$(realpath "$backend")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
cd "$src"
sha256sum -c <<'SUMS'
5bb12361838b588bb263ade8537f5ae1a5e62d54b0a8f0640489db8cc29831d8  cli.c
bbc34ea5f391abc3b27416dc3c96b0f71f852c44210faf1cde0990218f68b13a  libuci.c
15a038fe217cd8579ceade1f6d174a5a86706a5878f743bec771a5f5b5ba510f  file.c
8bf96f02e0f1716a98e04cd4cad62a1f97544f8571c15a0aaeb940c8fc85c5a7  util.c
b9d38644110d956005d9ca1bc11b9726c370eb7e75abe061819ec29ca3775086  delta.c
1747563f1a50096fea154fa8489b810b7fa7fd0eeee74cbc2b215047aa1c7c66  parse.c
8501ac75239f86bcc7d43223ced8d4f091f8be5bb5bb564b5ced2a5f0761fe0b  uci.h
8050f5504ae32baee4026717559337923c23061ae715ae9fcfbe601468a57f9b  uci_internal.h
e2eb3dc06cdf40e3c991869cdd843a999cd32f0ce68e8b195ea697655ea1896c  list.c
b33115731bee980a906be27b29829121b7fa1f6eaa507d2e56d80d07a47b32be  uci_config.h.in
SUMS
for file in cli.c libuci.c file.c util.c delta.c parse.c uci.h uci_internal.h list.c uci_config.h.in; do cp "$file" "$tmp/"; done
cd "$tmp"
printf '/* UCI_DEBUG and UCI_DEBUG_TYPECAST disabled */\n' > uci_config.h
"${CC:-gcc}" -Os -std=gnu99 -DUCI_PREFIX='"/usr"' -o uci cli.c libuci.c file.c util.c delta.c parse.c -ldl
# Demonstrate the original defects with this actual CLI, not a mock.
python3 - "$tmp/uci" <<'PY'
import pathlib, subprocess, sys, tempfile
with tempfile.TemporaryDirectory() as d:
    p=pathlib.Path(d)
    for x in ('c','delta','override'): (p/x).mkdir()
    cfg=p/'c'/'mwan3';cfg.write_text("config globals 'globals'\n\toption logging '0'\n")
    def run(flag,cmd,inp=None):
        return subprocess.run([sys.argv[1],'-s','-c',str(p/'c'),'-C',str(p/'override'),flag,str(p/'delta'),*cmd],
          text=True,input=inp,capture_output=True)
    a=run('-P',['batch'],"set mwan3.globals.logging=1\n")
    b=run('-P',['commit','mwan3'])
    assert a.returncode==b.returncode==0 and "logging '0'" in cfg.read_text()
    print('NEGATIVE old -P batch/commit returns zero without persisting')
    b=run('-t',['commit','mwan3'])
    assert b.returncode==0 and "logging '1'" in cfg.read_text()
    print('POSITIVE -t commit persists actual configuration')
    c=run('-t',['batch'],'delete mwan3.no_such_section\n')
    assert c.returncode==0 and c.stderr
    print('NEGATIVE invalid command in batch returns zero with stderr diagnostic')
PY
if [ -n "$backend" ]; then
    python3 "$pkg/tests/test_real_uci.py" "$tmp/uci" "$backend"
else
    python3 "$pkg/tests/test_real_uci.py" "$tmp/uci"
fi
