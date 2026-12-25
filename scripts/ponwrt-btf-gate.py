#!/usr/bin/env python3
"""Fail-closed PonWrt AN7583 BTF/FIT/rootfs/offline APK release check."""
import argparse, collections, hashlib, gzip, pathlib, re, struct, subprocess, sys, tempfile

def need(ok, msg):
    if not ok:
        raise ValueError(msg)

def digest(b):
    return hashlib.sha256(b).hexdigest()

class ELF:
    """Only ELF64 little-endian AArch64 objects are valid for this release."""
    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.raw = self.path.read_bytes()
        h = struct.unpack_from('<16sHHIQQQIHHHHHH', self.raw)
        need(h[0][:6] == b'\x7fELF\x02\x01' and h[2] == 183, f'{path}: expected little-endian AArch64 ELF64')
        off, stride, count, stringindex = h[6], h[11], h[12], h[13]
        need(stride == 64 and 0 < count and stringindex < count and off+stride*count <= len(self.raw), f'{path}: invalid ELF section table')
        self.sh = [struct.unpack_from('<IIQQQQIIQQ', self.raw, off+i*stride) for i in range(count)]
        s = self.data(self.sh[stringindex])
        self.sections = {self.cstring(s,x[0]): (i,x) for i,x in enumerate(self.sh)}
    @staticmethod
    def cstring(s, o):
        need(o < len(s), f'invalid string offset {o}')
        end=s.find(b'\0',o)
        need(end >= 0, 'unterminated string')
        return s[o:end].decode('utf-8','surrogateescape')
    def data(self,s):
        need(s[4]+s[5] <= len(self.raw), f'{self.path}: section outside ELF')
        return self.raw[s[4]:s[4]+s[5]]
    def section(self, name):
        return self.data(self.sections[name][1]) if name in self.sections else None
    def symbols(self, name):
        if name not in self.sections or '.symtab' not in self.sections:
            return []
        i,_=self.sections[name]
        _,sh=self.sections['.symtab']
        names=self.data(self.sh[sh[6]])
        raw=self.data(sh)
        need(sh[9]==24 and len(raw)%24==0,'invalid ELF64 symbols')
        return [(self.cstring(names,a),v,z) for a,info,other,ndx,v,z in struct.iter_unpack('<IBBHQQ',raw) if ndx==i]

KIND={1:'INT',2:'PTR',3:'ARRAY',4:'STRUCT',5:'UNION',6:'ENUM',7:'FWD',8:'TYPEDEF',9:'VOLATILE',10:'CONST',11:'RESTRICT',12:'FUNC',13:'FUNC_PROTO',14:'VAR',15:'DATASEC',16:'FLOAT',17:'DECL_TAG',18:'TYPE_TAG',19:'ENUM64'}
class BTF:
    def __init__(self, data, base=None):
        magic,version,flags,hlen,to,tl,so,sl=struct.unpack_from('<HBBIIIII',data)
        need(magic==0xeb9f and version==1 and hlen>=24 and hlen+to+tl<=len(data) and hlen+so+sl<=len(data),'invalid BTF header')
        self.types=list(base.types if base else [None])
        first=len(self.types)
        strings=data[hlen+so:hlen+so+sl]
        self.strings=(base.strings if base else b'')+strings
        t=data[hlen+to:hlen+to+tl]
        i=0
        while i<len(t):
            need(i+12<=len(t),'truncated BTF type')
            nameoff,info,val=struct.unpack_from('<III',t,i)
            kind=(info>>24)&31; n=info&65535
            need(kind in KIND, f'unsupported BTF kind {kind}')
            extra={1:4,2:0,3:12,4:12*n,5:12*n,6:8*n,7:0,8:0,9:0,10:0,11:0,12:0,13:8*n,14:4,15:12*n,16:0,17:4,18:0,19:12*n}[kind]
            need(i+12+extra<=len(t),'truncated BTF record')
            name=ELF.cstring(self.strings,nameoff)
            words=struct.unpack_from('<'+'I'*(extra//4),t,i+12) if extra else ()
            self.types.append((kind,name,val,words));i+=12+extra
        need(i==len(t),'BTF block length mismatch')
        # Validate references, particularly every FUNC -> FUNC_PROTO.
        # The split BTF may use base IDs; check against the actual final base.
        for idx in range(first,len(self.types)):
            k,name,val,w=self.types[idx];refs=[];namerefs=[]
            if k in (2,8,9,10,11,12,13,14,17,18): refs.append(val)
            if k==3: refs.extend(w[:2])
            if k in (4,5): refs.extend(w[1::3]);namerefs.extend(w[0::3])
            if k==6: namerefs.extend(w[0::2])
            if k==13: refs.extend(w[1::2]);namerefs.extend(w[0::2])
            if k==15: refs.extend(w[0::3])
            if k==19: namerefs.extend(w[0::3])
            need(all(0<=r<len(self.types) for r in refs),f'BTF type {idx} {name}: invalid type ref')
            for o in namerefs: ELF.cstring(self.strings,o)
            if k==12: need(val and self.types[val][0]==13,f'BTF FUNC {idx} {name} -> {val} not FUNC_PROTO')
    def func_name(self,num):
        need(0<num<len(self.types),f'kfunc ID {num} out of range')
        k,name,val,_=self.types[num]
        need(k==12 and bool(name) and val>0 and self.types[val][0]==13,
             f'kfunc ID {num}: {KIND[k]}({name}), not named FUNC->FUNC_PROTO')
        return name

EXPECTED={
 'nf_conntrack.ko': ('nf_ct_kfunc_set',('bpf_xdp_ct_alloc','bpf_xdp_ct_lookup','bpf_skb_ct_alloc','bpf_skb_ct_lookup','bpf_ct_insert_entry','bpf_ct_release','bpf_ct_set_timeout','bpf_ct_change_timeout','bpf_ct_set_status','bpf_ct_change_status')),
 'tcp_bbr.ko': ('tcp_bbr_check_kfunc_ids',('bbr_init','bbr_main','bbr_sndbuf_expand','bbr_skb_marked_lost','bbr_undo_cwnd','bbr_cwnd_event','bbr_ssthresh','bbr_tso_segs','bbr_set_state')),
 'nf_flow_table.ko': ('nf_ft_kfunc_set',('bpf_xdp_flow_lookup',)),
 'nf_nat.ko': ('nf_nat_kfunc_set',('bpf_ct_set_nat_info',))
}
def kfunc_sets(source, final, btf):
    raw=final.section('.BTF_ids')
    need(raw is not None and raw == source.section('.BTF_ids'),'source/packaged BTF_ids differ')
    symbols=source.symbols('.BTF_ids')
    # Resolver sorts sets, so match names by multiset, not by source ID-symbol position.
    id_syms=[(m.group(1),o) for n,o,z in symbols if (m:=re.fullmatch(r'__BTF_ID__func__(.*)__[0-9]+',n))]
    sets={}
    for n,off,size in symbols:
        if not n.startswith('__BTF_ID__set8__'): continue
        need(off+8<=len(raw) and off%4==0,'invalid BTF set8 header')
        count,flags=struct.unpack_from('<II',raw,off)
        if not flags&1: continue
        need(count>0 and size==8+count*8 and off+size<=len(raw), f'{n}: invalid KFUNCS set length/count')
        expected=[nm for nm,o in id_syms if off+8<=o<off+size and (o-off-8)%8==0]
        ids=[struct.unpack_from('<I',raw,off+8+j*8)[0] for j in range(count)]
        actual=[btf.func_name(x) for x in ids]
        need(len(expected)==count and collections.Counter(expected)==collections.Counter(actual),
            f'{n}: expected {expected}; actual {actual}')
        need(ids==sorted(ids),f'{n}: unresolved/unsorted set')
        key=n.removeprefix('__BTF_ID__set8__')
        need(key not in sets, f'duplicate set8 {key}')
        sets[key]=actual
    if final.path.name in EXPECTED:
        setname,names=EXPECTED[final.path.name]
        need(setname in sets and collections.Counter(sets[setname])==collections.Counter(names),
             f'{final.path.name}: mandatory kernel set {setname} missing/wrong')
    return sets

def module_paths(d):
    d=pathlib.Path(d)
    compressed=[p for p in d.rglob('*.ko.*') if p.name.endswith(('.gz','.xz','.zst'))]
    need(not compressed,f'unsupported compressed modules (not silently skipped): {compressed[:3]}')
    return sorted(d.rglob('*.ko'))

def witness(elf, destination):
    e=ELF(elf);data=e.section('.BTF');need(data is not None and len(data)>24,'vmlinux .BTF missing')
    h=digest(data);dest=pathlib.Path(destination)
    if dest.exists():
        need(dest.read_text().strip()==h, f'PonWrt base BTF changed across build phase: {dest.read_text().strip()} -> {h}')
    else:
        # Exclusive creation; never overwrite prior witness on resume.
        with dest.open('x') as fp: fp.write(h+'\n')
    print(f'BASE_BTF_WITNESS {h}')

def check_kernel_build(args):
    # Run immediately after the ordinary kernel+modules phase, before package
    # install/strip. This fails before stale modules can be used by package recipes.
    e=ELF(args.vmlinux);raw=e.section('.BTF');need(raw is not None,'kernel .BTF missing')
    base=BTF(raw)
    image=pathlib.Path(args.image).read_bytes()
    need(image.count(raw)==1,'ordinary arm64 Image does not have exact same vmlinux BTF')
    modules=module_paths(args.kernel_dir);need(modules,'kernel build has no module artifacts')
    mandatory=set()
    for p in modules:
        src=ELF(p);bb=src.section('.BTF');bi=src.section('.BTF_ids')
        if bb is None:need(bi is None,f'{p.name}: missing BTF with IDs');continue
        if src.section('.BTF.base') is not None:
            need(bi is None,f'{p.name}: distilled-base kfuncs need distinct relocation validator')
            BTF(bb,BTF(src.section('.BTF.base')));continue
        btf=BTF(bb,base)
        if bi is not None:
            sets=kfunc_sets(src,src,btf)
            if sets:print(f'KERNEL_BUILD_KFUNCS {p.name}: {sets}')
        if p.name in EXPECTED:
            need(bi is not None,f'{p.name}: missing mandatory IDs')
            mandatory.add(p.name)
    need(set(EXPECTED)==mandatory,'mandatory BTF kfunc modules absent from kernel build')
    witness(args.vmlinux,args.witness)
    print(f'PASS kernel modules phase: final ordinary Image + {len(modules)} module artifacts')

def check_release(args):
    e=ELF(args.vmlinux);data=e.section('.BTF')
    need(data is not None,'no vmlinux BTF')
    base=BTF(data)
    need(pathlib.Path(args.witness).read_text().strip()==digest(data),'final vmlinux differs from modules-phase base witness')
    raw=gzip.decompress(pathlib.Path(args.fit_kernel_gzip).read_bytes())
    need(raw.count(data)==1,'exact final ELF BTF not present exactly once in actual decompressed FIT kernel')
    print(f'FINAL_FIT_BASE sha256={digest(data)} records={len(base.types)-1} bytes={len(data)}')
    source_paths=collections.defaultdict(list)
    for p in pathlib.Path(args.build_dir).rglob('*.ko'):
        source_paths[p.name].append(p)
    seen={}
    matched=set()
    def audit(path):
        final=ELF(path); bb=final.section('.BTF'); bi=final.section('.BTF_ids')
        h=digest(final.raw)
        if path.name in seen:
            need(seen[path.name]==h, f'{path.name}: different bytes across APKs/rootfs')
            return
        seen[path.name]=h
        if bb is None:
            need(bi is None and path.name not in EXPECTED,f'{path.name}: BTF missing despite BTF_ids/mandatory set')
            print(f'NO_BTF {path.name} sha256={h} (no kfunc IDs)')
            return
        if final.section('.BTF.base') is not None:
            # Distilled base changes runtime relocation semantics. Never claim kfunc checks on it
            # using a guessed global offset. For modules without BTF_ids, only structural parse.
            need(bi is None and path.name not in EXPECTED,f'{path.name}: unresolved distilled-base BTF_ids gate')
            dbase=BTF(final.section('.BTF.base'));BTF(bb,dbase)
            print(f'DISTILLED_BASE_NO_IDS {path.name} sha256={h} (structure only; not runtime proof)')
            return
        btf=BTF(bb,base)
        if bi is None:
            need(path.name not in EXPECTED,f'{path.name}: mandatory BTF_ids missing')
            print(f'SPLIT_BTF {path.name} sha256={h} records={len(btf.types)-len(base.types)}')
            return
        sources=[]
        for p in source_paths[path.name]:
            try:
                candidate=ELF(p)
                if candidate.section('.BTF')==bb and candidate.section('.BTF_ids')==bi and any(n.startswith('__BTF_ID__') for n,_,_ in candidate.symbols('.BTF_ids')):
                    sources.append(candidate)
            except (OSError,ValueError,struct.error): continue
        need(sources,f'{path.name}: no unstripped matching build ELF with BTF ID symbols')
        results=[kfunc_sets(src,final,btf) for src in sources]
        need(all(res==results[0] for res in results),'ambiguous kfunc sets across matching build artifacts')
        for n, names in results[0].items():
            print(f'KFUNC_SET {path.name}:{n} count={len(names)} names={",".join(names)}')
        if path.name in EXPECTED:matched.add(path.name)
        print(f'KFUNC_ELF {path.name} sha256={h} sets={len(results[0])}')
    installed=module_paths(pathlib.Path(args.rootfs)/'lib/modules')
    need(installed,'no actual FIT rootfs modules')
    for p in installed: audit(p)
    need(set(EXPECTED)<=matched,'mandatory kfunc modules not present in actual FIT rootfs')
    installed_hash={p.name:digest(p.read_bytes()) for p in installed}
    apk_paths=sorted(pathlib.Path(args.apk_dir).rglob('kmod-*.apk'))
    need(apk_paths,'no signed same-build kmod APKs')
    packaged={}
    for p in apk_paths:
        with tempfile.TemporaryDirectory(prefix='ponwrt-kmod-') as d:
            subprocess.run([args.apk,'--keys-dir',str(pathlib.Path(args.rootfs)/'etc/apk/keys'),'--no-network','verify',str(p)],check=True,stdout=subprocess.DEVNULL)
            subprocess.run([args.apk,'--keys-dir',str(pathlib.Path(args.rootfs)/'etc/apk/keys'),'--no-network','extract','--destination',d,str(p)],check=True,stdout=subprocess.DEVNULL)
            paths=module_paths(d)
            for mod in paths:
                sha=digest(mod.read_bytes())
                need(packaged.setdefault(mod.name,sha)==sha,f'{mod.name}: duplicate package bytes differ')
                audit(mod)
    need(all(packaged.get(n)==v for n,v in installed_hash.items()),'embedded rootfs modules missing/mismatched in same-build APKs')
    print(f'PASS final FIT base + {len(installed)} installed module files + {len(apk_paths)} verified kmod APKs, {len(seen)} unique module basenames; runtime load not performed')

def inspect_legacy(args):
    # Read-only positive/negative control for stripped older artifact with raw
    # FIT kernel BTF. Never substitutes for release's exact witness, signed APK
    # and unstripped source-symbol validation.
    raw=pathlib.Path(args.base_btf).read_bytes();base=BTF(raw)
    mods=module_paths(pathlib.Path(args.rootfs)/'lib/modules')
    need(mods,'no legacy rootfs modules')
    matched=set(); counts=collections.Counter(); total=0
    for p in mods:
        e=ELF(p);bb=e.section('.BTF');bi=e.section('.BTF_ids')
        if bb is None:
            need(bi is None and p.name not in EXPECTED,f'{p.name}: missing BTF')
            counts['no_btf']+=1;continue
        db=e.section('.BTF.base')
        if db is not None:
            need(bi is None and p.name not in EXPECTED,f'{p.name}: distilled legacy kfuncs unverified')
            BTF(bb,BTF(db));counts['distilled']+=1;continue
        btf=BTF(bb,base);counts['split']+=1
        if bi is None:
            need(p.name not in EXPECTED,f'{p.name}: mandatory BTF_ids absent');continue
        need(p.name in EXPECTED,f'{p.name}: unexpected legacy BTF IDs; source-symbol evidence required')
        setname,names=EXPECTED[p.name]
        # These 4 known native modules have a single KFUNCS set that ends
        # the BTF_ids section (nf_conntrack has an unrelated leading ID list).
        offsets=[]
        for off in range(0,len(bi)-7,4):
            n,flags=struct.unpack_from('<II',bi,off)
            if flags==1 and n==len(names) and off+8+n*8==len(bi): offsets.append(off)
        need(len(offsets)==1,f'{p.name}: ambiguous stripped legacy KFUNCS set')
        off=offsets[0]; ids=[struct.unpack_from('<I',bi,off+8+j*8)[0] for j in range(len(names))]
        actual=[btf.func_name(i) for i in ids]
        need(ids==sorted(ids) and collections.Counter(actual)==collections.Counter(names),
            f'{p.name}: legacy KFUNCS name/order mismatch {actual}')
        matched.add(p.name);total+=len(actual)
        print(f'LEGACY_KFUNC_SET {p.name}:{setname} count={len(actual)} names={",".join(actual)}')
    need(matched==set(EXPECTED),'legacy mandatory KFUNCS sets missing')
    print(f'PASS stripped legacy control only: base={digest(raw)} types={len(base.types)-1} modules={len(mods)} {dict(counts)} kfuncs={total}; NOT release approval')

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True)
    w=sub.add_parser('witness');w.add_argument('vmlinux');w.add_argument('destination')
    k=sub.add_parser('kernel-build')
    for n in ['vmlinux','witness','image','kernel-dir']: k.add_argument('--'+n,required=True)
    old=sub.add_parser('inspect-legacy');old.add_argument('--base-btf',required=True);old.add_argument('--rootfs',required=True)
    c=sub.add_parser('release')
    for n in ['vmlinux','witness','fit-kernel-gzip','rootfs','build-dir','apk','apk-dir']: c.add_argument('--'+n,required=True)
    a=p.parse_args()
    try:
        if a.cmd=='witness':witness(a.vmlinux,a.destination)
        elif a.cmd=='kernel-build':check_kernel_build(a)
        elif a.cmd=='inspect-legacy':inspect_legacy(a)
        else:check_release(a)
    except (ValueError,OSError,struct.error,subprocess.CalledProcessError,KeyError) as e:
        print(f'FAIL PonWrt BTF: {e}',file=sys.stderr);return 1
    return 0
if __name__=='__main__':sys.exit(main())
