#!/usr/bin/env python3
"""Offline recompute of TB331FC panel timing and 90Hz-related property facts.

Read-only. Never touches a device, never writes outside this directory.
Every printed line names the file and line it was derived from.
"""
from pathlib import Path
import re
import sys

ROOT = Path(r"E:/rom")
DTBO = ROOT / "work/dtwork/dtbo460/dtbo_01_0x954D.dts"
XBL = ROOT / "work/img-xbl/cfg/DXE_Panel_p255_hx83102j_fhd_video.xml"
PROPS = {
    # shipped port image the device currently runs (澎湃4/A17 system + ZUI16 vendor)
    "port_getprop": ROOT / "work/device-profile/hw/getprop.txt",
    "port_props_hw2": ROOT / "work/device-profile/hw2/props.txt",
    "port_dmesg": ROOT / "work/device-profile/hw2/dmesg_key2.txt",
    # stock trees on disk
    "zui16_recovery_prop": ROOT / "work/img-zui-diff/work/x/r16__prop.default",
    "zui17_recovery_prop": ROOT / "work/img-zui-diff/work/x/r17__prop.default",
    "zui16_vendor_build": ROOT / "work/img-super/raw/x/vendor_build.prop",
    "zui16_system_build": ROOT / "work/img-super/raw/x/system_build.prop",
    "port_system_build": ROOT / "work/interconnect-components-20261128/cfg/system_build.prop",
}

def line_of(path, needle, limit=2):
    hits = []
    if not path.exists():
        return [f"{path.name}: MISSING"]
    for i, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if needle in raw:
            hits.append(f"{path.name}:{i}: {raw.strip()}")
            if len(hits) >= limit:
                break
    return hits or [f"{path.name}: no match for {needle!r}"]

def panel_node(path, name):
    """Return the text span of a panel node by brace matching from its declaration."""
    text = path.read_text(encoding="utf-8", errors="replace")
    start = text.index(f"qcom,mdss_dsi_{name} {{")
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return start, text[start:i + 1], text[:start].count("\n") + 1
    raise SystemExit(f"unbalanced braces for {name}")

def hexint(value):
    """Accept both `<0x5a>` (DT cell syntax) and bare `0x5a`/decimal."""
    return int(value.strip().strip("<>").strip(), 0)

def main():
    out = []
    def emit(s=""):
        out.append(s)
        print(s)

    emit("== 1. active panel node (DTBO overlay, p255_hx83102j_fhd_video) ==")
    start, block, lineno = panel_node(DTBO, "panel_p255_hx83102j_fhd_video")
    emit(f"{DTBO.name}:{lineno}: node starts here ({len(block.splitlines())} lines)")
    keys = [
        "qcom,mdss-dsi-panel-name",
        "qcom,mdss-dsi-panel-type",
        "qcom,mdss-dsi-traffic-mode",
        "qcom,mdss-dsi-panel-orientation",
        "qcom,mdss-dsi-panel-framerate",
        "qcom,mdss-dsi-panel-width",
        "qcom,mdss-dsi-panel-height",
        "qcom,mdss-dsi-h-front-porch",
        "qcom,mdss-dsi-h-back-porch",
        "qcom,mdss-dsi-h-pulse-width",
        "qcom,mdss-dsi-v-front-porch",
        "qcom,mdss-dsi-v-back-porch",
        "qcom,mdss-dsi-v-pulse-width",
        "qcom,mdss-dsc-slice-width",
        "qcom,mdss-dsc-slice-height",
        "qcom,mdss-dsi-lane-0-state",
    ]
    vals = {}
    for key in keys:
        m = re.search(re.escape(key) + r"\s*=\s*([^;]+);", block)
        if not m:
            emit(f"  {key}: ABSENT")
            continue
        vals[key] = m.group(1).strip()
        emit(f"  {key}: {vals[key]}")
    # single-timing check
    timings = re.findall(r"timing@(\d+)", block)
    timing_re = re.compile(r"panel-framerate\s*=\s*<([^>]+)>")
    lane_re = re.compile(r"(qcom,mdss-dsi-lane-\d-state)\s*;")
    emit(f"  timing@ indices present in this node: {timings}")
    emit(f"  framerate entries in this node: {timing_re.findall(block)}")
    emit(f"  lane-state flags in this node: {lane_re.findall(block)}")

    h = (hexint(vals["qcom,mdss-dsi-panel-width"]) +
         hexint(vals["qcom,mdss-dsi-h-front-porch"]) +
         hexint(vals["qcom,mdss-dsi-h-back-porch"]) +
         hexint(vals["qcom,mdss-dsi-h-pulse-width"]))
    v = (hexint(vals["qcom,mdss-dsi-panel-height"]) +
         hexint(vals["qcom,mdss-dsi-v-front-porch"]) +
         hexint(vals["qcom,mdss-dsi-v-back-porch"]) +
         hexint(vals["qcom,mdss-dsi-v-pulse-width"]))
    fps = hexint(vals["qcom,mdss-dsi-panel-framerate"])
    emit()
    emit("== 2. recomputed totals ==")
    emit(f"  htotal = {h}  (1200 + 185 + 40 + 20)")
    emit(f"  vtotal = {v}  (1920 + 118 + 12 + 8)")
    emit(f"  pixel clock @ {fps} Hz = {h * v * fps} Hz")
    emit(f"  pixel clock @ 60 Hz  = {h * v * 60} Hz  (same porches, NOT a panel timing)")
    emit(f"  vsync period @ {fps} Hz = {1e9 / fps:.2f} ns")
    emit(f"  vsync period @ 60 Hz  = {1e9 / 60:.2f} ns")
    emit(f"  ratio 90:60 = {fps / 60:.3f}  (60 fps source on 90 Hz panel -> alternating "
         f"{1e9/fps:.1f}/{2*1e9/fps:.1f} ns presents)")

    emit()
    emit("== 3. XBL (display driver actually consuming the timings) ==")
    for needle in ("<DSIRefreshRate>", "<DSIDSCSliceWidth>", "<DSIDSCSliceHeight>",
                   "<DSILanes>", "<DSITrafficMode>", "<HorizontalActive>", "<VerticalActive>"):
        emit("  " + "; ".join(line_of(XBL, needle, 1)))

    emit()
    emit("== 4. runtime evidence from the shipped port image ==")
    for needle in ("msm_drm.dsi_display0=", "Successfully bind display panel",
                   "fps=90", "hactive="):
        for ln in line_of(PROPS["port_dmesg"], needle, 1):
            emit("  " + ln[:220])
    emit("  " + "; ".join(line_of(ROOT / "work/device-profile/hw2/display.txt", "1200x1920", 1)))

    emit()
    emit("== 5. refresh/frame-rate properties by tree ==")
    needles = [
        "game_default_frame_rate_override",
        "enable_frame_rate_override",
        "lgsi.default_refreshrate",
        "available_refreshrates",
        "widen_range",
        "smartpower.limit",
        "enable_optimize_refresh",
        "idle_time",
        "set_refresh_timer_ms",
        "set_touch_timer_ms",
    ]
    for label, path in PROPS.items():
        if "dmesg" in label:
            continue
        emit(f"-- {label} ({path.name}) --")
        found = False
        for needle in needles:
            for ln in line_of(path, needle, 1):
                if "no match" in ln or "MISSING" in ln:
                    continue
                emit("  " + ln)
                found = True
        if not found:
            emit("  (none of the probed keys present)")

    # ZUI17-only keys, quoted explicitly because they are the stock 120 Hz knob set
    emit()
    emit("== 6. ZUI17 stock prop.default refresh block (for contrast) ==")
    z17 = PROPS["zui17_recovery_prop"]
    if z17.exists():
        lines = z17.read_text(encoding="utf-8", errors="replace").splitlines()
        for i, raw in enumerate(lines, 1):
            if "refreshrate" in raw or "widen_range" in raw or "frame_rate_override" in raw:
                emit(f"  r17__prop.default:{i}: {raw.strip()}")

    target = Path(__file__).resolve().parent / "CHECK-OUTPUT.txt"
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"\nwrote {target}")

if __name__ == "__main__":
    main()
