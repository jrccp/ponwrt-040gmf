#!/usr/bin/env python3
"""Strict mkimage -l payload index resolver for the OpenONU R4 release gate."""
import argparse
import re
from pathlib import Path

KINDS = ("kernel", "fdt", "rootfs")
HEADER = re.compile(r"\s*Image\s+([0-9]+)\s+\(([^()\s]+)\)\s*")
KIND = re.compile(r"(kernel|fdt|rootfs)[-@].+")
def resolve(listing, kind):
    if kind not in KINDS:
        raise ValueError("unknown payload type")
    indices, names, selected = set(), set(), {k: [] for k in KINDS}
    for line in listing.splitlines():
        if not re.match(r"\s*Image\s", line):
            continue
        m = HEADER.fullmatch(line)
        if not m:
            raise ValueError("malformed FIT Image header: " + line)
        index, name = int(m.group(1)), m.group(2)
        if index in indices or name in names:
            raise ValueError("duplicate FIT image index or name")
        indices.add(index)
        names.add(name)
        k = KIND.fullmatch(name)
        if k:
            selected[k.group(1)].append(index)
    for k in KINDS:
        if len(selected[k]) != 1:
            raise ValueError(f"expected exactly one {k} image, got {len(selected[k])}")
    return selected[kind][0]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("listing", type=Path)
    parser.add_argument("kind", choices=KINDS)
    args = parser.parse_args()
    try:
        print(resolve(args.listing.read_text(encoding="utf-8"), args.kind))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"FIT index gate: {exc}\n")

if __name__ == "__main__":
    main()
