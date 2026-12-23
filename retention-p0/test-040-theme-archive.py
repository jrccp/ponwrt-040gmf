from pathlib import Path
import io,os,tarfile,sys,struct,zlib,hashlib,subprocess
r=Path(__file__).resolve().parent
base={k:(b"config interface 'lan'\n" if k.endswith('network') else b"config xpon 'line0'\n" if k.endswith('pon') else b"config synthetic 'fixture'\n",0o600) for k in ('etc/config/network','etc/config/pon','etc/config/firewall','etc/config/dhcp')}
readme=b"Drop background here!\naccept jpg jpeg png gif webp mp4 webm\n"
assert hashlib.sha256(readme).hexdigest()=="6a07bf632547bdc22d51acb021c0c09a041e2f39492235ea37862b6ebef58e6e"
def chunk(k,v):return struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v))
png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',16,16,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\x00'+b'\x11\x22\x33'*16)*16))+chunk(b'IEND',b'')
hashv=hashlib.sha256(png).hexdigest(); image='image-'+hashv+'.png';bd='www/luci-static/argon/branding/';bg='www/luci-static/argon/background/'
state=('{"favicon":"'+image+'","logo":"'+image+'"}\n').encode(); mf=('{"name":"OpenWrt","display":"standalone","icons":[{"src":"'+image+'","sizes":"16x16","type":"image/png"}]}\n').encode()
def write(name,items):
 p=r/(name+'.tar.gz')
 with tarfile.open(p,'w:gz') as z:
  for k,(v,mode) in items.items():
   t=tarfile.TarInfo(k);t.mode=mode
   if v is None:t.type=tarfile.SYMTYPE;t.linkname='/etc/config/network';z.addfile(t);continue
   if v==b'__DIR__':t.type=tarfile.DIRTYPE;z.addfile(t);continue
   t.size=len(v);z.addfile(t,io.BytesIO(v))
 return p
def run(helper,p,env,board='nokia,xg-040g-mf-ubi'):
 return subprocess.run(['sh','-c','. "$1"; jrccp_validate_archive "$2" gzip "$3"','--',str(r/helper),str(p),board],env=env).returncode==0
valid_assets={bd+'current.json':(state,0o644),bd+image:(png,0o644),bd+image.replace('.png','.webmanifest'):(mf,0o644)}
cases=[
 ('stock-readme',{bg+'README.md':(readme,0o644)},True),
 ('stock-readme-altered',{bg+'README.md':(b'altered',0o644)},False),
 ('valid-background',{bg+'user image.png':(png,0o644)},True),
 ('large-stream-background',{bg+'synthetic.mp4':(b'\x00\x00\x00\x18ftypisom'+b'\0'*(8*1024*1024),0o644)},True),
 ('valid-branding',valid_assets,True),
 ('valid-empty-state',{bd+'current.json':(b'{ "favicon": "", "logo": "" }\n',0o644)},True),
 ('missing-referenced-image',{bd+'current.json':(state,0o644)},False),
 ('wrong-logo-hash',{bd+'image-'+'0'*64+'.png':(png,0o644)},False),
 ('invalid-json',{bd+'current.json':(b'{"favicon":"https://example.invalid/x","logo":""}',0o644)},False),
 ('wrong-manifest',{bd+image.replace('.png','.webmanifest'):(b'{"start_url":"/"}',0o644)},False),
 ('fake-png',{bg+'bad.png':(b'<script>x</script>',0o644)},False),
 ('svg',{bg+'mal.svg':(b'<svg/>',0o644)},False),
 ('js-in-branding',{bd+'shell.js':(b'alert(1)',0o644)},False),
 ('php-in-background',{bg+'script.php':(b'<?php',0o644)},False),
 ('arbitrary-www',{'www/cgi-bin/luci':(b'bad',0o644)},False),
 ('executable-media',{bg+'x.png':(png,0o755)},False),
 ('link-media',{bg+'x.png':(None,0o644)},False),
 ('directory-ancestors',{'www':(b'__DIR__',0o755),'www/luci-static':(b'__DIR__',0o755),'www/luci-static/argon':(b'__DIR__',0o755),bg.rstrip('/'):(b'__DIR__',0o755),bg+'README.md':(readme,0o644)},True),
 ('leading-dot-slash',{'./'+bg+'README.md':(readme,0o644)},True),
 ('other-asset-dir',{'www/luci-static/argon/js/file.png':(png,0o644)},False),
 ('nested-theme-dir',{bg+'dir/x.png':(png,0o644)},False),
]
for b,dir in [(os.environ.get('TEST_BACKEND','current PATH'),None)]:
 env=dict(os.environ)
 count=0
 for name,extra,expected in cases:
  p=write(name,dict(base,**extra));res=run('archive-guard.sh',p,env)
  assert res==expected,(b,name,res,expected)
  print('PASS',b,name,res);count+=1
 for field in ('network','pon','firewall','dhcp'):
  items=dict(base);del items['etc/config/'+field];p=write('missing-'+field,items);assert not run('archive-guard.sh',p,env);count+=1;print('PASS',b,'missing-'+field,False)
 for field in ("network","pon","firewall","dhcp"):
  items=dict(base);items["etc/config/"+field]=(b"",0o600);p=write("empty-"+field,items);assert not run("archive-guard.sh",p,env);count+=1;print("PASS",b,"empty-"+field,False)
 print('TOTAL',b,count)
