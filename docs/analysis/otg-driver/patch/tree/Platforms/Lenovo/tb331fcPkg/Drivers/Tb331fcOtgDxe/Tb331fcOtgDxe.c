/**
  Tb331fcOtgDxe - enable USB OTG host mode on Lenovo TB331FC (khaje / SM6225-AD).

  The tablet has a single USB-C receptacle. Three chips stand between the SoC
  and the connector, and none of them is handled by the stock Qualcomm UEFI
  (UsbPwrCtrlDxe only knows PMIC chargers):

    SC89601D  I2C 0x6B  primary ("master") charger  -> boost converter = VBUS 5 V
              I2C 0x6B  secondary ("slave") charger -> parallel charge path
    FSA4480   I2C 0x42  D+/D- analog switch         -> connects USB2 to the connector
    RT1711H   I2C 0x4E  Type-C port controller       -> CC pin role (Rp = source/host)

  So "OTG" here = boost on + switch on + Rp advertised. If any one of the three
  is missing, a hub, keyboard or USB stick is not seen.

  Register-level facts (see REPORT.md for the full evidence trail):

    SC89601D  REG 0x01 bit5 = OTG enable, bit4 = charge enable  (mutually
              exclusive: vendor sc8960x_set_otg() writes OTG=en then CHG=!en)
              REG 0x05 bits[5:4] = watchdog timer, 0 = disabled
              REG 0x0A bit7      = VBUS_GD (input VBUS good)
              REG 0x06 bits[5:4] + REG 0x0D bits[2:1] = boost voltage
              REG 0x02 bit7      = boost current limit select
    FSA4480   REG 0x05 bits[4:3] = 11 selects the USB2 path,
              REG 0x04 bit7 = device enable, bits[4:3] = USB enable
    RT1711H   REG 0x1A bits[3:2]/[1:0] = CC1/CC2 (01 = Rp), bits[7:6] = Rp value

  Order of operations matters: stop the chargers first, then boost, then close
  the analog switch, then advertise Rp. Any failure rolls the boost back so the
  board is never left in "5 V on VBUS but nothing driving D+/D-" state.

  SPDX-License-Identifier: BSD-2-Clause-Patent
**/
#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DebugLib.h>
#include <Library/IoLib.h>
#include <Library/TimerLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Library/PrintLib.h>

#include "Tb331fcOtg.h"

#define TAG "Tb331fcOtg: "

/*
 * RELEASE builds drop DEBUG() output, and the interesting state is only
 * reachable on a serial-less retail board. Keep the log in memory too so a
 * later log-dump driver (or a debug build of this one) can print it.
 */
STATIC CHAR16 mLog[4096];
STATIC UINTN  mLogLen;

VOID
LogAdd (
  CONST CHAR8  *Fmt,
  ...
  )
{
  CHAR8    a[256];
  VA_LIST  ap;
  UINTN    n;

  VA_START (ap, Fmt);
  n = AsciiVSPrint (a, sizeof (a), Fmt, ap);
  VA_END (ap);
  DEBUG ((DEBUG_ERROR, TAG "%a", a));
  if (mLogLen + n + 2 < ARRAY_SIZE (mLog)) {
    mLogLen += UnicodeSPrintAsciiFormat (mLog + mLogLen, (ARRAY_SIZE (mLog) - mLogLen) * sizeof (CHAR16), "%a", a);
  }
}

/* ------------------------------------------------------------------ */
/* Address map                                                         */
/* ------------------------------------------------------------------ */

/* TLMM: DT pinctrl@400000 reg = <0x00400000 0x00C00000>, three tiles.
 * pinctrl-sm6225.c puts gpio4..gpio15 in the WEST tile, and the WEST tile base
 * is 0x00500000 (0x00400000 + 0x00100000), matching the reference driver for
 * this SoC family. */
#define TLMM_BASE        0x00400000UL
#define TLMM_WEST        0x00100000UL
#define TLMM_CFG(pin)    (TLMM_BASE + TLMM_WEST + (pin) * 0x1000UL)
#define TLMM_FUNC_SHIFT  2
#define TLMM_DRV_SHIFT   6

/* GCC */
#define GCC_BASE         0x01400000UL
#define GCC_QUP_VOTE     0x7900CUL
/* wrapper-level votes (s_ahb/m_ahb/aon for QUPv3_0) + one bit per SE */
#define GCC_QUP_VOTE_COMMON  ((1u << 6) | (1u << 7) | (1u << 8) | (1u << 9))

#define RCG_CMD_DFSR     0x14
#define RCG_PERF_DFSR(l) (0x1C + 4 * (l))

CONST TB331FC_SE gTb331fcSe[] = {
  /* SE1 - i2c-0, GPIO4/5 qup1, FSA4480@0x42 + SC89601D slave@0x6B */
  { 0x04A84000UL, 0x1F274, 0x1F278, 11, 4,  5,  1, "SE1(fsa/slave)" },
  /* SE2 - i2c-1, GPIO6/7 qup2, SC89601D master@0x6B + mm8013@0x55 */
  { 0x04A88000UL, 0x1F3A4, 0x1F3A8, 12, 6,  7,  2, "SE2(chg-main)" },
  /* SE5 - i2c-2, GPIO14/15 qup5, RT1711H@0x4E + AW35615@0x22 */
  { 0x04A94000UL, 0x1F734, 0x1F738, 15, 14, 15, 5, "SE5(tcpc)" },
};

/* ------------------------------------------------------------------ */
/* GENI serial engine, polled FIFO mode (no interrupts, no DMA)        */
/* Register offsets are the SM6225 QUPv3 layout, identical to the       */
/* reference TopazOtgDxe for the same SoC.                             */
/* ------------------------------------------------------------------ */

STATIC UINTN mSeBase = 0x04A88000UL;

#define GENI_FORCE_DEFAULT_REG       0x20
#define GENI_OUTPUT_CTRL             0x24
#define GENI_CGC_CTRL                0x28
#define SE_GENI_STATUS               0x40
#define GENI_SER_M_CLK_CFG           0x48
#define GENI_FW_REVISION_RO          0x68
#define SE_GENI_CLK_SEL              0x7C
#define SE_GENI_BYTE_GRAN            0x254
#define SE_GENI_DMA_MODE_EN          0x258
#define SE_GENI_TX_PACKING_CFG0      0x260
#define SE_GENI_TX_PACKING_CFG1      0x264
#define SE_I2C_TX_TRANS_LEN          0x26C
#define SE_I2C_RX_TRANS_LEN          0x270
#define SE_I2C_SCL_COUNTERS          0x278
#define SE_GENI_RX_PACKING_CFG0      0x284
#define SE_GENI_RX_PACKING_CFG1      0x288
#define SE_GENI_M_CMD0               0x600
#define SE_GENI_M_CMD_CTRL_REG       0x604
#define SE_GENI_M_IRQ_STATUS         0x610
#define SE_GENI_M_IRQ_EN             0x614
#define SE_GENI_M_IRQ_CLEAR          0x618
#define SE_GENI_S_IRQ_CLEAR          0x648
#define SE_GENI_TX_FIFOn             0x700
#define SE_GENI_RX_FIFOn             0x780
#define SE_GENI_TX_FIFO_STATUS       0x800
#define SE_GENI_RX_FIFO_STATUS       0x804
#define SE_GENI_RX_WATERMARK_REG     0x810
#define SE_GENI_RX_RFR_WATERMARK_REG 0x814
#define SE_DMA_TX_IRQ_CLR            0xC44
#define SE_DMA_RX_IRQ_CLR            0xD44
#define SE_GSI_EVENT_EN              0xE18
#define SE_IRQ_EN                    0xE1C
#define SE_HW_PARAM_0                0xE24

#define M_CMD_DONE_EN   (1u << 0)
#define M_CMD_CANCEL_EN (1u << 4)
#define M_I2C_ERR_MASK  ((1u << 1) | (1u << 2) | (1u << 3) | (1u << 5) | \
                         (1u << 10) | (1u << 12) | (1u << 13))
#define M_I2C_NACK      (1u << 10)

STATIC UINT32 mTxDepth = 16;
STATIC UINT32 mLastIrq;

#define SE_R(o)     MmioRead32 (mSeBase + (o))
#define SE_W(o, v)  MmioWrite32 (mSeBase + (o), (v))

STATIC
VOID
GeniCancel (
  VOID
  )
{
  UINTN  i;

  SE_W (SE_GENI_M_CMD_CTRL_REG, 1u << 2);          /* cancel */
  for (i = 0; i < 1000 && (SE_R (SE_GENI_M_IRQ_STATUS) & M_CMD_CANCEL_EN) == 0; i++) {
    MicroSecondDelay (1);
  }

  if (SE_R (SE_GENI_STATUS) & 1u) {
    SE_W (SE_GENI_M_CMD_CTRL_REG, 1u << 1);        /* abort */
    MicroSecondDelay (100);
  }

  SE_W (SE_GENI_M_IRQ_CLEAR, 0xFFFFFFFF);
}

STATIC
EFI_STATUS
GeniWaitDone (
  VOID
  )
{
  UINTN   i;
  UINT32  st = 0;

  for (i = 0; i < 20000; i++) {
    st = SE_R (SE_GENI_M_IRQ_STATUS);
    if (st & (M_CMD_DONE_EN | M_I2C_ERR_MASK)) {
      break;
    }

    MicroSecondDelay (1);
  }

  mLastIrq = st;
  SE_W (SE_GENI_M_IRQ_CLEAR, st);
  if (st & M_I2C_ERR_MASK) {
    GeniCancel ();
    return (st & M_I2C_NACK) ? EFI_NOT_FOUND : EFI_DEVICE_ERROR;
  }

  if ((st & M_CMD_DONE_EN) == 0) {
    GeniCancel ();
    return EFI_TIMEOUT;
  }

  return EFI_SUCCESS;
}

EFI_STATUS
GeniI2cWrite (
  UINT8         Addr,
  CONST UINT8  *Buf,
  UINT32        Len,
  BOOLEAN       Stop
  )
{
  UINT32  done = 0;
  UINT32  word;
  UINT32  n;
  UINTN   i;

  SE_W (SE_GENI_M_IRQ_CLEAR, 0xFFFFFFFF);
  SE_W (SE_I2C_TX_TRANS_LEN, Len);
  SE_W (SE_GENI_M_CMD0, (1u << 27) | ((UINT32)Addr << 9) | (Stop ? 0 : (1u << 2)));
  while (done < Len) {
    for (i = 0; i < 20000 && (SE_R (SE_GENI_TX_FIFO_STATUS) & 0x0FFFFFFF) >= mTxDepth; i++) {
      MicroSecondDelay (1);
    }

    word = 0;
    n    = MIN (4, Len - done);
    CopyMem (&word, Buf + done, n);
    SE_W (SE_GENI_TX_FIFOn, word);
    done += n;
  }

  return GeniWaitDone ();
}

EFI_STATUS
GeniI2cRead (
  UINT8   Addr,
  UINT8  *Buf,
  UINT32  Len
  )
{
  UINT32  got  = 0;
  UINT32  words;
  UINT32  word;
  UINT32  n;
  UINTN   spins = 0;

  SE_W (SE_GENI_M_IRQ_CLEAR, 0xFFFFFFFF);
  SE_W (SE_I2C_RX_TRANS_LEN, Len);
  SE_W (SE_GENI_M_CMD0, (2u << 27) | ((UINT32)Addr << 9));
  while (got < Len && spins < 20000) {
    if (SE_R (SE_GENI_M_IRQ_STATUS) & M_I2C_ERR_MASK) {
      break;
    }

    words = SE_R (SE_GENI_RX_FIFO_STATUS) & 0x01FFFFFF;
    if (words == 0) {
      MicroSecondDelay (1);
      spins++;
      continue;
    }

    while (words-- && got < Len) {
      word = SE_R (SE_GENI_RX_FIFOn);
      n    = MIN (4, Len - got);
      CopyMem (Buf + got, &word, n);
      got += n;
    }
  }

  if (got != Len) {
    GeniWaitDone ();
    return (mLastIrq & M_I2C_NACK) ? EFI_NOT_FOUND : EFI_TIMEOUT;
  }

  return GeniWaitDone ();
}

STATIC
VOID
ClocksOn (
  CONST TB331FC_SE  *Se
  )
{
  UINT32  cbcr = 0;
  UINT32  perf;
  UINT32  lvl;
  UINT32  sel = 0;
  UINTN   i;

  MmioOr32 (GCC_BASE + GCC_QUP_VOTE, GCC_QUP_VOTE_COMMON | (1u << Se->VoteBit));
  for (i = 0; i < 1000; i++) {
    cbcr = MmioRead32 (GCC_BASE + Se->CbcrOff);
    if ((cbcr & (1u << 31)) == 0) {
      break;
    }

    MicroSecondDelay (1);
  }

  /* QUP RCGs run in DFS mode; pick the level that is XO (19.2 MHz) undivided. */
  for (lvl = 0; lvl < 8; lvl++) {
    perf = MmioRead32 (GCC_BASE + Se->RcgOff + RCG_PERF_DFSR (lvl));
    if (((perf >> 8) & 7) == 0 && ((perf >> 12) & 3) == 0 && (perf & 0x1F) <= 1) {
      sel = lvl;
      break;
    }
  }

  if (lvl == 8) {
    sel = 0;
  }

  SE_W (SE_GENI_CLK_SEL, sel);
  LOG ("%a: vote=%08x cbcr=%08x clk_sel=%u\n",
       Se->Name, MmioRead32 (GCC_BASE + GCC_QUP_VOTE), cbcr, (UINT32)sel);
}

STATIC
EFI_STATUS
GeniInit (
  VOID
  )
{
  UINT32  fw;
  UINT32  cfg[4] = { 0 };
  UINT32  cfg0;
  UINT32  cfg1;
  UINT32  i;
  UINT32  idx = 7;

  fw      = SE_R (GENI_FW_REVISION_RO);
  mTxDepth = (SE_R (SE_HW_PARAM_0) >> 16) & 0x3F;
  LOG ("se %08x fw_rev=%08x proto=%u tx_depth=%u status=%08x\n",
       (UINT32)mSeBase, fw, (fw >> 8) & 0xFF, mTxDepth, SE_R (SE_GENI_STATUS));
  if (((fw >> 8) & 0xFF) != 3) {
    return EFI_UNSUPPORTED;                       /* not an I2C serial engine */
  }

  if (mTxDepth == 0) {
    mTxDepth = 16;
  }

  SE_W (SE_GSI_EVENT_EN, 0);
  SE_W (SE_GENI_M_IRQ_CLEAR, 0xFFFFFFFF);
  SE_W (SE_GENI_S_IRQ_CLEAR, 0xFFFFFFFF);
  SE_W (SE_DMA_TX_IRQ_CLR, 0xFFFFFFFF);
  SE_W (SE_DMA_RX_IRQ_CLR, 0xFFFFFFFF);
  SE_W (GENI_CGC_CTRL, SE_R (GENI_CGC_CTRL) | 0x7F);
  SE_W (GENI_OUTPUT_CTRL, 0x7F);
  SE_W (GENI_FORCE_DEFAULT_REG, 1);
  SE_W (SE_IRQ_EN, SE_R (SE_IRQ_EN) | (1u << 2) | (1u << 3));
  SE_W (SE_GENI_DMA_MODE_EN, SE_R (SE_GENI_DMA_MODE_EN) & ~1u);
  SE_W (SE_GENI_RX_WATERMARK_REG, mTxDepth - 1);
  SE_W (SE_GENI_RX_RFR_WATERMARK_REG, mTxDepth);
  SE_W (
       SE_GENI_M_IRQ_EN,
       SE_R (SE_GENI_M_IRQ_EN) | M_CMD_DONE_EN | M_I2C_ERR_MASK | (1u << 26) | (1u << 27)
       );

  /* geni_se_config_packing(8 bpw, 4 words, msb_to_lsb) */
  for (i = 0; i < 4; i++) {
    cfg[i] = (idx << 5) | (1u << 4) | (7u << 1);
    idx    = (i + 1) * 8 + 7;
  }

  cfg[3] |= 1u;
  cfg0    = cfg[0] | (cfg[1] << 10);
  cfg1    = cfg[2] | (cfg[3] << 10);
  SE_W (SE_GENI_TX_PACKING_CFG0, cfg0);
  SE_W (SE_GENI_TX_PACKING_CFG1, cfg1);
  SE_W (SE_GENI_RX_PACKING_CFG0, cfg0);
  SE_W (SE_GENI_RX_PACKING_CFG1, cfg1);
  SE_W (SE_GENI_BYTE_GRAN, 0);

  /* 100 kHz from 19.2 MHz: {div 7, t_high 10, t_low 11, t_cycle 26}. Slow but
   * safe: every chip on these buses is a slow control device. */
  SE_W (GENI_SER_M_CLK_CFG, (7u << 4) | 1u);
  SE_W (SE_I2C_SCL_COUNTERS, (10u << 20) | (11u << 10) | 26u);
  return EFI_SUCCESS;
}

/* Route GeniI2cRead/Write to one serial engine: mux its pins, vote its clock,
 * then program FIFO-mode I2C. */
EFI_STATUS
GeniOpen (
  UINTN  SeIndex
  )
{
  CONST TB331FC_SE  *se;
  EFI_STATUS         s;
  UINT32             ctl;

  if (SeIndex >= ARRAY_SIZE (gTb331fcSe)) {
    return EFI_INVALID_PARAMETER;
  }

  se      = &gTb331fcSe[SeIndex];
  mSeBase = se->Base;

  /* "qupv3_seN_i2c_active": <function N> 2 mA, no bias, input+output on */
  ctl = (se->PinctrlFunc << TLMM_FUNC_SHIFT);
  MmioWrite32 (TLMM_CFG (se->SdaPin), ctl);
  MmioWrite32 (TLMM_CFG (se->SclPin), ctl);

  ClocksOn (se);
  s = GeniInit ();
  if (EFI_ERROR (s)) {
    LOG ("%a: GENI init failed: %r\n", se->Name, s);
  }

  return s;
}

/* ------------------------------------------------------------------ */
/* Byte-wide register accessors                                        */
/* ------------------------------------------------------------------ */

STATIC
EFI_STATUS
RegRead (
  UINT8   Addr,
  UINT8   Reg,
  UINT8  *Val
  )
{
  EFI_STATUS  s;

  s = GeniI2cWrite (Addr, &Reg, 1, FALSE);
  if (EFI_ERROR (s)) {
    return s;
  }

  return GeniI2cRead (Addr, Val, 1);
}

STATIC
EFI_STATUS
RegWrite (
  UINT8  Addr,
  UINT8  Reg,
  UINT8  Val
  )
{
  UINT8  b[2];

  b[0] = Reg;
  b[1] = Val;
  return GeniI2cWrite (Addr, b, 2, TRUE);
}

/* read-modify-write one register; *Old receives the pre-write value */
STATIC
EFI_STATUS
RegUpdate (
  UINT8   Addr,
  UINT8   Reg,
  UINT8   Mask,
  UINT8   Value,
  UINT8  *Old
  )
{
  EFI_STATUS  s;
  UINT8       v = 0;

  s = RegRead (Addr, Reg, &v);
  if (Old != NULL) {
    *Old = v;
  }

  if (EFI_ERROR (s)) {
    return s;
  }

  return RegWrite (Addr, Reg, (UINT8)((v & ~Mask) | (Value & Mask)));
}

/* ------------------------------------------------------------------ */
/* Device addresses and the register bits this driver touches           */
/* ------------------------------------------------------------------ */

#define SC_ADDR          0x6B    /* SC89601D master, SE2 */
#define SC_SLAVE_ADDR    0x6B    /* SC89601D slave,  SE1 */
#define FSA_ADDR         0x42    /* FSA4480,          SE1 */
#define TCPC_ADDR        0x4E    /* RT1711H,          SE5 */

/* SC89601D - reg/bit assignments decoded from the vendor sc8960x_charger.ko
 * (regmap field table + sc8960x_set_otg + sc8960x_hw_init). */
#define SC_REG_CFG1      0x01
#define SC_CFG1_PFM_DIS  (1u << 7)
#define SC_CFG1_OTG_EN   (1u << 5)
#define SC_CFG1_CHG_EN   (1u << 4)

#define SC_REG_BOOST0       0x02
#define SC_BOOST0_IBOOST    (1u << 7)

#define SC_REG_WDT       0x05
#define SC_WDT_MASK      0x30    /* bits[5:4], 00 = watchdog disabled */

#define SC_REG_VBOOST    0x06
#define SC_VBOOST_HI_MASK 0x30   /* bits[5:4] = vboost[2:1] */

#define SC_REG_STATUS    0x0A
#define SC_STATUS_VBUS_GD (1u << 7)

#define SC_REG_VBOOST_LO 0x0D
#define SC_VBOOST_LO_MASK 0x06   /* bits[2:1] = vboost low bits */

/* DT sc8960x,vboost = 0x0C -> 0x06[5:4] = (v>>1)&3 = 2, 0x0D[2:1] = 2 (i.e. 0x04) */
#define SC_VBOOST_VALUE  0x0C

/* FSA4480 (register map from Linux drivers/usb/typec/mux/fsa4480.c) */
#define FSA_REG_DEVICE_ID   0x00
#define FSA_REG_SWITCH_EN   0x04
#define FSA_REG_SWITCH_SEL  0x05

#define FSA_SW_EN_DEVICE    (1u << 7)
#define FSA_SW_EN_USB       (0x3u << 3)
#define FSA_SW_SEL_USB      (0x3u << 3)

/* RT1711H / TCPCI */
#define TCPC_REG_VID_L   0x00
#define TCPC_REG_VID_H   0x01
#define TCPC_REG_PID_L   0x02
#define TCPC_REG_PID_H   0x03
#define TCPC_REG_ROLE    0x1A
#define TCPC_RT1711_VID  0x29CF
#define TCPC_RT1711_PID  0x1711
/* ROLE_CONTROL: bits[7:6] Rp value, [3:2] CC1, [1:0] CC2; 01 = Rp, 10 = Rd.
 * Rp + default USB current = 0x05 (source/host), Rd = 0x0A (sink). */
#define TCPC_ROLE_RP_DEF 0x05

/* ------------------------------------------------------------------ */
/* SC89601D: stop charging, then turn the boost on                      */
/* ------------------------------------------------------------------ */

/**
  Verify that the charger answers on SE2. A floating bus reads 0xFF.

  @retval EFI_SUCCESS  Chip answered with a plausible config value.
**/
STATIC
EFI_STATUS
ScProbe (
  VOID
  )
{
  EFI_STATUS  s;
  UINT8       v = 0;
  UINTN       i;

  for (i = 0; i < 3; i++) {
    s = RegRead (SC_ADDR, SC_REG_CFG1, &v);
    if (!EFI_ERROR (s) && v != 0xFF) {
      return EFI_SUCCESS;
    }

    MicroSecondDelay (5 * 1000);
  }

  LOG ("SC89601D not answering on 0x%02x (last=%r, val=%02x)\n", SC_ADDR, s, v);
  return EFI_DEVICE_ERROR;
}

/**
  Turn the boost converter on so the port supplies 5 V, unless something else
  is already driving VBUS.

  Safety rule: VBUS_GD (REG 0x0A bit7) means an external supply is present on
  the connector. Enabling the boost then would back-drive it, so we refuse.
  (A USB-C hub or a plain OTG adapter does not drive VBUS, so VBUS_GD stays 0
  in the case we care about. A charger - or a self-powered hub - reads 1.)

  Sequence, in this order on purpose:
    1. watchdog off          (0x05[5:4] = 0, else the chip self-resets later)
    2. boost voltage/current (0x06[5:4], 0x0D[2:1], 0x02[7])
    3. slave: charge enable off
    4. master: OTG enable on, charge enable off  (one register write each way
       would leave a window where both are on, so they are written in the
       vendor's order: OTG first, then CHG)
    5. read back and verify
  Any failure past step 4 restores charge-enable and drops OTG.

  @param BoostEnabled  TRUE if the boost was actually turned on.
  @param VbusPresent   TRUE if an external VBUS was detected (OTG refused).
  @retval EFI_SUCCESS  Either the boost is on, or it was refused for a valid reason.
**/
STATIC
EFI_STATUS
ScOtgEnable (
  BOOLEAN  *BoostEnabled,
  BOOLEAN  *VbusPresent
  )
{
  EFI_STATUS  s;
  EFI_STATUS  rs;
  UINT8       r01 = 0;
  UINT8       r0a = 0;
  UINT8       r05 = 0;
  UINT8       r06 = 0;
  UINT8       r0d = 0;
  UINT8       r02 = 0;
  UINT8       s01 = 0;
  UINT8       vboostHi;
  UINT8       vboostLo;
  UINT8       after = 0;

  *BoostEnabled = FALSE;
  *VbusPresent  = FALSE;

  s = ScProbe ();
  if (EFI_ERROR (s)) {
    return s;
  }

  /* --- refuse if VBUS is already driven from outside ----------------- */
  s = RegRead (SC_ADDR, SC_REG_STATUS, &r0a);
  if (EFI_ERROR (s)) {
    LOG ("read 0x0A failed: %r\n", s);
    return s;
  }

  if ((r0a & SC_STATUS_VBUS_GD) != 0) {
    *VbusPresent = TRUE;
    LOG ("VBUS_GD=1 (0x0A=%02x): external VBUS present, OTG NOT enabled\n", r0a);
    return EFI_SUCCESS;
  }

  if (EFI_ERROR (RegRead (SC_ADDR, SC_REG_CFG1, &r01))) {
    return EFI_DEVICE_ERROR;
  }

  LOG ("pre: cfg1=%02x status=%02x\n", r01, r0a);

  /* --- 1. watchdog off (vendor DT: sc8960x,wdt-timer = 0) -------------- */
  s = RegUpdate (SC_ADDR, SC_REG_WDT, SC_WDT_MASK, 0, &r05);
  if (EFI_ERROR (s)) {
    LOG ("watchdog disable failed: %r\n", s);
    return s;
  }

  /* --- 2. boost voltage and current limit ---------------------------- */
  vboostHi = (UINT8)((SC_VBOOST_VALUE >> 1) & 0x3);            /* 0x06[5:4] */
  vboostLo = (UINT8)((((SC_VBOOST_VALUE >> 2) & 0x2) |
                      (SC_VBOOST_VALUE & 0x1)) << 1);          /* 0x0D[2:1] */
  s = RegUpdate (SC_ADDR, SC_REG_VBOOST, SC_VBOOST_HI_MASK, (UINT8)(vboostHi << 4), &r06);
  if (EFI_ERROR (s)) {
    return s;
  }

  s = RegUpdate (SC_ADDR, SC_REG_VBOOST_LO, SC_VBOOST_LO_MASK, vboostLo, &r0d);
  if (EFI_ERROR (s)) {
    return s;
  }

  /* DT sc8960x,iboost = 1 */
  s = RegUpdate (SC_ADDR, SC_REG_BOOST0, SC_BOOST0_IBOOST, SC_BOOST0_IBOOST, &r02);
  if (EFI_ERROR (s)) {
    return s;
  }

  LOG ("wdt=%02x->off vboost=%02x/%02x boost0=%02x\n", r05, r06, r0d, r02);

  /* --- 3. slave: stop charging (SE1 must be open) --------------------- */
  s = GeniOpen (TB_SE_FSA4480);
  if (!EFI_ERROR (s)) {
    rs = RegUpdate (SC_SLAVE_ADDR, SC_REG_CFG1, SC_CFG1_CHG_EN, 0, &s01);
    LOG ("slave cfg1=%02x chg off: %r\n", s01, rs);
    if (EFI_ERROR (rs)) {
      /* Not fatal: the slave only mirrors the master's input path. */
      LOG ("slave unresponsive, continuing\n");
    }
  } else {
    LOG ("SE1 open failed (%r), slave left alone\n", s);
    s01 = 0xFF;
  }

  /* Back to the master's bus. */
  s = GeniOpen (TB_SE_CHG_MAIN);
  if (EFI_ERROR (s)) {
    return s;
  }

  /* --- 4. master: OTG on, charge off --------------------------------- */
  s = RegWrite (SC_ADDR, SC_REG_CFG1, (UINT8)((r01 & ~SC_CFG1_CHG_EN) | SC_CFG1_OTG_EN));
  if (EFI_ERROR (s)) {
    LOG ("OTG enable write failed: %r\n", s);
    return s;
  }

  /* Boost slew + VBUS settle. 5 ms is the vendor's order of magnitude; the
   * 100 ms below is used only before the read-back check. */
  MicroSecondDelay (100 * 1000);

  /* --- 5. verify ------------------------------------------------------ */
  s = RegRead (SC_ADDR, SC_REG_CFG1, &after);
  if (EFI_ERROR (s)) {
    LOG ("read-back failed: %r\n", s);
  } else if (((after & SC_CFG1_OTG_EN) == 0) || ((after & SC_CFG1_CHG_EN) != 0)) {
    LOG ("OTG did not stick: cfg1=%02x\n", after);
    s = EFI_DEVICE_ERROR;
  } else {
    *BoostEnabled = TRUE;
    LOG ("post: cfg1=%02x (OTG=1,CHG=0) boost on\n", after);
    return EFI_SUCCESS;
  }

  /* --- rollback ------------------------------------------------------- */
  LOG ("rolling back: OTG off, charge on\n");
  RegWrite (SC_ADDR, SC_REG_CFG1, (UINT8)((r01 | SC_CFG1_CHG_EN) & ~SC_CFG1_OTG_EN));
  if (s01 != 0xFF) {
    GeniOpen (TB_SE_FSA4480);
    RegUpdate (SC_SLAVE_ADDR, SC_REG_CFG1, SC_CFG1_CHG_EN, SC_CFG1_CHG_EN, NULL);
    GeniOpen (TB_SE_CHG_MAIN);
  }

  return s;
}

/* ------------------------------------------------------------------ */
/* FSA4480: close the USB2 analog switch                                */
/* ------------------------------------------------------------------ */

/**
  Route the SoC's D+/D- to the connector.

  FSA4480 comes out of reset with every switch open. For USB2 the orientation
  does not matter (only SuperSpeed swaps lanes), so a fixed select is enough -
  the same sequence Linux uses for TYPEC_MODE_USB2: write SELECT, then ENABLE.

  @retval EFI_SUCCESS  Switch closed and read back correctly.
**/
STATIC
EFI_STATUS
FsaUsbPathOn (
  VOID
  )
{
  EFI_STATUS  s;
  UINT8       id = 0;
  UINT8       en = 0;

  s = GeniOpen (TB_SE_FSA4480);
  if (EFI_ERROR (s)) {
    return s;
  }

  s = RegRead (FSA_ADDR, FSA_REG_DEVICE_ID, &id);
  if (EFI_ERROR (s)) {
    LOG ("FSA4480 not answering: %r\n", s);
    return s;
  }

  LOG ("FSA4480 id=%02x (vendor=%u ver=%u rev=%u)\n", id,
       (UINT32)((id >> 6) & 3), (UINT32)((id >> 3) & 7), (UINT32)(id & 7));

  s = RegWrite (FSA_ADDR, FSA_REG_SWITCH_SEL, FSA_SW_SEL_USB);
  if (EFI_ERROR (s)) {
    return s;
  }

  s = RegWrite (FSA_ADDR, FSA_REG_SWITCH_EN, FSA_SW_EN_DEVICE | FSA_SW_EN_USB);
  if (EFI_ERROR (s)) {
    return s;
  }

  s = RegRead (FSA_ADDR, FSA_REG_SWITCH_EN, &en);
  if (EFI_ERROR (s) || (en != (FSA_SW_EN_DEVICE | FSA_SW_EN_USB))) {
    LOG ("FSA4480 enable read-back %02x (%r)\n", en, s);
    RegWrite (FSA_ADDR, FSA_REG_SWITCH_EN, 0);
    return EFI_DEVICE_ERROR;
  }

  LOG ("FSA4480 sw=%02x sel=ok (USB2 routed)\n", en);
  return EFI_SUCCESS;
}

/* ------------------------------------------------------------------ */
/* RT1711H: advertise Rp so a Type-C device decides to attach           */
/* ------------------------------------------------------------------ */

/**
  Put the port controller into source (Rp) role.

  Without this the attached dongle sees no CC terminations and never presents
  its device, even with VBUS up. Best effort: the VID/PID check proves we are
  talking to the RT1711H before anything is written; if the part is absent or
  answers differently the step is skipped and only logged.

  @retval EFI_SUCCESS  Role written (or legibly skipped).
**/
STATIC
EFI_STATUS
TcpciSetSourceRole (
  VOID
  )
{
  EFI_STATUS  s;
  UINT8       vidL = 0;
  UINT8       vidH = 0;
  UINT8       pidL = 0;
  UINT8       pidH = 0;
  UINT8       role = 0;
  UINT16      vid;
  UINT16      pid;

  s = GeniOpen (TB_SE_TCPC);
  if (EFI_ERROR (s)) {
    return s;
  }

  if (EFI_ERROR (RegRead (TCPC_ADDR, TCPC_REG_VID_L, &vidL)) ||
      EFI_ERROR (RegRead (TCPC_ADDR, TCPC_REG_VID_H, &vidH)) ||
      EFI_ERROR (RegRead (TCPC_ADDR, TCPC_REG_PID_L, &pidL)) ||
      EFI_ERROR (RegRead (TCPC_ADDR, TCPC_REG_PID_H, &pidH)))
  {
    LOG ("TCPC silent, role left as is\n");
    return EFI_SUCCESS;
  }

  vid = (UINT16)(vidL | ((UINT16)vidH << 8));
  pid = (UINT16)(pidL | ((UINT16)pidH << 8));
  LOG ("TCPC vid=%04x pid=%04x\n", vid, pid);
  if ((vid != TCPC_RT1711_VID) || (pid != TCPC_RT1711_PID)) {
    /* AW35615 @0x22 would answer here too; it is not wired as the port's
     * TCPC in the device tree (rt1711h is), so do not touch it. */
    LOG ("not RT1711H (vid=%04x), skipping role write\n", vid);
    return EFI_SUCCESS;
  }

  s = RegRead (TCPC_ADDR, TCPC_REG_ROLE, &role);
  if (EFI_ERROR (s)) {
    return s;
  }

  if ((role & 0x0F) == TCPC_ROLE_RP_DEF) {
    LOG ("TCPC role already Rp (%02x)\n", role);
    return EFI_SUCCESS;
  }

  s = RegWrite (TCPC_ADDR, TCPC_REG_ROLE, TCPC_ROLE_RP_DEF);
  if (EFI_ERROR (s)) {
    LOG ("TCPC role write failed: %r\n", s);
    return s;
  }

  MicroSecondDelay (1000);
  if (EFI_ERROR (RegRead (TCPC_ADDR, TCPC_REG_ROLE, &role))) {
    role = 0xFF;
  }

  LOG ("TCPC role -> Rp: %02x\n", role);
  return EFI_SUCCESS;
}

/* ------------------------------------------------------------------ */
/* Entry point                                                         */
/* ------------------------------------------------------------------ */

EFI_STATUS
EFIAPI
Tb331fcOtgEntry (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_STATUS  s;
  EFI_STATUS  sFsa;
  EFI_STATUS  sTcpc;
  BOOLEAN     boost = FALSE;
  BOOLEAN     vbus  = FALSE;

  LOG ("start (master=SE2 gpio6/7, switch=SE1 gpio4/5, tcpc=SE5 gpio14/15)\n");

  /* OTG first: the boost decides whether a downstream device can power up. */
  s = GeniOpen (TB_SE_CHG_MAIN);
  if (EFI_ERROR (s)) {
    LOG ("SE2 open failed: %r, aborting\n", s);
    return EFI_SUCCESS;                            /* never fail the boot */
  }

  s = ScOtgEnable (&boost, &vbus);

  if (!EFI_ERROR (s) && boost) {
    sFsa  = FsaUsbPathOn ();
    sTcpc = TcpciSetSourceRole ();
    LOG ("chain: boost=on switch=%r cc=%r\n", sFsa, sTcpc);
    if (EFI_ERROR (sFsa)) {
      /* VBUS on with the data path shut is useless and can confuse a device
       * that sees power but no data. Drop the boost again, and hand the
       * slave charger back its charge-enable (step 3 cleared it). */
      LOG ("switch failed, dropping OTG\n");
      GeniOpen (TB_SE_FSA4480);
      RegUpdate (SC_SLAVE_ADDR, SC_REG_CFG1, SC_CFG1_CHG_EN, SC_CFG1_CHG_EN, NULL);
      GeniOpen (TB_SE_CHG_MAIN);
      RegUpdate (SC_ADDR, SC_REG_CFG1, SC_CFG1_OTG_EN | SC_CFG1_CHG_EN, SC_CFG1_CHG_EN, NULL);
      boost = FALSE;
    }
  } else if (vbus) {
    LOG ("external VBUS: staying a sink, USB path untouched\n");
  } else {
    LOG ("OTG enable failed: %r\n", s);
  }

  LOG ("done: boost=%u vbus_in=%u\n", (UINT32)boost, (UINT32)vbus);
  return EFI_SUCCESS;
}