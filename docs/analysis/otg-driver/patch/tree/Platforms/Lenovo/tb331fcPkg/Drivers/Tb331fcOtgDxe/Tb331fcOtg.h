/**
  Tb331fcOtgDxe - USB OTG host mode (5 V VBUS + Type-C path) for Lenovo TB331FC.

  Shared declarations between the driver body and (future) sub-modules.

  All hardware constants below are taken from the live device, not guessed:
    * device tree at /proc/device-tree (see REPORT.md, section "evidence")
    * vendor kernel module sc8960x_charger.ko (regmap field table + sc8960x_set_otg)
    * Linux drivers/clk/qcom/gcc-sm6225.c and drivers/pinctrl/qcom/pinctrl-sm6225.c
    * Linux drivers/usb/typec/mux/fsa4480.c and drivers/usb/typec/tcpm/tcpci_rt1711h.c

  SPDX-License-Identifier: BSD-2-Clause-Patent
**/
#ifndef TB331FC_OTG_H_
#define TB331FC_OTG_H_

#include <Uefi.h>

/*
 * GENI serial engine description.
 *
 * Base       - QUPv3_0 SE register block (DT: i2c@4a8x000)
 * CbcrOff / RcgOff - GCC offsets of the SE branch halt-check register and its
 *                    root clock generator. Values from gcc-sm6225.c:
 *                      SE1 .halt_reg 0x1f274  .cmd_rcgr 0x1f278  vote BIT(11)
 *                      SE2 .halt_reg 0x1f3a4  .cmd_rcgr 0x1f3a8  vote BIT(12)
 *                      SE5 .halt_reg 0x1f734  .cmd_rcgr 0x1f738  vote BIT(15)
 * VoteBit    - bit in GCC_QUP_VOTE (0x7900c) gating that SE's branch clock.
 * SdaPin/SclPin - TLMM pins; PinctrlFunc is the "qupN" mux value (0x05..0x02
 *                 field of TLMM_GPIO_CFG, i.e. written as Func << 2).
 */
typedef struct {
  UINTN   Base;
  UINT32  CbcrOff;
  UINT32  RcgOff;
  UINT32  VoteBit;
  UINT32  SdaPin;
  UINT32  SclPin;
  UINT32  PinctrlFunc;
  CHAR8   *Name;
} TB331FC_SE;

/* SE index into gTb331fcSe[] */
#define TB_SE_FSA4480   0   /* i2c@4a84000 / i2c-0: FSA4480@0x42, SC89601D slave@0x6B */
#define TB_SE_CHG_MAIN  1   /* i2c@4a88000 / i2c-1: SC89601D master@0x6B, mm8013@0x55  */
#define TB_SE_TCPC      2   /* i2c@4a94000 / i2c-2: RT1711H@0x4E, AW35615@0x22          */

extern CONST TB331FC_SE gTb331fcSe[];

VOID          LogAdd (CONST CHAR8 *Fmt, ...);
#define LOG(...)  LogAdd (__VA_ARGS__)

EFI_STATUS    GeniOpen (UINTN SeIndex);
EFI_STATUS    GeniI2cWrite (UINT8 Addr, CONST UINT8 *Buf, UINT32 Len, BOOLEAN Stop);
EFI_STATUS    GeniI2cRead (UINT8 Addr, UINT8 *Buf, UINT32 Len);

#endif /* TB331FC_OTG_H_ */