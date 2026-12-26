import ctypes as c,sys
L=c.CDLL('liblua5.4.so.0'); L.luaL_newstate.restype=c.c_void_p; s=L.luaL_newstate(); L.luaL_openlibs.argtypes=[c.c_void_p];L.luaL_openlibs(s)
L.luaL_loadstring.argtypes=[c.c_void_p,c.c_char_p];L.lua_pcallk.argtypes=[c.c_void_p,c.c_int,c.c_int,c.c_int,c.c_longlong,c.c_void_p];L.lua_tolstring.argtypes=[c.c_void_p,c.c_int,c.c_void_p];L.lua_tolstring.restype=c.c_char_p
script=('arg={[1]='+repr(sys.argv[1])+'}; dofile("feature-test.lua")').encode(); r=L.luaL_loadstring(s,script) or L.lua_pcallk(s,0,0,0,0,None)
if r: print(L.lua_tolstring(s,-1,None).decode()); sys.exit(1)
