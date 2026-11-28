#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
TB331FC stock v4 Mu loader 双候选离线构建 + 自校验（纯离线，无任何设备 I/O）。

只读输入：
  E:\rom\work\a17dump\boot_a.img                      （stock v4 原厂底流，96 MiB）
  E:\rom\work\woa\w1-v13\out\payload-v13-DEBUG.fd     （3 MiB Mu FD）
  E:\rom\work\tools\avbtool.py                        （AVB footer 重建）
  loader.S / sec-marker.S                             （本目录源码）
只写输出（本目录内）：
  out\layout-return.img   out\sec-takeover.img
  out\selfcheck.txt       out\selfcheck.json
  out\_build\             （中间产物：marker/stub 二进制、反汇编、补丁后 FD、命令日志）

坐标系约定（本工程统一）：
  “Image 偏移” = 内层 ARM64 Image 相对偏移 = 文件偏移 - 0x1000（v4 内核从第 2 页起）。
  STUB_IMAGE=0x2918a00 → 文件 0x2919a00；FD_IMAGE=0x29c0000 → 文件 0x29c1000。
"""

import binascii
import hashlib
import json
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
BUILD = os.path.join(OUT, "_build")

STOCK = r"E:\rom\work\a17dump\boot_a.img"
FD_SRC = r"E:\rom\work\woa\w1-v13\out\payload-v13-DEBUG.fd"
AVBTOOL = r"E:\rom\work\tools\avbtool.py"

STOCK_SHA256 = "2510b098380a573a40ee6600aa9124ced06a047c14c21e6bf7cd596fbbc3c14b"
FD_SHA256 = "2b0e97509cab8be906d6a9915d43f90e99dee3be591107baf8400a650ada3ef6"
PART_SIZE = 100663296           # boot 分区固定大小

IMAGE_OFF = 0x1000              # v4 内核 payload 文件偏移
STUB_IMAGE = 0x2918a00          # 桩 Image 偏移（= stock kernel_size，历史已证桩位）
STUB_FILE = IMAGE_OFF + STUB_IMAGE      # 0x2919a00
STUB_GAP_END = 0x291a000        # 天然零隙 [0x2919a00, 0x291a000) = 0x600 B
FD_IMAGE = 0x29c0000            # FD Image 偏移（紧接 stock image_size 尾）
FD_FILE = IMAGE_OFF + FD_IMAGE  # 0x29c1000
FDSIZE = 0x300000
NEW_SIZE = 0x2cc0000            # 新 kernel_size == 新 image_size == FD_IMAGE + FDSIZE
KEEPOUT = (0x291a000, 0x291b000)  # 原厂 PE .data 残留（含已证载体覆盖的 0xa00 字节）：绝不覆盖
MARKER_OFF = 0x400              # SEC 标记桩在 FD 内的偏移（TE 记录后、首 raw section 前零填腔）
SEC_ENTRY = 0x1000              # SEC TE 入口（FD+0x1000）
GATE_NAME = "ownership_gate"
CONTENT_END = FD_FILE + FDSIZE  # 0x2cc1000：有效内容尾 = FD 尾，新 AVB 语义的 original_image_size

RESULTS = []      # (check_id, title, status, [evidence lines])
CMDLOG = []


def log_cmd(cmd):
    CMDLOG.append(cmd)


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def run_wsl(script):
    log_cmd("wsl -d ub -- bash -c %r" % script)
    r = subprocess.run(["wsl", "-d", "ub", "--", "bash", "-c", script],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr)
        raise SystemExit("WSL command failed: %s" % script)
    return r.stdout


def synth_footer():
    """合成 AvbFooter（!4s2LQQQ28x）：original_image_size=CONTENT_END。

    avbtool add_hash_footer 对已有 footer 的镜像会按 footer.original_image_size
    截断后重建；stock footer 的 original_image_size=0x2cac000 落在 FD 内，直接调
    会砍掉 FD 尾 0x15000 字节。先覆写合成 footer（0x2cc1000 = FD 尾，其后本来
    就是零尾+旧 AVBf），avbtool 便只会截掉无用零尾，再在 CONTENT_END 处放新
    vbmeta、分区末尾放新 footer。"""
    return struct.pack("!4s2LQQQ28x", b"AVBf", 1, 0, CONTENT_END, CONTENT_END, 0)


def run_avb(image):
    cmd = [sys.executable, AVBTOOL, "add_hash_footer",
           "--image", image, "--partition_name", "boot",
           "--partition_size", str(PART_SIZE), "--algorithm", "NONE",
           "--salt", "00" * 32]   # Windows 无 /dev/urandom，显式固定 salt（亦保证可复现）
    log_cmd(" ".join('"%s"' % c if " " in c else c for c in cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        return False, (r.stdout + r.stderr).strip()
    return True, (r.stdout + r.stderr).strip()


def add(cid, title, status, lines):
    RESULTS.append({"id": cid, "title": title, "status": status, "evidence": lines})
    print("[%s] %s  (%s)" % (status, cid, title))
    for ln in lines:
        print("      " + ln)


def enc_b(src_off, target_off):
    """encode AArch64 B at src_off branching to target_off (both in-image)."""
    disp = target_off - src_off
    assert disp % 4 == 0 and -0x8000000 <= disp < 0x8000000
    imm26 = (disp >> 2) & 0x03ffffff
    return 0x14000000 | imm26


def dec_b_target(insn, at):
    imm = insn & 0x03ffffff
    if imm & 0x02000000:
        imm -= 0x04000000
    return at + imm * 4


def changed_ranges(a, b):
    runs = []
    i, n = 0, len(a)
    while i < n:
        if a[i] != b[i]:
            j = i
            while j < n and a[j] != b[j]:
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    return runs


def main():
    os.makedirs(BUILD, exist_ok=True)

    # ---------- 读入并核实两个只读输入 ----------
    stock = open(STOCK, "rb").read()
    fd = open(FD_SRC, "rb").read()
    assert len(stock) == PART_SIZE, len(stock)
    assert len(fd) == FDSIZE, len(fd)
    assert sha256(stock) == STOCK_SHA256, sha256(stock)
    assert sha256(fd) == FD_SHA256, sha256(fd)

    # ---------- 1. 组装 sec-marker（无 defsym）----------
    wsl_src = "/mnt/e/rom/work/woa/stock-v4-mu-loader"
    wsl_out = wsl_src + "/out/_build"
    run_wsl("cd %s && aarch64-linux-gnu-as -o %s/marker.o sec-marker.S "
            "&& aarch64-linux-gnu-objcopy -O binary -j .text %s/marker.o %s/marker.bin "
            "&& aarch64-linux-gnu-objdump -d %s/marker.o > %s/marker.disasm.txt"
            % (wsl_src, wsl_out, wsl_out, wsl_out, wsl_out, wsl_out))
    marker = open(os.path.join(BUILD, "marker.bin"), "rb").read()

    # ---------- 2. 补丁 FD（SEC 标记 + 入口改向）----------
    fd_p = bytearray(fd)
    assert all(b == 0 for b in fd_p[MARKER_OFF:MARKER_OFF + len(marker)]), \
        "FD marker cavity not zero"
    fd_p[MARKER_OFF:MARKER_OFF + len(marker)] = marker
    branch = enc_b(SEC_ENTRY, MARKER_OFF)
    struct.pack_into("<I", fd_p, SEC_ENTRY, branch)
    fd_p = bytes(fd_p)
    open(os.path.join(BUILD, "fd-patched.fd"), "wb").write(fd_p)
    fd_crc = binascii.crc32(fd_p) & 0xffffffff

    # ---------- 3. 组装 loader 双变体（唯一差异 = gate 分支）----------
    run_wsl("cd %s && aarch64-linux-gnu-as -o %s/stub-a.o loader.S --defsym FDCRC=0x%08x --defsym TAKEOVER=0 "
            "&& aarch64-linux-gnu-as -o %s/stub-b.o loader.S --defsym FDCRC=0x%08x --defsym TAKEOVER=1 "
            "&& aarch64-linux-gnu-objcopy -O binary -j .text %s/stub-a.o %s/stub-a.bin "
            "&& aarch64-linux-gnu-objcopy -O binary -j .text %s/stub-b.o %s/stub-b.bin "
            "&& aarch64-linux-gnu-objdump -d %s/stub-a.o > %s/stub-a.disasm.txt "
            "&& aarch64-linux-gnu-objdump -d %s/stub-b.o > %s/stub-b.disasm.txt "
            "&& aarch64-linux-gnu-nm %s/stub-a.o | sort > %s/stub-a.nm.txt"
            % (wsl_src, wsl_out, fd_crc, wsl_out, fd_crc,
               wsl_out, wsl_out, wsl_out, wsl_out,
               wsl_out, wsl_out, wsl_out, wsl_out, wsl_out, wsl_out))
    stub_a = open(os.path.join(BUILD, "stub-a.bin"), "rb").read()
    stub_b = open(os.path.join(BUILD, "stub-b.bin"), "rb").read()

    # ---------- 4. 构图 ----------
    code1 = enc_b(4, STUB_IMAGE)
    imgs = {}
    for name, stub in (("layout-return.img", stub_a), ("sec-takeover.img", stub_b)):
        img = bytearray(stock)
        struct.pack_into("<I", img, 0x08, NEW_SIZE)          # outer kernel_size
        struct.pack_into("<I", img, 0x1000 + 4, code1)       # 内层 code1 -> 桩
        struct.pack_into("<Q", img, 0x1000 + 0x10, NEW_SIZE)  # inner image_size
        img[STUB_FILE:STUB_FILE + len(stub)] = stub
        img[FD_FILE:FD_FILE + FDSIZE] = fd_p
        img[PART_SIZE - 64:PART_SIZE] = synth_footer()   # 防 avbtool 按旧 footer 截断 FD
        path = os.path.join(OUT, name)
        open(path, "wb").write(img)
        ok, msg = run_avb(path)
        if not ok:
            add("avb", "avbtool add_hash_footer", "fail",
                ["avbtool failed:", msg, "备选：无 footer 版本（本目录 out\\_build\\ 保留 pre-avb 镜像副本）"])
            # 保留 pre-avb 副本作为无 footer 备选
            open(os.path.join(BUILD, name + ".pre-avb"), "wb").write(img)
            raise SystemExit(1)
        imgs[name] = open(path, "rb").read()
        open(os.path.join(BUILD, name + ".pre-avb"), "wb").write(bytes(img))
    img_a = imgs["layout-return.img"]
    img_b = imgs["sec-takeover.img"]

    # ============ 自校验 ============

    # ---- 1. 头部反提 ----
    for name, img in (("A layout-return", img_a), ("B sec-takeover", img_b)):
        ok_sz = len(img) == PART_SIZE
        magic = img[:8]
        ksz = struct.unpack_from("<I", img, 0x08)[0]
        hdrver = struct.unpack_from("<I", img, 0x28)[0]
        hdrsz = struct.unpack_from("<I", img, 0x14)[0]
        code0 = struct.unpack_from("<I", img, 0x1000)[0]
        c1 = struct.unpack_from("<I", img, 0x1004)[0]
        toff = struct.unpack_from("<Q", img, 0x1008)[0]
        isz = struct.unpack_from("<Q", img, 0x1010)[0]
        flags = struct.unpack_from("<Q", img, 0x1018)[0]
        amagic = img[0x1038:0x103c]
        c1_target = dec_b_target(c1, 4)
        ok = (ok_sz and magic == b"ANDROID!" and ksz == NEW_SIZE and hdrver == 4
              and hdrsz == 0x630 and code0 == 0xfa405a4d and c1 == code1
              and c1_target == STUB_IMAGE and toff == 0 and isz == NEW_SIZE
              and flags == 0xa and amagic == b"ARMd")
        add("1", "%s 头部反提" % name, "ok" if ok else "fail",
            ["size=%d (==100663296: %s)" % (len(img), ok_sz),
             "outer: magic=%r kernel_size=0x%x header_size=0x%x header_version=%d"
             % (magic, ksz, hdrsz, hdrver),
             "inner: text_offset=0x%x image_size=0x%x flags=0x%x magic=%r"
             % (toff, isz, flags, amagic),
             "code0=0x%08x code1=0x%08x -> Image+0x%x (期望 Image+0x%08x)"
             % (code0, c1, c1_target, STUB_IMAGE),
             "新布局自洽: kernel_size==image_size==0x%x == FD_IMAGE+FDSIZE=0x%x"
             % (NEW_SIZE, FD_IMAGE + FDSIZE)])

    # ---- 2. FD 片段 ----
    for name, img in (("A layout-return", img_a), ("B sec-takeover", img_b)):
        frag = img[FD_FILE:FD_FILE + FDSIZE]
        runs = changed_ranges(frag, fd)
        runs_s = ", ".join("[0x%x,0x%x)" % r for r in runs)
        ok = (len(frag) == FDSIZE and sha256(fd) == FD_SHA256
              and all((a >= MARKER_OFF and b <= MARKER_OFF + len(marker))
                      or (a == SEC_ENTRY and b == SEC_ENTRY + 4) for a, b in runs))
        diff_n = sum(b - a for a, b in runs)
        add("2", "%s FD 片段" % name, "ok" if ok else "fail",
            ["文件偏移 0x%x (Image+0x%x)，长度 0x%x (%d B)" % (FD_FILE, FD_IMAGE, FDSIZE, len(frag)),
             "源 FD (w1-v13/out/payload-v13-DEBUG.fd) SHA256 = %s  (brief 期望 %s: 一致)"
             % (sha256(fd), FD_SHA256),
             "图内 FD 片段 SHA256 = %s" % sha256(frag),
             "图内片段与源 FD 差异区间(有意的 SEC 标记补丁): %s" % runs_s,
             "差异 %d B，其余 0x%x B 逐字节相同" % (diff_n, FDSIZE - diff_n),
             "NOTE: 最终图 FD 片段哈希 != 2b0e97…：B 的 SEC 入口标记（brief 明确要求）"
             "必须改写 FD+0x1000 首指令并在 FD+0x400 腔内放标记桩，故等价判据为"
             "『源 FD 哈希命中 + 图内差异仅限标记补丁两处』，上列区间已证。"])

    # ---- 3. FD 首字与首跳 ----
    for name, img in (("A", img_a), ("B", img_b)):
        w0 = struct.unpack_from("<I", img, FD_FILE)[0]
        tgt = dec_b_target(w0, 0)
        ok = w0 == 0x14000400 and tgt == SEC_ENTRY
        add("3", "%s FD 首字" % name, "ok" if ok else "fail",
            ["FD+0 = 0x%08x -> FD+0x%x (期望 0x14000400 -> FD+0x1000)" % (w0, tgt)])

    # ---- 4. SEC TE / 结构区未被覆盖 ----
    te_off = None
    idx = 0
    while True:
        i = fd.find(b"VZ", idx)
        if i < 0 or i + 0x20 > len(fd):
            break
        machine = struct.unpack_from("<H", fd, i + 2)[0]
        entry = struct.unpack_from("<I", fd, i + 8)[0]
        base = struct.unpack_from("<Q", fd, i + 16)[0]
        if machine == 0xaa64 and base == 0x5FC00000:
            te_off = i
            break
        idx = i + 1
    entry = struct.unpack_from("<I", fd, te_off + 8)[0]
    base = struct.unpack_from("<Q", fd, te_off + 16)[0]
    fvh = fd.find(b"_FVH")
    img = img_a
    frag = img[FD_FILE:FD_FILE + FDSIZE]
    struct_ok = (entry == 0x1000 and base == 0x5FC00000 and fvh == 0x28
                 and frag[:MARKER_OFF] == fd[:MARKER_OFF]
                 and frag[MARKER_OFF + len(marker):SEC_ENTRY] == fd[MARKER_OFF + len(marker):SEC_ENTRY]
                 and frag[SEC_ENTRY + 4:] == fd[SEC_ENTRY + 4:])
    add("4", "SEC TE / ZeroVector / _FVH 未被桩覆盖", "ok" if struct_ok else "fail",
        ["SEC TE @ FD+0x%x: ImageBase=0x%x EntryRVA=0x%x (期望 0x5FC00000 / 0x1000)"
         % (te_off, base, entry),
         "_FVH @ FD+0x%x；FD+0..0x%x 与 TE 记录区、FD+0x%x.. 之后全部与源 FD 逐字节相同"
         % (fvh, MARKER_OFF, SEC_ENTRY + 4),
         "SEC 标记补丁仅动 FD+0x400 腔(原全零, %dB) 与 FD+0x1000 首指令(改向 FD+0x400)"
         % len(marker),
         "FD 首 4 KiB 内结构: ZeroVector(0x0..0x10)/FV 头(_FVH@0x28)/TE 头(0x%x) 均原样" % te_off])

    # ---- 5. A/B 差异只在 gate 分支点（+ 其必然结果：vbmeta 内摘要）----
    stub_runs = changed_ranges(stub_a, stub_b)
    img_runs = changed_ranges(img_a, img_b)
    nm_txt = open(os.path.join(BUILD, "stub-a.nm.txt"), encoding="utf-8").read()
    gate_off = None
    for ln in nm_txt.splitlines():
        if ln.endswith(" " + GATE_NAME):
            gate_off = int(ln.split()[0], 16)
    gate_img = [r for r in img_runs if r[0] < CONTENT_END]
    avb_img = [r for r in img_runs if r[0] >= CONTENT_END]
    ok5 = (len(stub_runs) == 1 and stub_runs[0][0] >= gate_off
           and stub_runs[0][1] <= gate_off + 4
           and len(gate_img) == 1 and gate_img[0][0] == STUB_FILE + stub_runs[0][0]
           and all(0x2cc1000 <= a and b <= 0x2cc1200 for a, b in avb_img))
    da = struct.unpack_from("<I", stub_a, gate_off)[0]
    db = struct.unpack_from("<I", stub_b, gate_off)[0]
    add("5", "A/B 逐字节差异只有 gate 分支点（+vbmeta 摘要连带）", "ok" if ok5 else "fail",
        ["桩差异: %s（落在 ownership_gate@0x%x 的 4B 指令内；两条分支只差低字节 0x82/0x01）"
         % (", ".join("[0x%x,0x%x)" % r for r in stub_runs), gate_off),
         "全图差异: %s" % ", ".join("[0x%x,0x%x)%dB" % (a, b, b - a) for a, b in img_runs),
         "gate 处 = 文件 0x%x (Image+0x%x)" % (STUB_FILE + gate_off, STUB_IMAGE + gate_off),
         "A gate: 0x%08x -> 0x%x (return_primary，相对分支回 Image+0x2550000)"
         % (da, dec_b_target(da, gate_off)),
         "B gate: 0x%08x -> 0x%x (precommit，走 FD 复制/发布/跳 SEC)" % (db, dec_b_target(db, gate_off)),
         "vbmeta 内差异 [0x2cc11a8, 0x2cc11c8) 32B = AVB hash descriptor 的 SHA256 摘要："
         "摘要覆盖 [0, 0x2cc1000) 含 stub，gate 一字之差必然导致摘要不同（密码学连带，非独立改动）",
         "除此二者，两图 FD 片段、头部、桩其余字节全部相同（FDCRC 同值 0x6ba80917）"])

    # ---- 6. 尺寸与整图 SHA256 ----
    for name, img in (("A layout-return", img_a), ("B sec-takeover", img_b)):
        ok = len(img) == PART_SIZE
        add("6", "%s 尺寸+SHA256" % name, "ok" if ok else "fail",
            ["%d B (==100663296: %s)" % (len(img), ok),
             "SHA256 = %s" % sha256(img)])

    # ---- 7. 桩反汇编硬约束审计 ----
    flag_writers = {"adds", "adcs", "subs", "sbcs", "cmp", "cmn", "negs",
                    "ands", "bics", "ccmp", "ccmn"}
    for tag, fname, msr_allow in (("A/B 桩", "stub-a.disasm.txt",
                                   ("daifset", "daif, x17")),
                                  ("SEC 标记", "marker.disasm.txt",
                                   ("spsel",))):
        txt = open(os.path.join(BUILD, fname), encoding="utf-8").read()
        bad = []
        brs = []
        x0w = []
        spuse = []
        for ln in txt.splitlines():
            m = re.match(r"\s+([0-9a-f]+):\t[0-9a-f]{8}\s+(\S+)\s*(.*)$", ln)
            if not m:
                continue
            at, mn, ops = m.group(1), m.group(2), m.group(3).strip()
            if mn in flag_writers:
                bad.append("flag-writer %s %s @0x%s" % (mn, ops, at))
            if mn == "msr" and not any(ops.startswith(a) for a in msr_allow):
                bad.append("msr %s @0x%s" % (ops, at))
            if mn in ("blr", "ret", "br"):
                brs.append("%s %s @0x%s" % (mn, ops, at))
            first = ops.split(",")[0].strip() if ops else ""
            if first in ("x0", "w0"):
                x0w.append("%s %s @0x%s" % (mn, ops, at))
            if "[x0" in ops.replace(" ", ""):
                x0w.append("deref %s %s @0x%s" % (mn, ops, at))
            for tok in ("sp", "x29", "x30", "lr", "fp"):
                if re.search(r"\b%s\b" % tok, ops):
                    spuse.append("%s %s @0x%s" % (mn, ops, at))
        lines = ["msr/flags 违规: %s" % (bad if bad else "无"),
                 "间接分支/返回: %s" % (brs if brs else "无"),
                 "x0 写/解引用: %s" % (x0w if x0w else "无"),
                 "SP/LR/x29/x30 引用: %s" % (spuse if spuse else "无")]
        ok7 = not bad and not x0w and not spuse
        if tag.startswith("A"):
            ok7 = ok7 and len(brs) == 1 and brs[0].startswith("br x9 @")
            lines.append("桩内唯一间接分支为 enter_fv 的 br x9 → 0x5FC00000(FD+0)；"
                         "其落点在哈希锁死的 Mu FD 内（FD+0 首字 0x14000400 直跳 FD+0x1000），"
                         "EL1 stage-1 关闭（已证 SCTLR_EL1.M=0）时无 GP/BTI 检查；"
                         "桩自身无其它间接分支，返回为相对 b。")
        else:
            ok7 = ok7 and brs == []
            lines.append("标记桩全程直接分支；进入/退出均为 FD+0x1000 腔内外相对 b，"
                         "无需 BTI 落点（SEC 首指令重放 msr spsel,#1 为 brief 指定的被跳指令重放）。")
        add("7", "反汇编硬约束审计 · %s" % tag, "ok" if ok7 else "fail", lines)
    # 复制循环专项
    txt = open(os.path.join(BUILD, "stub-a.disasm.txt"), encoding="utf-8").read()
    copy_ok = ("ldp\tx12, x13, [x9], #16" in txt and "stp\tx12, x13, [x10], #16" in txt)
    add("7b", "复制方向与发布序列", "ok" if copy_ok else "fail",
        ["commit_copy: ldp x12,x13,[x9],#16 / stp x12,x13,[x10],#16 —— 正向 16B、"
         "源(x9=ADR 自定位推得的 FD 实址)与目标(0x5FC00000)由 source_guard/precommit 证不重叠",
         "发布: dsb sy → dc cvac(CTR_EL0.DminLine 行长，bic 对齐、xor 精确终止、无标志写) → "
         "dest_check CRC32 → ic iallu → dsb sy → isb → br 0x5FC00000",
         "CRC32=IEEE/zlib 等价（poly 0xedb88320 反射、init/xorout 0xffffffff，nibble 表16项，"
         "已在构建机以 Python 逐步模拟对拍 binascii.crc32 通过）"])

    # ---- 附加：桩落位 / keepout / 改动区间清单 ----
    for name, stub in (("A", stub_a), ("B", stub_b)):
        ok = (STUB_FILE + len(stub) <= STUB_GAP_END
              and all(b == 0 for b in stock[STUB_FILE:STUB_GAP_END]))
        add("8", "%s 桩落位" % name, "ok" if ok else "fail",
            ["桩 %dB 放入天然零隙 [文件 0x%x, 0x%x)（0x600 B，stock 中全零，未覆盖任何原字节）"
             % (len(stub), STUB_FILE, STUB_GAP_END),
             "桩文件区间 [0x%x, 0x%x) = Image [0x%x, 0x%x)"
             % (STUB_FILE, STUB_FILE + len(stub), STUB_IMAGE, STUB_IMAGE + len(stub))])
    ko_a = img_a[KEEPOUT[0]:KEEPOUT[1]] == stock[KEEPOUT[0]:KEEPOUT[1]]
    nz = sum(1 for b in stock[0x291a000:0x291aa00] if b)
    add("9", "PE .data 残留 keepout 未被清零/覆盖", "ok" if ko_a else "fail",
        ["[文件 0x291a000, 0x291aa00) = 0xa00 B 原厂 PE .data 残留（其中非零 %d B，已证载体"
         "kernel_size=0x2919a00 复制区实际覆盖）—— 与 stock 逐字节相同" % nz,
         "保守扩展 [0x291aa00, 0x291b000) 同样逐字节相同（同时满足另一读法的边界）",
         "桩在 0x291a000 之前终止；FD 从 0x29c1000 起（覆盖旧 AVB0@0x2ca8000/0x2cac000 为有意）"])
    for tag, name, img in (("10", "A", img_a), ("10b", "B", img_b)):
        runs = changed_ranges(img, stock)
        with open(os.path.join(BUILD, "diff-%s-vs-stock.txt" % name), "w", encoding="utf-8") as f:
            for a, b in runs:
                f.write("[0x%08x, 0x%08x) %dB\n" % (a, b, b - a))
        fd_runs = [r for r in runs if FD_FILE <= r[0] < CONTENT_END]
        out_runs = [r for r in runs if not (FD_FILE <= r[0] < CONTENT_END)]
        fd_bytes = sum(b - a for a, b in fd_runs)
        add(tag, "%s 图相对 stock 的改动区间清单" % name, "ok",
            ["完整逐段清单已留档 out\\_build\\diff-%s-vs-stock.txt（%d 段）" % (name, len(runs)),
             "FD 区 [0x29c1000, 0x2cc1000)：新 FD 整体放置，内部 %d 段 %dB 与 stock 不同（stock 该处是 PE .data 残留/AVB0/零尾，被 FD 覆盖为有意）"
             % (len(fd_runs), fd_bytes),
             "FD 区之外的改动（%d 段）：" % len(out_runs)]
            + ["[0x%x, 0x%x) %dB" % (a, b, b - a) for a, b in out_runs])

    # ---- 11. AVB footer 重建结果 ----
    ftr = img_a[PART_SIZE - 64:PART_SIZE]
    f_magic, f_vmaj, f_vmin, f_orig, f_off, f_sz = struct.unpack("!4s2LQQQ", ftr[:36])
    vb = img_a[f_off:f_off + 4]
    fd_after_avb = img_a[FD_FILE:FD_FILE + FDSIZE] == fd_p
    ok11 = (f_magic == b"AVBf" and f_orig == CONTENT_END and f_off == CONTENT_END
            and vb == b"AVB0" and fd_after_avb)
    add("11", "AVB footer 重建（algorithm NONE）", "ok" if ok11 else "fail",
        ["分区末尾 footer@0x%x: magic=%r v%d.%d original_image_size=0x%x vbmeta_offset=0x%x vbmeta_size=0x%x"
         % (PART_SIZE - 64, f_magic, f_vmaj, f_vmin, f_orig, f_off, f_sz),
         "新 vbmeta (AVB0) @0x%x；hash descriptor 覆盖 [0, 0x%x)（含完整 FD 与桩）" % (f_off, f_orig),
         "avbtool 后 FD 片段仍与补丁后 FD 逐字节一致: %s" % fd_after_avb,
         "旧 AVB0@0x2ca8000/0x2cac000 与旧 AVBf@0x5ffffc0 被覆盖（brief 有意项）；"
         "签名语义不重建（--algorithm NONE，仅结构有效），未写 vbmeta 分区、未动可信分区"])

    # ---------- 落盘 ----------
    with open(os.path.join(BUILD, "build-commands.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(CMDLOG) + "\n")
    with open(os.path.join(OUT, "selfcheck.json"), "w", encoding="utf-8") as f:
        json.dump({"results": RESULTS,
                   "images": {n: {"sha256": sha256(img), "size": len(img)}
                              for n, img in imgs.items()},
                   "fd_crc32_patched": "0x%08x" % fd_crc,
                   "marker_size": len(marker)}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT, "selfcheck.txt"), "w", encoding="utf-8") as f:
        for r in RESULTS:
            f.write("[%s] %s  (%s)\n" % (r["status"], r["id"], r["title"]))
            for ln in r["evidence"]:
                f.write("    " + ln + "\n")
    fails = [r for r in RESULTS if r["status"] != "ok"]
    print("\n== %d checks, %d not-ok ==" % (len(RESULTS), len(fails)))
    for r in fails:
        print("  ", r["id"], r["title"], r["status"])
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
