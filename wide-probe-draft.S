/* 120 chips of 128 KiB = 15 MiB. Four identical 30-chip records.
 * Only x9..x17 are scratch. No x0 dereference, no FD, no stack. */
.arch armv8-a
.text
.macro paint col
 movz w13,#(\col >> 16),lsl #16
 movk w13,#(\col & 0xffff)
 orr x13,x13,x13,lsl #32
 adr x16, .Lnext\@
 b .Lemit
.Lnext\@:
 bti j
.endm
.global _start, record, digits, emit, publish, return_primary
_start:
_start_local:
 mrs x17,daif
 msr daifset,#15
 isb
 adr x9,_start_local
 movz x10,#0x8a00
 movk x10,#0x291,lsl #16
 /* ADR above uses section origin, including entry prologue. */
 sub x9,x9,x10
 orr x10,x9,x0
 lsr x10,x10,#32
 cbnz x10,.Lreturn
 sub x9,x0,x9
 lsr x10,x9,#32
 cbnz x10,.Lreturn
 cbz x9,.Lreturn
 movz x14,#0x5c00,lsl #16
 mov w11,#4
record:
.Lrecord:
 paint 0xffff8000
 paint 0xffff8000
 paint 0xffffffff
 paint 0xff000000
 paint 0xff00ff00
 paint 0xffff00ff
 mov w12,#20
 eor w10,w9,w9,lsr #16
 eor w10,w10,w10,lsr #8
 and w10,w10,#255
 orr x15,x10,x9,lsl #8
 lsl x15,x15,#24
digits:
.Ldigits:
 ror x15,x15,#62
 and w13,w15,#3
 cbz w13,.Lblack
 sub w13,w13,#1
 cbz w13,.Lwhite
 sub w13,w13,#1
 cbz w13,.Lmagenta
 mov w13,#0xff00ff00
 b .Lcolor
.Lblack:
 mov w13,#0xff000000
 b .Lcolor
.Lwhite:
 mov w13,#0xffffffff
 b .Lcolor
.Lmagenta:
 mov w13,#0xffff00ff
.Lcolor:
 orr x13,x13,x13,lsl #32
 adr x16,.Ldigit_done
 b .Lemit
.Ldigit_done:
 bti j
 sub w12,w12,#1
 cbnz w12,.Ldigits
 paint 0xff808080
 paint 0xff000000
 paint 0xffffffff
 paint 0xff808080
 sub w11,w11,#1
 cbnz w11,.Lrecord
publish:
 dsb sy
 movz x14,#0x5c00,lsl #16
 movz x13,#0x5cf0,lsl #16
.Lclean:
 dc civac,x14
 add x14,x14,#64
 eor x15,x14,x13
 cbnz x15,.Lclean
 dsb sy
 mrs x10,cntfrq_el0
 cbz w10,.Lreturn
 lsl x10,x10,#2
 mrs x11,cntpct_el0
 movz x15,#0x4000,lsl #16
.Lpoll:
 mrs x13,cntpct_el0
 sub x12,x13,x11
 sub x12,x12,x10
 tbz x12,#55,.Lreturn
 sub x15,x15,#1
 cbnz x15,.Lpoll
return_primary:
.Lreturn:
 msr daif,x17
 isb
 b _start_local-(0x2918a00-0x2550000)
emit:
.Lemit:
 movz x10,#0x2000
.Lfill:
 stp x13,x13,[x14],#16
 sub x10,x10,#1
 cbnz x10,.Lfill
 br x16
