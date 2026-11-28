/* TB331FC stock v4, Image+0x2918a00. Scratch x9..x16, x17 owns DAIF.
 * No flags writes, stack access, or calls; x0 stays unmodified and undereferenced. */
.arch armv8-a
.text
.ifndef TAKEOVER
.set TAKEOVER,0
.endif
.ifndef FDCRC
.error "FDCRC required"
.endif
.equ FDSIZE, 0x300000
.equ STUB_OFFSET, 0x2918a00
.equ FD_OFFSET, 0x29c0000
.equ DEST_HI, 0x5fc0

.macro HOLD seconds=1
    mrs x10,cntfrq_el0
    cbz w10,.Lholdend\@
.if \seconds == 2
    lsl x10,x10,#1
.endif
    mrs x11,cntpct_el0
    movz x15,#0x4000,lsl #16
.Lhold\@:
    mrs x12,cntpct_el0
    sub x13,x12,x11
    sub x13,x13,x10
    tbz x13,#55,.Lholdend\@  /* compare modulo minimum 56-bit counter */
    sub x15,x15,#1
    cbnz x15,.Lhold\@
.Lholdend\@:
.endm

.macro PAINT rgb, white=0
    movz w12,#((\rgb>>16)&65535),lsl #16
    movk w12,#(\rgb&65535)
    orr x12,x12,x12,lsl #32
    movz x13,#0x5c00,lsl #16
    movz x11,#15,lsl #16
.Lpaint\@:
    stp x12,x12,[x13],#16
    sub x11,x11,#1
    cbnz x11,.Lpaint\@
.if \white
    movn x12,#0
    movz x13,#0x5c00,lsl #16
    movz x11,#0x1000
.Lwhite\@:
    stp x12,x12,[x13],#16
    sub x11,x11,#1
    cbnz x11,.Lwhite\@
.endif
    dsb sy
    movz x13,#0x5c00,lsl #16
    movz x12,#0x5cf0,lsl #16
.Lclean\@:
    dc civac,x13
    add x13,x13,#64
    eor x11,x13,x12
    cbnz x11,.Lclean\@
    dsb sy
.endm

.macro SOURCE
    adr x9,.Lstart
    movz x10,#((FD_OFFSET-STUB_OFFSET)&65535)
    movk x10,#((FD_OFFSET-STUB_OFFSET)>>16),lsl #16
    add x9,x9,x10
.endm

/* Table-based IEEE CRC32, nibble table (16 entries) to fit the proven
 * zero-gap at Image+0x2918a00 without touching the PE .data remnants.
 * Identical polynomial/init/xorout as zlib: poly 0xedb88320 reflected,
 * init 0xffffffff, xorout 0xffffffff. No FEAT_CRC32 dependency. Chunked
 * to check a one-second counter deadline every 16 KiB; 192 chunks also
 * bound work when a counter stalls. Zero CNTFRQ fails closed. As with
 * HOLD, traps/aborts and memory/DSB stalls are not recovered. x9
 * initially points to the FD. Registers x9..x16 only. */
.macro CHECK fail
    mrs x15,cntfrq_el0
    cbz w15,\fail
    mrs x16,cntpct_el0
    add x15,x16,x15
    adr x12,.Lcrc_table
    movz x10,#(FDSIZE/0x4000)
    movn w11,#0
.Lchunk\@:
    movz x14,#0x4000
.Lbyte\@:
    ldrb w13,[x9],#1
    eor w13,w13,w11
    and w16,w13,#0xf
    ldr w16,[x12,w16,uxtw #2]
    lsr w13,w13,#4
    lsr w11,w11,#4
    eor w11,w11,w16
    eor w13,w13,w16
    and w13,w13,#0xf
    ldr w13,[x12,w13,uxtw #2]
    lsr w11,w11,#4
    eor w11,w11,w13
    sub x14,x14,#1
    cbnz x14,.Lbyte\@
    mrs x16,cntpct_el0
    sub x16,x16,x15
    tbz x16,#55,\fail
    sub x10,x10,#1
    cbnz x10,.Lchunk\@
    mvn w11,w11
    movz w12,#(FDCRC&65535)
    movk w12,#((FDCRC>>16)&65535),lsl #16
    eor w11,w11,w12
    cbnz w11,\fail
.endm

.global _start,source_guard,source_check,source_pass,ownership_gate,precommit,commit_copy,dest_check,enter_fv,dest_hold,return_primary,crc_table,stub_end
_start:
.Lstart:
    mrs x17,daif
    msr daifset,#15
    isb
source_guard:
    SOURCE
    /* Require the stock-shaped 32-bit, 4 KiB-aligned source and x0.
     * The ADR anchor must not wrap during SOURCE; x9 >= FD offset ensures
     * it was also derived from a nonnegative Image base. The 32-bit bound
     * before length addition and retained subtraction operands <2^63 make
     * the sign test an exact ordering comparison, not a wrap heuristic. */
    lsr x13,x9,#32
    cbnz x13,.Lprecommit_fail
    movz x12,#(FD_OFFSET>>16),lsl #16
    sub x13,x9,x12
    tbnz x13,#63,.Lprecommit_fail
    lsr x13,x0,#32
    cbnz x13,.Lprecommit_fail
    orr x13,x0,x9
    and x13,x13,#0xfff
    cbnz x13,.Lprecommit_fail
    movz x11,#(FDSIZE>>16),lsl #16
    add x12,x9,x11
    lsr x13,x12,#32
    cbnz x13,.Lprecommit_fail
    sub x13,x0,x12
    tbnz x13,#63,.Lprecommit_fail
source_check:
    CHECK .Lsource_fail
source_pass:
    PAINT 0xff00ff00
    HOLD
ownership_gate:
.if TAKEOVER
    b .Lcommit
.else
    b .Lreturn
.endif
precommit:
.Lcommit:
    /* EL1, stage-1 off and C off, as in the proven stock main. x0 below
     * target and source end <= x0 from source_guard: source and destination
     * are disjoint. These are rejection checks, not ownership/permission. */
    mrs x9,CurrentEL
    eor x9,x9,#4
    cbnz x9,.Lprecommit_fail
    mrs x9,sctlr_el1
    tbnz x9,#0,.Lprecommit_fail
    tbnz x9,#2,.Lprecommit_fail
    movz x13,#DEST_HI,lsl #16
    sub x13,x0,x13
    tbz x13,#63,.Lprecommit_fail
    SOURCE
    movz x10,#DEST_HI,lsl #16
    movz x11,#(FDSIZE>>16),lsl #16
commit_copy:
.Lcopy:
    ldp x12,x13,[x9],#16
    stp x12,x13,[x10],#16       /* first destructive store: ownership commit */
    sub x11,x11,#16
    cbnz x11,.Lcopy
    dsb sy
    /* Publish clean: dc cvac at the CTR_EL0 DminLine stride, matching the
     * Mu BootShim semantics. No flag writes: both bounds are bic-aligned
     * and the loop terminates on an exact xor match. */
    mrs x9,ctr_el0
    ubfx x9,x9,#16,#4
    movz x10,#4
    lsl x9,x10,x9
    sub x10,x9,#1
    movz x11,#DEST_HI,lsl #16
    bic x11,x11,x10
    movz x12,#(DEST_HI+(FDSIZE>>16)),lsl #16
    add x12,x12,x10
    bic x12,x12,x10
.Lfdclean:
    dc cvac,x11
    add x11,x11,x9
    eor x13,x11,x12
    cbnz x13,.Lfdclean
    dsb sy
dest_check:
    movz x9,#DEST_HI,lsl #16
    CHECK .Ldest_fail
    ic iallu
    dsb sy
    isb
enter_fv:
    /* Retain exact FV+0 and its direct B to SEC. With EL1 stage-1 off
     * there is no stage-1 GP/BTI check (no landing pad at FV+0). This
     * says nothing about stage-2/firewall execute permission or traps. */
    movz x9,#DEST_HI,lsl #16
    br x9
.Ldest_fail:
dest_hold:
    /* Copy committed. Do not use the old exception vectors, old Linux
     * return path, or more data accesses. WFE may wake; branch stays local.
     * No software exit: the owner must reset/recover if this path is taken. */
    wfe
    b .Ldest_fail
.Lprecommit_fail:
    PAINT 0xffff8000
    HOLD
    b .Lreturn
.Lsource_fail:
    PAINT 0xffff0000
    HOLD
    b .Lreturn
.Lreturn:
return_primary:
    msr daif,x17
    isb
    b .Lstart-(STUB_OFFSET-0x2550000)

.balign 4
crc_table:
.Lcrc_table:
.set crc_n,0
.rept 16
    .set crc_v,crc_n
    .rept 4
        .set crc_v,((crc_v>>1)^((crc_v&1)*0xedb88320))
    .endr
    .word crc_v
    .set crc_n,crc_n+1
.endr
stub_end:
