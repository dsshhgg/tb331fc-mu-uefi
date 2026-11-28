/* This file was extracted and transformed for publication, but never
 * assembled, packaged, compared with an image, or independently reviewed.
 * Research source only. A successful build would still not authorize flashing.
 * Source read-only FD, check CRC, paint status and return. No copy/SEC path. */
.arch armv8-a
.text
.ifndef FDCRC
.error "FDCRC required"
.endif
.equ FDSIZE,0x300000
.equ STUB_OFFSET,0x2918a00
.equ FD_OFFSET,0x29c0000

.macro HOLD
 mrs x10,cntfrq_el0
 cbz w10,.Lholdend\@
 mrs x11,cntpct_el0
 movz x15,#0x4000,lsl #16
.Lhold\@:
 mrs x12,cntpct_el0
 sub x13,x12,x11
 sub x13,x13,x10
 tbz x13,#55,.Lholdend\@
 sub x15,x15,#1
 cbnz x15,.Lhold\@
.Lholdend\@:
.endm

.macro PAINT rgb
 movz w12,#((\rgb>>16)&65535),lsl #16
 movk w12,#(\rgb&65535)
 orr x12,x12,x12,lsl #32
 movz x13,#0x5c00,lsl #16
 movz x11,#15,lsl #16
.Lpaint\@:
 stp x12,x12,[x13],#16
 sub x11,x11,#1
 cbnz x11,.Lpaint\@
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

/* IEEE CRC-32, nibble table. Fails closed if CNTFRQ is zero or a 16 KiB
 * chunk exceeds one second. 192 chunks bound the work if the counter stalls. */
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

.global _start,source_guard,source_check,source_pass,return_primary,crc_table,stub_end
_start:
.Lstart:
 mrs x17,daif
 msr daifset,#15
 isb
source_guard:
 SOURCE
 lsr x13,x9,#32
 cbnz x13,.Lsource_fail
 movz x12,#(FD_OFFSET>>16),lsl #16
 sub x13,x9,x12
 tbnz x13,#63,.Lsource_fail
 lsr x13,x0,#32
 cbnz x13,.Lsource_fail
 orr x13,x0,x9
 and x13,x13,#0xfff
 cbnz x13,.Lsource_fail
 movz x11,#(FDSIZE>>16),lsl #16
 add x12,x9,x11
 lsr x13,x12,#32
 cbnz x13,.Lsource_fail
 sub x13,x0,x12
 tbnz x13,#63,.Lsource_fail
source_check:
 CHECK .Lsource_fail
source_pass:
 PAINT 0xff00ff00
 HOLD
 b .Lreturn
.Lsource_fail:
 PAINT 0xffff0000
 HOLD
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
