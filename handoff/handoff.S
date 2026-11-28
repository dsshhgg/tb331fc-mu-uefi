/* TB331FC stock v4 Image, kernel-relative +0x2918a00. No stack, LR, flag
 * writes, or privileged register writes except DAIF blanking/restoration.
 * x9..x16 scratch, x17 owns the incoming DAIF for the whole probe.
 * The entry code0 (CCMP/MZ) has already executed. Do NOT replay it.
 */
.arch armv8-a
.text
.ifndef CONTROL
.set CONTROL, 0
.endif

/* Converts 32-bit pixel in the zero-extended X register to two pixels. */
.macro DOUBLE_PIXEL r
    orr \r, \r, \r, lsl #32
.endm

/* Paint exactly a quarter of a 1 MiB period. Push only forward. */
.macro SEGMENT r
    movz x15, #0x4000
.Lseg\@:
    stp  \r, \r, [x14], #16
    sub  x15, x15, #1
    cbnz x15, .Lseg\@
.endm

/* Historical splash extent and 64-byte PoC clean step (no new CTR read).
 * Restore no display bytes; Recovery/kernel owns subsequent display init. */
.macro PUBLISH
    dsb  sy
    movz x14, #0x5c00, lsl #16
    movz x13, #0x5cf0, lsl #16
.Lclean\@:
    dc   civac, x14
    add  x14, x14, #64
    eor  x16, x14, x13
    cbnz x16, .Lclean\@
    dsb  sy
.endm

/* Independent 2^30 poll budget per invocation, exact target 2*CNTFRQ.
 * Zero frequency skips. Counter stalls/wrap anomaly must not loop forever;
 * synchronous traps are NOT recovered. No NZCV writes. */
.macro HOLD
    mrs  x10, cntfrq_el0
    cbz  w10, .Lhold_done\@
    lsl  x10, x10, #1
    mrs  x11, cntpct_el0
    movz x15, #0x4000, lsl #16
.Lpoll\@:
    mrs  x13, cntpct_el0
    sub  x14, x13, x11
    sub  x14, x14, x10
    tbz  x14, #63, .Lhold_done\@
    sub  x15, x15, #1
    cbnz x15, .Lpoll\@
.Lhold_done\@:
.endm

.global _start, marker_a, hold_first, gate, dispatch, handoff_body
.global read_el1, read_el2, read_el3, read_unknown, palette_done, paint_b
.global hold_second, return_primary, stub_end
_start:
.Lstart:
    mrs  x17, daif
    msr  daifset, #0xf
    isb
marker_a:
    /* Same final frame as successful f9146ff3: 15 MiB magenta, first 64 KiB white. */
    movz w12, #0xffff, lsl #16
    movk w12, #0x00ff
    DOUBLE_PIXEL x12
    movz x14, #0x5c00, lsl #16
    movz x11, #0xf, lsl #16
.Lpaint_a:
    stp  x12, x12, [x14], #16
    sub  x11, x11, #1
    cbnz x11, .Lpaint_a
    movn x12, #0
    movz x14, #0x5c00, lsl #16
    movz x11, #0x1000
.Lwhite_a:
    stp  x12, x12, [x14], #16
    sub  x11, x11, #1
    cbnz x11, .Lwhite_a
    PUBLISH
hold_first:
    HOLD

/* Unique build delta. Use local aliases for GAS (no relocations). */
gate:
.if CONTROL
    b    .Lhold_second
.else
    b    .Ldispatch
.endif
dispatch:
.Ldispatch:
    adr  x9, .Lhandoff_body
    br   x9

handoff_body:
.Lhandoff_body:
    hint #36                        /* BTI j on BTI CPUs; HINT otherwise */
    mrs  x10, CurrentEL             /* no B value is calculated in A */
    lsr  x9, x10, #2
    eor  x9, x9, #1
    cbz  x9, .Lread_el1
    eor  x9, x9, #3
    cbz  x9, .Lread_el2
    eor  x9, x9, #1
    cbnz x9, .Lread_unknown
read_el3:
    mrs  x10, sctlr_el3
    movz w11, #0xff00, lsl #16
    movk w11, #0xffff               /* 0xff00ffff: cyan or yellow */
    b    .Lknown
read_el2:
.Lread_el2:
    mrs  x10, sctlr_el2
    movn w11, #0                    /* 0xffffffff: white */
    b    .Lknown
read_el1:
.Lread_el1:
    mrs  x10, sctlr_el1
    movz w11, #0xff00, lsl #16
    movk w11, #0xff00               /* 0xff00ff00: green */
.Lknown:
    movz w12, #0xff40, lsl #16
    movk w12, #0x4040               /* 0xff404040: M/C off */
    mov  w13, w12
    tbz  x10, #0, .Lread_c
    movz w12, #0xffff, lsl #16
    movk w12, #0x00ff               /* 0xffff00ff: M on */
.Lread_c:
    tbz  x10, #2, .Lpalette_done
    movz w13, #0xffff, lsl #16
    movk w13, #0x8000               /* 0xffff8000: C on, orange or sky blue */
    b    .Lpalette_done
read_unknown:
.Lread_unknown:
    /* CurrentEL outside 1..3: don't speculatively select any SCTLR. */
    movz w11, #0xffff, lsl #16      /* 0xffff0000: red or blue */
    movz w12, #0xff80, lsl #16
    movk w12, #0x8080
    mov  w13, w12                    /* 0xff808080: bit values unknown */
palette_done:
.Lpalette_done:
    DOUBLE_PIXEL x11
    DOUBLE_PIXEL x12
    DOUBLE_PIXEL x13
    movz x10, #0xff00, lsl #16
    DOUBLE_PIXEL x10                /* 0xff000000: black separator */
    movz x14, #0x5c00, lsl #16
    movz x16, #0x5cf0, lsl #16
paint_b:
.Lperiod:
    SEGMENT x11                     /* +0x00000 EL */
    SEGMENT x12                     /* +0x40000 SCTLR.M */
    SEGMENT x10                     /* +0x80000 black separator */
    SEGMENT x13                     /* +0xc0000 SCTLR.C */
    eor  x15, x14, x16
    cbnz x15, .Lperiod
    PUBLISH
    b    .Lhold_second

hold_second:
.Lhold_second:
    HOLD
return_primary:
    msr  daif, x17
    isb
    b    .Lstart - (0x2918a00 - 0x2550000)
stub_end:
