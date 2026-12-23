#!/usr/bin/env python3
"""Apply the public 70302c9 BWmap compatibility changes to pinned c5c145a; preserve newer PON UI."""
import json, subprocess, sys
from pathlib import Path
root=Path(sys.argv[1])
rows=json.loads(Path(__file__).with_name('040-r77-pon-userspace.json').read_text())
for row in rows:
    path=root/'feeds/pon_userspace'/row['path']
    if row['old'] is None:
        assert not path.exists(), path
        path.parent.mkdir(parents=True,exist_ok=True)
    else:
        got=subprocess.check_output(['git','hash-object',str(path)],text=True).strip()
        assert got==row['old'],(path,got,row['old'])
    path.write_text(row['content'],encoding='utf-8')
# Preserve the prior AN7583 module default only at packaging level; r77
# implements per-line default/stock/preserve control from the original source.
p=root/'feeds/pon_drivers/airoha-xpon/Makefile'
s=p.read_text()
assert 'PKG_RELEASE:=77' in s and 'MODPARAMS:=' not in s
anchor='  AUTOLOAD:=$(call AutoProbe,airoha-xpon)\n'
assert s.count(anchor)==1
p.write_text(s.replace(anchor,anchor+'  MODPARAMS:=$(if $(CONFIG_TARGET_airoha_an7583),xgpon_stock_bwmap=1)\n',1))
print('PASS r77 exact source, r15 frontend, compatibility userspace r2, LuCI r7')
