#!/usr/bin/env python3
import pathlib,struct,unittest,importlib.util,types,collections
s=importlib.util.spec_from_file_location('gate',pathlib.Path(__file__).with_name('openonu-btf-gate.py'))
g=importlib.util.module_from_spec(s);s.loader.exec_module(g)
def raw(records,strings):
    t=b''.join(records)
    return struct.pack('<HBBIIIII',0xeb9f,1,0,24,0,len(t),len(t),len(strings))+t+strings
def tr(n,k,v,*extra):
    return struct.pack('<III',n,k<<24,v)+struct.pack('<'+'I'*len(extra),*extra)
def make_fixture(mod,delta=0,wrong_proto=False,wrong_name=False):
    name, names=g.EXPECTED[mod]
    base=g.BTF(raw([tr(0,13,0),tr(0,13,0)],b'\0'))
    strings=b''; records=[]
    for i,n in enumerate(names):
        off=1+len(strings)
        strings+=(('wrong_name' if wrong_name and i==0 else n).encode()+b'\0')
        records.append(tr(off,12,3 if wrong_proto else 1))
    btf=g.BTF(raw(records,strings),base)
    ids=list(range(3,len(names)+3))
    setattr(base,'fixture',True)
    data=struct.pack('<II',len(names),1)+b''.join(struct.pack('<II',i+delta,0) for i in ids)
    syms=[('__BTF_ID__set8__'+name,0,len(data))]+[('__BTF_ID__func__'+n+'__'+str(i),8+i*8,4) for i,n in enumerate(names)]
    obj=types.SimpleNamespace(path=pathlib.Path(mod),section=lambda n:data,symbols=lambda n:syms)
    return btf,obj
class Test(unittest.TestCase):
    def test_positive_both_kernel_sets(self):
        for mod,(name,names) in g.EXPECTED.items():
            b,obj=make_fixture(mod)
            self.assertEqual(collections.Counter(g.kfunc_sets(obj,obj,b)[name]),collections.Counter(names))
    def test_all_18_two_lower(self):
        for mod in g.EXPECTED:
            b,obj=make_fixture(mod,-2)
            with self.assertRaisesRegex(ValueError,'not named FUNC'): g.kfunc_sets(obj,obj,b)
    def test_wrong_proto(self):
        for mod in g.EXPECTED:
            with self.assertRaisesRegex(ValueError,'not FUNC_PROTO'): make_fixture(mod,wrong_proto=True)
    def test_wrong_name(self):
        for mod in g.EXPECTED:
            b,obj=make_fixture(mod,wrong_name=True)
            with self.assertRaisesRegex(ValueError,'expected'):g.kfunc_sets(obj,obj,b)
    def test_missing_set(self):
        b,obj=make_fixture('tcp_bbr.ko');obj.symbols=lambda n:[]
        with self.assertRaisesRegex(ValueError,'mandatory'):g.kfunc_sets(obj,obj,b)
    def test_source_bytes(self):
        b,obj=make_fixture('tcp_bbr.ko')
        bad=types.SimpleNamespace(section=lambda n:b'wrong')
        with self.assertRaisesRegex(ValueError,'source/packaged'):g.kfunc_sets(bad,obj,b)
if __name__=='__main__':unittest.main(verbosity=2)
