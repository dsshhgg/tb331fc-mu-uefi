/* DESIGN PROTOTYPE ONLY. No Android image is built by this directory.
 * Uses only x9..x17, stores/cleans only the proven splash VA extent.
 * No flags, SP or LR writes. Existing system reads: DAIF, CNTFRQ, CNTPCT.
 * Record: sync8 + ID2 + length6 + payload64 + checksum8 + footer8 = 96 chips.
 * Chip = 8 KiB, record = 768 KiB, fill = twenty records = exactly 15 MiB.
 * Round robin Image, original x0, selected SP, original x30; five copies each.
 */
.arch armv8-a
.text
.ifndef CONTROL
.set CONTROL, 0
.endif
.global _start, address_gate, sample_image, sample_x0, sample_sp, emit_chip
.global frame_complete, return_primary, stub_end
.macro SEND color
    movz w13, #(\color >> 16), lsl #16
    movk w13, #(\color & 0xffff)
    orr x13, x13, x13, lsl #32
    adr x16, .Lsent\@
    b .Lemit
.Lsent\@:
    hint #36                     /* BTI j landing for BR x16 */
.endm
.macro SEND_CURRENT
    orr x13, x13, x13, lsl #32
    adr x16, .Lsent\@
    b .Lemit
.Lsent\@:
    hint #36                     /* BTI j landing for BR x16 */
.endm
.macro PUBLISH
    dsb sy
    movz x14, #0x5c00, lsl #16
    movz x13, #0x5cf0, lsl #16
.Lclean\@:
    dc civac, x14
    add x14, x14, #64
    eor x15, x14, x13
    cbnz x15, .Lclean\@
    dsb sy
.endm
.macro HOLD secs
    mrs x10, cntfrq_el0
    cbz w10, .Ldone\@
.if \secs == 3
    add x10, x10, x10, lsl #1
.endif
    mrs x11, cntpct_el0
    movz x15, #0x4000, lsl #16
.Lpoll\@:
    mrs x13, cntpct_el0
    sub x12, x13, x11
    sub x12, x12, x10
    tbz x12, #63, .Ldone\@
    sub x15, x15, #1
    cbnz x15, .Lpoll\@
.Ldone\@:
.endm
_start:
.Lstart:
    mrs x17, daif
    msr daifset, #15
    isb
    movz w13, #0xffff, lsl #16
    movk w13, #0x00ff
    orr x13, x13, x13, lsl #32
    movz x14, #0x5c00, lsl #16
    movz x15, #15, lsl #16
.La:
    stp x13, x13, [x14], #16
    sub x15, x15, #1
    cbnz x15, .La
    movn x13, #0
    movz x14, #0x5c00, lsl #16
    movz x15, #0x1000
.Lwhite:
    stp x13, x13, [x14], #16
    sub x15, x15, #1
    cbnz x15, .Lwhite
    PUBLISH
    HOLD 1
address_gate:
.if CONTROL
    b .Lframe_done
.else
    b .Lrecords_start
.endif
.Lrecords_start:
    movz x14, #0x5c00, lsl #16
    movz x11, #0
.Lrecord:
    /* Record ordinal 0..19, id=ordinal&3, without condition flag writes. */
    and x12, x11, #3
    cbz x12, .Limage
    sub x12, x12, #1
    cbz x12, .Lx0
    sub x12, x12, #1
    cbz x12, .Lsp
    mov x9, x30
    b .Lsampled
sample_sp:
.Lsp:
    add x9, sp, #0
    b .Lsampled
sample_x0:
.Lx0:
    mov x9, x0
    b .Lsampled
sample_image:
.Limage:
    adr x9, .Lstart
    movz x10, #0x8a00
    movk x10, #0x291, lsl #16
    sub x9, x9, x10             /* actual Image VA, no memory reference */
.Lsampled:
    /* XOR of eight original bytes, no destructive shift of captured value. */
    eor x10, x9, x9, lsr #32
    eor x10, x10, x10, lsr #16
    eor x10, x10, x10, lsr #8
    and x10, x10, #255
    SEND 0xffff8000
    SEND 0xffff8000
    SEND 0xffff8000
    SEND 0xffffffff
    SEND 0xff000000
    SEND 0xff00ff00
    SEND 0xffff00ff
    SEND 0xff000000
    /* ID 0=black(Image), 1=white(x0), 2=magenta(SP), 3=green(x30). */
    and x13, x11, #3
    adr x16, .Lid_ready
    b .Lpalette
.Lid_ready:
    hint #36
    SEND_CURRENT
    SEND 0xff808080
    /* 32 payload symbols, base4 length = 2,0,0. */
    SEND 0xffff00ff
    SEND 0xff808080
    SEND 0xff000000
    SEND 0xff808080
    SEND 0xff000000
    SEND 0xff808080
    movz x12, #32
.Lpayload:
    ror x9, x9, #62            /* rotate next two MSBs to low bits */
    and x13, x9, #3
    adr x16, .Lpalette_return
    b .Lpalette
.Lpalette_return:
    hint #36
    SEND_CURRENT
    SEND 0xff808080
    sub x12, x12, #1
    cbnz x12, .Lpayload
    /* Checksum occupies the most significant eight bits while serialized. */
    lsl x9, x10, #56
    movz x12, #4
.Lcheck:
    ror x9, x9, #62
    and x13, x9, #3
    adr x16, .Lcheck_palette_return
    b .Lpalette
.Lcheck_palette_return:
    hint #36
    SEND_CURRENT
    SEND 0xff808080
    sub x12, x12, #1
    cbnz x12, .Lcheck
    SEND 0xff808080
    SEND 0xff808080
    SEND 0xff808080
    SEND 0xff808080
    SEND 0xffffffff
    SEND 0xff808080
    SEND 0xff000000
    SEND 0xff808080
    add x11, x11, #1
    sub x12, x11, #20
    cbnz x12, .Lrecord
frame_complete:
.Lframe_done:
    PUBLISH
    HOLD 3
return_primary:
    msr daif, x17
    isb
    b .Lstart - (0x2918a00 - 0x2550000)
/* Off the normal fall-through path. All branches into these routines have
 * register-held local continuation PCs; never use BL/RET or a stack. */
emit_chip:
.Lemit:
    movz x15, #0x200
.Lfill:
    stp x13, x13, [x14], #16
    sub x15, x15, #1
    cbnz x15, .Lfill
    br x16
.Lpalette:
    /* Pure immediate palette; no table load, no address dereference. */
    cbz x13, .Lblack
    sub x13, x13, #1
    cbz x13, .Lwhite_digit
    sub x13, x13, #1
    cbz x13, .Lmagenta
    movz w13, #0xff00, lsl #16
    movk w13, #0xff00
    br x16
.Lblack:
    movz w13, #0xff00, lsl #16
    br x16
.Lwhite_digit:
    movn w13, #0
    br x16
.Lmagenta:
    movz w13, #0xffff, lsl #16
    movk w13, #0x00ff
    br x16
stub_end:
