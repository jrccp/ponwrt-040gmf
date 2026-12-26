local method='GET';local status,header;local mutation=0;local map
luci={http={getenv=function(k)assert(k=='REQUEST_METHOD');return method end,status=function(v)status=v end,header=function(k,v)header={k,v}end,setfilehandler=function()mutation=mutation+1;error('upload handler forbidden')end,formvalue=function()mutation=mutation+1;error('upload parse forbidden')end}}
translate=function(s)return s end;SimpleSection={};Map=function(k)assert(k=='appfilter');map={section=function()return {}end};return map end
local f=assert(loadfile(arg[1]));local result=f();assert(result==map and map.readonly and status==nil and mutation==0)
method='POST';result=f();assert(result==map and map.readonly and status==405 and header[1]=='Allow' and header[2]=='GET' and mutation==0)
print('PASS feature GET readonly and POST rejected 405: no upload handling or form parsing')
