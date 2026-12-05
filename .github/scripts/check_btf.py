#!/usr/bin/env python3
# Fail the build when vmlinux BTF is truncated.
# susfs_guard_lkm (KernelSU Next) validates these functions via BTF and
# refuses to load with -ENOENT if any FUNC entry is missing.
import struct
import sys

REQUIRED = [
    "fsnotify_alloc_group",
    "fsnotify_add_mark",
    "fsnotify_init_mark",
    "fsnotify_put_mark",
    "fsnotify_destroy_group",
    "fsnotify_wait_marks_destroyed",
    "load_module",
]
MIN_FUNCS = 50000  # stock S918B 5.15 kernel has ~62k


def btf_section(path):
    d = open(path, "rb").read()
    if d[:4] != b"\x7fELF" or d[4] != 2 or d[5] != 1:
        sys.exit("not a little-endian ELF64 file: " + path)
    shoff, = struct.unpack_from("<Q", d, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", d, 0x3A)
    def sh(i):
        return struct.unpack_from("<IIQQQQIIQQ", d, shoff + i * shentsize)
    stroff = sh(shstrndx)[4]
    for i in range(shnum):
        name, _, _, _, off, size, *_ = sh(i)
        nm = d[stroff + name:d.index(b"\0", stroff + name)]
        if nm == b".BTF":
            return d[off:off + size]
    sys.exit(".BTF section not found in " + path)


def funcs(btf):
    magic, _, _, hl, toff, tlen, soff, slen = struct.unpack_from("<HBBIIIII", btf, 0)
    if magic != 0xEB9F:
        sys.exit("bad BTF magic")
    t = btf[hl + toff:hl + toff + tlen]
    s = btf[hl + soff:hl + soff + slen]
    extra = {1: lambda v: 4, 3: lambda v: 12, 4: lambda v: 12 * v,
             5: lambda v: 12 * v, 6: lambda v: 8 * v, 13: lambda v: 8 * v,
             14: lambda v: 4, 15: lambda v: 12 * v, 17: lambda v: 4,
             19: lambda v: 12 * v}
    out = set()
    o = 0
    while o < len(t):
        name_off, info, _ = struct.unpack_from("<III", t, o)
        o += 12
        kind = (info >> 24) & 0x1F
        vlen = info & 0xFFFF
        o += extra.get(kind, lambda v: 0)(vlen)
        if kind == 12:
            out.add(s[name_off:s.index(b"\0", name_off)].decode())
    return out


f = funcs(btf_section(sys.argv[1]))
missing = [n for n in REQUIRED if n not in f]
print(f"BTF FUNC entries: {len(f)}")
print(f"missing required FUNCs: {missing or 'none'}")
if missing or len(f) < MIN_FUNCS:
    print("::error::vmlinux BTF is truncated; susfs_guard_lkm will fail to load")
    sys.exit(1)
