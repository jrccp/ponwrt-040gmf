#!/usr/bin/env python3
"""Fail-closed post-patch source contract + actual parser body boundary replay.
The kernel API/ABI is deliberately tested separately by true Kbuild and final image gate.
"""
import pathlib,re,sys,hashlib,subprocess,tempfile,os
r=pathlib.Path(sys.argv[1]); p=r/'oaf/src'; s=(p/'app_filter.c').read_text(); f=(r/'open-app-filter/files/feature_cn.cfg').read_bytes()
assert hashlib.sha256(f).hexdigest()=='67c951f6bf40a4c23976ae969a529e7939257d55c1bdd7faf0d9bc4173868474'
assert s.count('p - begin >= MAX_FEATURE_STR_LEN')==2 and s.count('feature len error %td\\n", p - begin')==2 and 'p - len)' not in s
c=(p/'cJSON.c').read_text();assert 'sprintf(ptr,ret)' not in c and 'sprintf(ptr,str)' not in c and c.count('sprintf(ptr,"%s",ret)')==2 and c.count('sprintf(ptr,"%s",str)')==1
u=(p/'af_utils.c').read_text();assert 'static char *oaf_skip_spaces(' in u and '((unsigned char )*str != 0xa0)' in u and not re.search(r'\bskip_spaces\(',u)
# Extract byte-for-byte patched feature function and compile actual C logic in host harness.
body=s[s.index('static void af_init_feature('):s.index('static void load_feature_buf_from_file(')]
head=r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#define MAX_FEATURE_STR_LEN 128
#define MAX_FEATURE_LINE_LEN 600
#define GFP_KERNEL 0
#define kmalloc(n,f) malloc(n)
#define kfree free
#define AF_ERROR(...) fprintf(stderr,__VA_ARGS__)
#define printk(...) printf(__VA_ARGS__)
#define k_sscanf sscanf
static int calls=0, emit=0;
static int add_app_feature(int id, char *name, char *feature) {
    assert(strlen(feature)<MAX_FEATURE_STR_LEN);calls++;if (emit) printf("%d|%s|%s\n",id,name,feature);return 0;
}
'''
main=r'''
#ifndef BASELINE
static void probe(unsigned n,int comma,int expected) {
  char in[512], part[160];memset(part,'a',n);part[n]='\0';
  int rc=snprintf(in,sizeof(in),"1001 Demo:[%s%s]",part,comma?",tcp":"");assert(rc>0 && rc<(int)sizeof(in));
  calls=0;af_init_feature(in);assert(calls==expected);
}
#endif
int main(int argc,char **argv) {
  assert(argc==2);
#ifndef BASELINE
  probe(126,0,1);probe(127,0,0);probe(128,0,0);probe(127,1,2);probe(128,1,0);
#endif
  FILE *in=fopen(argv[1],"r");assert(in);char line[1024];calls=0;emit=1;while(fgets(line,sizeof(line),in)) { if (line[0]=='\n' || line[0]=='\r') continue; af_init_feature(line); }fclose(in);
  assert(calls==320);printf("STOCK:%d\n",calls);return 0;
}
'''
# The original parser is extracted from the pinned Git object, not reconstructed.
original=subprocess.check_output(['git','-C',str(r),'show','569f93bfd56afc3ae8c21f13fc973926ff6629a5:oaf/src/app_filter.c'],text=True)
orig_body=original[original.index('void af_init_feature('):original.index('void load_feature_buf_from_file(')]
with tempfile.TemporaryDirectory() as td:
 outputs={}
 for which,b in [('baseline',orig_body),('patched',body)]:
  src=pathlib.Path(td)/(which+'.c');exe=pathlib.Path(td)/which
  # Baseline's broken printk argument is intentionally not exercised; stub only its diagnostic,
  # otherwise the original parser body is intact. Patched side uses real format checking.
  h=head.replace('#define printk(...) printf(__VA_ARGS__)','#define printk(...) ((void)0)') if which=='baseline' else head
  src.write_text(h+b+main)
  flags=['-DBASELINE'] if which=='baseline' else []
  subprocess.run(['gcc','-std=gnu11','-Wall','-Wextra','-Wformat=2','-Werror','-fsanitize=address,undefined','-fno-omit-frame-pointer','-no-pie',*flags,str(src),'-o',str(exe)],check=True)
  # Cloud ptrace disallows LeakSanitizer; ASan memory checking and UBSan remain enabled.
  env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0',UBSAN_OPTIONS='halt_on_error=1')
  output=subprocess.check_output([str(exe),str(r/'open-app-filter/files/feature_cn.cfg')],env=env,text=True)
  outputs[which]='\n'.join(line for line in output.splitlines() if not line.startswith('error, feature len error '))
 assert outputs['baseline']==outputs['patched'] and outputs['patched'].endswith('STOCK:320')
print('PASS exact original-vs-patched parser 320 stock tokens (same IDs/names/content), five candidate boundary cases, ASAN/UBSAN')
print('PASS source contract; no override of warnings or kernel ABI')
