#!/usr/bin/env python3
"""Exercise transformed pinned helpers using mock metadata. Never open flash."""
import copy, importlib.util, json, os, pathlib, subprocess, sys, tempfile, unittest
P=pathlib.Path
HERE=P(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('guard',HERE/'prepare-openonu-pon-target-guard.py'); guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
ROOT=P(sys.argv.pop(1)) if len(sys.argv)>1 else None
if ROOT is None: raise SystemExit('usage: test-openonu-pon-target-guard.py OPENWRT_ROOT')
MOCK=r'''board_name() { printf '%s\n' "$MOCK_BOARD"; }
find_mtd_index() { [ "$1" = ubi ] && printf '2\n'; }
json_load() { JSON_PATH=''; python3 "$MOCK_QUERY" "$MOCK_JSON" '' valid > /dev/null; }
json_select() { if [ "$1" = .. ]; then JSON_PATH=${JSON_PATH%/*}; else JSON_PATH="$JSON_PATH/$1"; fi; python3 "$MOCK_QUERY" "$MOCK_JSON" "$JSON_PATH" object > /dev/null; }
json_get_var() { local val; val=$(python3 "$MOCK_QUERY" "$MOCK_JSON" "$JSON_PATH/$2" value) || return; eval "$1=\$val"; }
json_get_keys() { local val; val=$(python3 "$MOCK_QUERY" "$MOCK_JSON" "$JSON_PATH" keys) || return; eval "$1=\$val"; }
jsonfilter() { python3 "$MOCK_QUERY" "$MOCK_JSON" "/${4#@.}" dump; }
# A successful mutating/read request must stop at first lock boundary in test.
mkdir() { echo LOCK_BOUNDARY; exit 79; }
ubiattach() { echo FORBIDDEN >&2; exit 98; }
ubimkvol() { echo FORBIDDEN >&2; exit 98; }
ubiupdatevol() { echo FORBIDDEN >&2; exit 98; }
mtd() { echo FORBIDDEN >&2; exit 98; }
'''
QUERY='''import json,sys
try:
 d=json.load(open(sys.argv[1])); path=sys.argv[2]; op=sys.argv[3]
 for k in path.split('/')[1:]: d=d[k]
 if op=='object': assert isinstance(d,dict)
 elif op=='keys': print(' '.join(d))
 elif op=='value': print(d)
 elif op=='dump': print(json.dumps(d))
except Exception: sys.exit(1)
'''
GOOD={'model':{'id':'nokia,xg-040g-mf-ubi'},'pon_data':{k:{'type':'ubi','size':262144,'parent':'ubi'} for k in ('bosa','ri')},'identity':{'targets':{'ri':{}}}}
class GuardTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.d=P(self.tmp.name)
  self.j=self.d/'board.json'; self.j.write_text(json.dumps(GOOD)); self.dt=self.d/'compatible';self.dt.write_bytes(b'nokia,xg-040g-mf-ubi\x00airoha,an7583\x00')
  self.sys=self.d/'ubi';self.sys.mkdir(); p=self.sys/'ubi0';p.mkdir(); (p/'mtd_num').write_text('2\n')
  for i,n in enumerate(('bosa','ri')):
   v=self.sys/f'ubi0_{i}';v.mkdir(); (v/'name').write_text(n+'\n'); (v/'reserved_ebs').write_text('3\n'); (v/'usable_eb_size').write_text('126976\n')
  self.stub=self.d/'mock.sh';self.stub.write_text(MOCK);self.query=self.d/'query.py';self.query.write_text(QUERY)
  self.env={**os.environ,'MOCK_BOARD':'nokia,xg-040g-mf-ubi','MOCK_JSON':str(self.j),'MOCK_QUERY':str(self.query)}
  self.helpers=[]
  for i,name in enumerate(('airoha-pon-data','pon-board-identity')):
   src=(ROOT/guard.BASE/name).read_text()
   patched=src if 'validate_mf_ubi_layout()' in src else guard.transform(src,bool(i))
   # Only the test copy redirects metadata paths and intercepts lock/write.
   for f in ('/lib/functions.sh','/usr/share/libubox/jshn.sh','/lib/upgrade/nand.sh'):
    patched=patched.replace('. '+f, '. '+str(self.stub))
   patched=patched.replace('/proc/device-tree/compatible',str(self.dt)).replace('/etc/board.json',str(self.j)).replace('/sys/class/ubi/',str(self.sys)+'/')
   dst=self.d/name; dst.write_text(patched);subprocess.run(['sh','-n',str(dst)],check=True);self.helpers.append(dst)
 def call(self,i,args): return subprocess.run(['sh',str(self.helpers[i]),*args],env=self.env,text=True,capture_output=True)
 def assert_reject(self):
  for i,args in [(0,['list']),(0,['write','bosa']),(1,['list']),(1,['read','ri','pon_sn']),(1,['write','ri','pon_sn=X'])]:
   r=self.call(i,args); self.assertNotEqual(r.returncode,0,(i,args,r.stdout,r.stderr));self.assertNotIn('LOCK_BOUNDARY',r.stdout+r.stderr);self.assertNotIn('FORBIDDEN',r.stderr)
 def test_valid(self):
  for i in (0,1):
   r=self.call(i,['list']);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout),GOOD[('pon_data','identity')[i]])
  for i,args in [(0,['write','bosa']),(1,['read','ri','pon_sn']),(1,['write','ri','pon_sn=X'])]:
   r=self.call(i,args);self.assertEqual(r.returncode,79,r.stderr);self.assertIn('LOCK_BOUNDARY',r.stdout+r.stderr)
 def test_bad_metadata(self):
  for field,x in [('type','mtd'),('size',1),('parent','factory')]:
   for n in ('bosa','ri'):
    with self.subTest(field=field,target=n):
     bad=copy.deepcopy(GOOD);bad['pon_data'][n][field]=x;self.j.write_text(json.dumps(bad));self.assert_reject()
  for kind in ('missing','extra','model','broken'):
   with self.subTest(kind=kind):
    bad=copy.deepcopy(GOOD)
    if kind=='missing': del bad['pon_data']['ri']
    if kind=='extra': bad['pon_data']['third']=bad['pon_data']['bosa']
    if kind=='model':bad['model']['id']='nokia,xg-040g-mf'
    self.j.write_text('{' if kind=='broken' else json.dumps(bad));self.assert_reject()
 def test_actual_board(self):
  self.dt.write_bytes(b'nokia,xg-040g-mf\x00');self.assert_reject();self.dt.write_bytes(b'nokia,xg-040g-mf-ubi\x00');self.env['MOCK_BOARD']='generic';self.assert_reject()
 def test_physical(self):
  f=self.sys/'ubi0_1'/'reserved_ebs';f.write_text('1\n');self.assert_reject();f.write_text('3\n'); n=self.sys/'ubi0_1'/'name';n.write_text('bosa\n');self.assert_reject();n.write_text('ri\n');(self.sys/'ubi0'/'mtd_num').write_text('8\n');self.assert_reject()
 def test_unexpected_target(self):
  for i,args in [(0,['write','bootloader']),(1,['read','bosa','pon_sn']),(1,['write','bosa','pon_sn=X'])]:
   r=self.call(i,args);self.assertNotEqual(r.returncode,0,r.stderr);self.assertNotIn('LOCK_BOUNDARY',r.stdout+r.stderr)
if __name__=='__main__': unittest.main()
