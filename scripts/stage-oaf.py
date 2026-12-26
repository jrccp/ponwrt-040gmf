import pathlib,sys,subprocess,shutil,re,difflib,hashlib
root,src,wrapper=map(pathlib.Path,sys.argv[1:4]); pin='569f93bfd56afc3ae8c21f13fc973926ff6629a5'
assert subprocess.check_output(['git','-C',str(src),'rev-parse','HEAD'],text=True).strip()==pin
make=(wrapper/'Makefile').read_text(); assert pin in make and 'bdf5bcc8fc5ffbf64a318dc87d05fbacb545590224938f839b50c8f4193c1f52' in make
assert not (root/'package/OpenAppFilter').exists(), 'remove outdated clone at workflow source, not blind delete'
wood=root/'package/wood'; wood.mkdir(parents=True,exist_ok=True); dest=wood/'open-app-filter'; assert not dest.exists(); shutil.copytree(wrapper,dest,symlinks=True)
for name in ('open-app-filter','appfilter','oaf','luci-app-oaf'):
 for p in (root/'package/feeds').glob('*/'+name):
  assert p.is_symlink(),p; p.unlink()
make,n=re.subn(r'^\s*AUTOLOAD\s*:?=\s*\$\(call AutoLoad,0,oaf\)\s*$','',make,flags=re.M); assert n==1
make,n=re.subn(r'^PKG_RELEASE\s*:?=\s*1\s*$', 'PKG_RELEASE:=3', make, flags=re.M); assert n==1
(dest/'Makefile').write_text(make)
patchdir=dest/'patches'; patchdir.mkdir(exist_ok=True); patch=[]
def diff(path,old,new):
 p=src/path; a=p.read_text(); assert a.count(old)==1,(path,old); b=a.replace(old,new); patch.extend(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+path,'b/'+path))
diff('open-app-filter/files/appfilter.config',"option record_enable '1'","option record_enable '0'")
diff('open-app-filter/files/appfilter.init','test -f $FEATURE_FILE &&{\n\t\trm $FEATURE_FILE\n\t}',': # atomic replacement of stale feature link below')
# Combine two init changes in one hunk by generating separately is unsafe; regenerate file patch jointly.
patch=patch[:next(i for i,line in enumerate(patch) if line.startswith('--- a/open-app-filter/files/appfilter.init'))]
p='open-app-filter/files/appfilter.init'; a=(src/p).read_text(); b=a.replace('test -f $FEATURE_FILE &&{\n\t\trm $FEATURE_FILE\n\t}',': # replace stale feature link below').replace('ln -s /etc/appfilter/feature.cfg $FEATURE_FILE','ln -sfn /etc/appfilter/feature.cfg "$FEATURE_FILE" || return 1'); assert a!=b; patch.extend(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+p,'b/'+p))
(patchdir/'900-jrccp-safe-defaults.patch').write_text(''.join(patch))
# Strict Linux 6.18 Kbuild repair; only the fixed source kernel module changes.
strict=pathlib.Path(__file__).with_name('910-jrccp-linux-6.18-strict-kbuild.patch')
assert hashlib.sha256(strict.read_bytes()).hexdigest()=='ccf2645f484791b3b8d3afdbc0de93fd57e79dc143386999ed56721f7e9d1cfa', 'OAF strict patch changed'
target=patchdir/strict.name
assert not target.exists()
shutil.copyfile(strict,target)
subprocess.run([sys.executable,str(pathlib.Path(__file__).with_name('prepare-ui.py')),str(src),str(wood/'luci-app-oaf')],check=True)
for helper in ('extend-ui.py','secure-ui.py','feature-readonly.py'):
 subprocess.run([sys.executable,str(pathlib.Path(__file__).with_name(helper)),str(wood/'luci-app-oaf')],check=True)
print('OAF canonical wrapper + official matched UI staged; patch application and metadata gate required')
