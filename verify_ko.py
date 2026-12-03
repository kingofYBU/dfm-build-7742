#!/usr/bin/env python3
"""校验 dfm.ko 是否能被目标内核接受（离线，不动设备）。

用法:
  python verify_ko.py dfm.ko --vermagic "6.12.58-android16-6-gdd6fd5c98918-abogki543627742-4k"
  python verify_ko.py dfm.ko --uname "6.12.58-android16-6-gdd6fd5c98918-abogki543627742-4k"

检查项:
  1. vermagic 全串（内核 load_module 里是字符串比较，差一个字符就 ENOEXEC）
  2. modversions 标志 vs 模块是否带 __versions CRC
  3. import_ns（GKI vendor hook namespace）
  4. 作者 CI 要求的 5 个 hook 符号是否定义
  5. 页大小标记（-4k / -16k）
"""
import argparse
import struct
import sys


def sections(d):
    shoff = struct.unpack_from('<Q', d, 0x28)[0]
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', d, 0x3a)
    secs = []
    for i in range(shnum):
        o = shoff + i * shentsize
        name, typ, flags, addr, off, size, link, info, align, entsize = struct.unpack_from(
            '<IIQQQQIIQQ', d, o)
        secs.append(dict(n=name, t=typ, addr=addr, off=off, sz=size, link=link))
    st = secs[shstrndx]['off']

    def nm(x):
        e = d.index(b'\0', st + x)
        return d[st + x:e].decode(errors='replace')

    for s in secs:
        s['name'] = nm(s['n'])
    return secs


def symbols(d, secs):
    sec = next((s for s in secs if s['name'] == '.symtab'), None)
    if not sec:
        return []
    strsec = secs[sec['link']]
    stroff = strsec['off']
    out = []
    for i in range(sec['sz'] // 24):
        o = sec['off'] + i * 24
        name, info, other, shndx, value, size = struct.unpack_from('<IBBHQQ', d, o)
        e = d.index(b'\0', stroff + name)
        out.append((d[stroff + name:e].decode(errors='replace'), info, shndx, value, size))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ko')
    ap.add_argument('--vermagic')
    ap.add_argument('--uname')
    a = ap.parse_args()

    d = open(a.ko, 'rb').read()
    if d[:4] != b'\x7fELF':
        print('FAIL: not an ELF file')
        return 1
    secs = sections(d)

    modinfo = {}
    for s in secs:
        if s['name'] == '.modinfo':
            for line in d[s['off']:s['off'] + s['sz']].split(b'\0'):
                if b'=' in line:
                    k, v = line.decode(errors='replace').split('=', 1)
                    modinfo[k] = v

    vermagic = modinfo.get('vermagic', '<missing>')
    target = a.vermagic or a.uname
    ok = True

    print('name      :', modinfo.get('name'))
    print('vermagic  :', vermagic)
    print('import_ns :', modinfo.get('import_ns'))
    print('depends   :', modinfo.get('depends'))
    if target:
        print('target    :', target)
        if vermagic == target or vermagic.split()[0] == target:
            print('  [PASS] vermagic exact match')
        else:
            print('  [FAIL] vermagic mismatch -> init_module will return ENOEXEC')
            print('         build with LOCALVERSION such that UTS_RELEASE == target')
            ok = False

    # page size hint
    if vermagic.endswith('-4k'):
        print('pagesize  : 4k (device must use 4K pages)')
    elif vermagic.endswith('-16k'):
        print('pagesize  : 16k (device must use 16K pages)')

    # modversions
    vs = next((s for s in secs if s['name'] == '__versions'), None)
    crc_bytes = vs['sz'] if vs else 0
    has_mv = 'modversions' in vermagic
    print('modversions flag: %s, __versions bytes: %d' % (has_mv, crc_bytes))
    if has_mv and crc_bytes == 0:
        print('  [WARN] declared modversions but no CRC table;')
        print('         CONFIG_MODVERSIONS=y kernel will reject with "no symbol version for module_layout"')
    if has_mv and crc_bytes:
        print('  [INFO] CRC table present: symbols must match the target kernel Module.symvers')

    # hooks required by upstream CI
    syms = {s[0] for s in symbols(d, secs) if s[2] != 0}
    needed = ['cpu_clock_native', 'sf_avc_enter', 'sf_avc_return',
              'sf_display_enter', 'sf_display_return']
    print('hook symbols:')
    for n in needed:
        hit = any(s == n or s.startswith(n + '.') for s in syms)
        print('  %-20s %s' % (n, 'OK' if hit else 'MISSING'))
        if not hit:
            print('     -> check CONFIG_TASKS_RCU/SRCU, CONFIG_KPROBES, SELinux config of KERNEL_SRC')
            ok = False

    print('\nRESULT:', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())

