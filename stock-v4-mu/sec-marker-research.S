/* FD+0x400: verified zero fill after all SEC TE section records and before
 * the first raw section. The patched TE entry at FD+0x1000 branches here
 * after FV+0's original branch. Replay SPSel, paint wide white/black stripes,
 * then resume at the original ISB at FD+0x1004. No x0/SP/LR accesses.
 * The cavity need only be executable in the guarded EL1 M=0 handoff regime;
 * TE loaders that map only sections are not a supported entry path. */
.arch armv8-a
.text
.global _marker, sec_reattach
_marker:
.Lmarker:
    msr spsel,#1                  /* original SEC instruction */
    isb
    movz x13,#0x5c00,lsl #16
    movz x16,#0x5cf0,lsl #16
    movn x12,#0
    movz x14,#0xff00,lsl #16
    orr x14,x14,x14,lsl #32
.Lperiod:
    movz x11,#0x4000
.Lwhite:
    stp x12,x12,[x13],#16
    sub x11,x11,#1
    cbnz x11,.Lwhite
    movz x11,#0x4000
.Lblack:
    stp x14,x14,[x13],#16
    sub x11,x11,#1
    cbnz x11,.Lblack
    eor x11,x13,x16
    cbnz x11,.Lperiod
    dsb sy
    movz x13,#0x5c00,lsl #16
.Lclean:
    dc civac,x13
    add x13,x13,#64
    eor x11,x13,x16
    cbnz x11,.Lclean
    dsb sy
    mrs x10,cntfrq_el0
    cbz w10,.Lresume
    mrs x11,cntpct_el0
    movz x15,#0x4000,lsl #16
.Lhold:
    mrs x12,cntpct_el0
    sub x13,x12,x11
    sub x13,x13,x10
    tbz x13,#55,.Lresume           /* modulo minimum 56-bit counter */
    sub x15,x15,#1
    cbnz x15,.Lhold
.Lresume:
sec_reattach:
    b .Lmarker + (0x1004-0x400)
