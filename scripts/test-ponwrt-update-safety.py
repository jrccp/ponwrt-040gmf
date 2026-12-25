#!/usr/bin/env python3
"""Run the exact newly staged updater guards with a fake APK executable. No real package transactions."""
import os, pathlib, subprocess, sys
root=pathlib.Path(sys.argv[1])
daede=root/'feeds/daede/luci-app-daede/root/usr/share/luci-app-daede/update-pkg.sh'
honk=root/'package/wood/luci-lib-daeuniverse/root/usr/libexec/daeuniverse-pkg'
a=daede.read_text()
start=a.index('\t\t\tplan="$(apk add -s "$constraint" 2>&1)"')
end=start
for _ in range(2):
    end=a.index('\n\t\t\tfi',end)+len('\n\t\t\tfi')
a=a[start:end]+'\napk add "$constraint"\n'
h=honk.read_text()
start=h.index('\t\tplan=$(/usr/bin/apk --interactive=no --progress=no upgrade -s "$@" 2>&1)')
end=h.index('\n\t\t/usr/bin/apk --interactive=no --progress=no upgrade "$@"',start)
end=h.index('\n',end+1)
h=h[start:end].replace('/usr/bin/apk','apk')+'\n'
stub="""set -- honk
constraint=dae
apk() {
  for arg in "$@"; do
    if [ "$arg" = -s ]; then
      printf '%s\\n' "$CASE_PLAN"
      return "$CASE_RC"
    fi
  done
  echo MUTATION_ATTEMPT
}
write_result() { printf 'RECORDED_RESULT=%s\\n' "$1"; }
"""
cases=[
    ('allowed dae', '(1/1) Upgrading dae (1 -> 2)',0,True),
    ('allowed honk', '(1/1) Upgrading luci-app-honk (1 -> 2)',0,True),
    ('failed simulation','ERROR: unsatisfiable dependencies',1,False),
    ('kernel change','(1/1) Upgrading kernel (6.18.67 -> 6.18.68)',0,False),
    ('kmod change','(1/1) Installing kmod-nft-offload (6.18.67)',0,False),
    ('BTF change','(1/1) Upgrading vmlinux-btf (1 -> 2)',0,False),
]
for name,snippet in [('Daede',a),('Honk',h)]:
    for case,plan,rc,allow in cases:
        p=subprocess.run(['sh','-c',stub+snippet],env={**os.environ,'CASE_PLAN':plan,'CASE_RC':str(rc)},text=True,capture_output=True)
        passed=p.returncode==0 and 'MUTATION_ATTEMPT' in p.stdout
        assert passed==allow,(name,case,p.returncode,p.stdout,p.stderr)
        if not allow:
            assert p.returncode!=0 and 'MUTATION_ATTEMPT' not in p.stdout and 'PonWrt online update refused:' in p.stdout,(name,case,p.stdout)
            if name=='Honk': assert 'RECORDED_RESULT=1' in p.stdout
        print('PASS',name,case)
print('12/12 actual staged guard fragments with simulated plans; no APK invoked')
