/* Historical A-only Mu source-validation loader. Not a flash authorization.
 * TAKEOVER defaults to 0; this project deliberately excludes SEC takeover. */
.arch armv8-a
.text
.ifndef TAKEOVER
.set TAKEOVER,0
.endif
.ifndef FDCRC
.error "FDCRC required"
.endif
.equ FDSIZE,0x300000
.equ STUB_OFFSET,0x2918a00
.equ FD_OFFSET,0x29c0000

.macro HOLD
 mrs x10,cntfrq_el0
 cbz w10,.Lend\@
 mrs x11,cntpct_el0
 movz x15,#0x4000,lsl #16
.Lpoll\@:
 mrs x12,cntpct_el0
 sub x13,x12,x11
 sub x13,x13,x10
 tbz x13,#55,.Lend\@
 sub x15,x15,#1
 cbnz x15,.Lpoll\@
.Lend\@:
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

/* IEEE CRC32 / zlib polynomial 0xedb88320, nibble table. */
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

.global _start,source_guard,source_check,source_pass,ownership_gate,precommit,commit_copy,dest_check,enter_fv,return_primary,crc_table,stub_end
_start:
.Lstart:
 mrs x17,daif
 msr daifset,#15
 isb
source_guard:
 SOURCE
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
 mrs x9,CurrentEL
 eor x9,x9,#4
 cbnz x9,.Lprecommit_fail
 mrs x9,sctlr_el1
 tbnz x9,#0,.Lprecommit_fail
 tbnz x9,#2,.Lprecommit_fail
 movz x13,#0x5fc0,lsl #16
 sub x13,x0,x13
 tbz x13,#63,.Lprecommit_fail
 SOURCE
 movz x10,#0x5fc0,lsl #16
 movz x11,#(FDSIZE>>16),lsl #16
commit_copy:
.Lcopy:
 ldp x12,x13,[x9],#16
 stp x12,x13,[x10],#16
 sub x11,x11,#16
 cbnz x11,.Lcopy
 dsb sy
 mrs x9,ctr_el0
 ubfx x9,x9,#16,#4
 movz x10,#4
 lsl x9,x10,x9
 sub x10,x9,#1
 movz x11,#0x5fc0,lsl #16
 bic x11,x11,x10
 movz x12,#0x5ff0,lsl #16
 add x12,x12,x10
 bic x12,x12,x10
.Lfdclean:
 dc cvac,x11
 add x11,x11,x9
 eor x13,x11,x12
 cbnz x13,.Lfdclean
 dsb sy
dest_check:
 movz x9,#0x5fc0,lsl #16
 CHECK .Ldest_fail
 ic iallu
 dsb sy
 isb
enter_fv:
 movz x9,#0x5fc0,lsl #16
 br x9
.Ldest_fail:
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
