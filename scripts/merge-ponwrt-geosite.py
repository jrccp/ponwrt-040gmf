#!/usr/bin/env python3
"""Preserve all native V2Fly GeoSite entries and add only required missing codes
from the already versioned/verified Loyalsoldier companion file. Data only."""
import argparse
import hashlib
from pathlib import Path
import sys

REQUIRED = {b"YOUTUBE", b"STEAM", b"EPICGAMES", b"GFW", b"CATEGORY-SPEEDTEST", b"CN", b"GEOLOCATION-!CN"}

def varint(buf, i):
    value = 0
    for shift in range(0, 70, 7):
        if i >= len(buf):
            raise ValueError("truncated varint")
        b = buf[i]; i += 1
        value |= (b & 127) << shift
        if b < 128:
            return value, i
    raise ValueError("overlong varint")

def fields(buf):
    i = 0
    while i < len(buf):
        start = i
        tag, i = varint(buf, i)
        code, wire = tag >> 3, tag & 7
        if code == 0:
            raise ValueError("invalid protobuf field number")
        if wire == 0:
            payload, i = varint(buf, i)
        elif wire in (1, 5):
            n = 8 if wire == 1 else 4
            if i+n > len(buf): raise ValueError("truncated fixed field")
            payload = buf[i:i+n]; i += n
        elif wire == 2:
            n, i = varint(buf, i)
            if n > len(buf)-i: raise ValueError("truncated length-delimited field")
            payload = buf[i:i+n]; i += n
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        yield code, wire, payload, buf[start:i]

def parse(path):
    data = path.read_bytes()
    entries = {}
    for code, wire, payload, raw in fields(data):
        if (code, wire) != (1, 2):
            raise ValueError("unexpected top-level GeoSite/GeoIP field")
        codes = [v for c,w,v,_ in fields(payload) if (c,w)==(1,2)]
        if len(codes) != 1 or not codes[0] or len(codes[0]) > 128:
            raise ValueError("invalid geodata category")
        key = codes[0].upper()
        if key in entries:
            raise ValueError(f"duplicate category {key!r}")
        entries[key] = (payload, raw)
    if not entries:
        raise ValueError("empty geodata file")
    return data, entries

def steam_cn(entries):
    if b"STEAM" not in entries:
        return False
    for c,w,p,_ in fields(entries[b"STEAM"][0]):
        if (c,w)!=(2,2): continue
        for ac,aw,attr,_ in fields(p):
            if (ac,aw)!=(3,2): continue
            if any((k,kw)==(1,2) and v.lower()==b"cn" for k,kw,v,_ in fields(attr)):
                return True
    return False

def audit(entries):
    missing = REQUIRED.difference(entries)
    if missing:
        raise ValueError("required categories missing: " + ",".join(x.decode() for x in sorted(missing)))
    if not steam_cn(entries):
        raise ValueError("required STEAM@CN attribute missing")
    print("required geosite categories present:", ",".join(x.decode() for x in sorted(REQUIRED)), "steam@cn attribute=yes")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["merge","audit"])
    ap.add_argument("--native", required=True, type=Path)
    ap.add_argument("--supplement", type=Path)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--geoip", type=Path)
    a = ap.parse_args()
    base, native = parse(a.native)
    if a.mode == "merge":
        if not a.supplement or not a.output: ap.error("merge requires --supplement and --output")
        _, extra = parse(a.supplement)
        missing = REQUIRED.difference(native)
        if not missing.issubset(extra):
            raise ValueError("required categories missing even in paired supplementary data")
        merged = base + b"".join(extra[k][1] for k in sorted(missing))
        if a.output.exists():
            if a.output.read_bytes() != merged: raise ValueError("refusing to overwrite inconsistent geosite output")
        else:
            with a.output.open("xb") as f: f.write(merged)
        _, result = parse(a.output)
        if not all(result[k][1] == v[1] for k,v in native.items()): raise ValueError("native entry bytes changed")
        print(f"native={len(native)} final={len(result)} added={','.join(k.decode() for k in sorted(missing))} size={len(merged)} sha256={hashlib.sha256(merged).hexdigest()}")
        audit(result)
    else:
        print(f"geosite sha256={hashlib.sha256(base).hexdigest()} categories={len(native)}")
        audit(native)
    if a.geoip:
        data, ip = parse(a.geoip)
        if not {b"CN", b"PRIVATE"}.issubset(ip):
            raise ValueError("required GeoIP CN/PRIVATE missing")
        print(f"geoip sha256={hashlib.sha256(data).hexdigest()} categories={len(ip)}")
if __name__ == "__main__":
    try:
        main()
    except (ValueError,OSError) as exc:
        print("GEODATA GATE FAILED:",exc,file=sys.stderr)
        sys.exit(1)

