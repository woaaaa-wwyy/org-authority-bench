# -*- coding: utf-8 -*-
"""图 7-1：v2.2 冻结盲测集四模型族实证结果（纯 SVG，零外部依赖）"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_PATH = HERE.parent / "v2_eval" / "results" / "v22_summary.json"
OUT_SVG = HERE / "fig7-1_v22_empirical.svg"

data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
sf_map = {(r["model"], r["interface"]): r["accuracy"] * 100.0 for r in data["single_item_api"]}
pk_map = {(r["model"], r["interface"]): r["accuracy"] * 100.0 for r in data["batch_complementary_packs"]}

W, H = 1120, 440
FONT = "'Microsoft YaHei','Segoe UI',sans-serif"
S = []
A = S.append

A(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">')
A('<rect width="100%" height="100%" fill="#ffffff"/>')


def draw_panel(x0, y0, w, h, title, models, ifaces, colors, val_map, ref_lines):
    A(f'<text x="{x0}" y="{y0-28}" font-size="13.5" font-weight="700" fill="#1b2330">{title}</text>')
    A(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="#fbfcfe" stroke="#dce3ee"/>')

    # Y grid & ticks (0..100%)
    ymax = 112.0
    for tick in (0, 25, 50, 75, 100):
        yy = y0 + h - (tick / ymax) * h
        A(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x0+w}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        A(f'<text x="{x0-8}" y="{yy+4:.1f}" font-size="10.5" text-anchor="end" fill="#4a5568">{tick}%</text>')

    # Legend (top-left inside plot)
    lx = x0 + 10
    ly = y0 + 12
    for idx, (ifn, col) in enumerate(zip(ifaces, colors)):
        ox = lx + idx * 78
        A(f'<rect x="{ox}" y="{ly-9}" width="12" height="10" rx="2" fill="{col}" opacity="0.88"/>')
        A(f'<text x="{ox+16}" y="{ly}" font-size="10.5" fill="#33415c">{ifn}</text>')

    # Reference lines
    for val, label, col, dash, align in ref_lines:
        yy = y0 + h - (val / ymax) * h
        A(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x0+w}" y2="{yy:.1f}" stroke="{col}" stroke-width="1.2" stroke-dasharray="{dash}" opacity="0.85"/>')
        if align == "left":
            A(f'<text x="{x0+6}" y="{yy-5:.1f}" font-size="9.5" text-anchor="start" fill="{col}">{label}</text>')
        elif align == "right":
            A(f'<text x="{x0+w-6}" y="{yy-5:.1f}" font-size="9.5" text-anchor="end" fill="{col}">{label}</text>')
        elif align == "legend":
            A(f'<line x1="{x0+w-195}" y1="{ly-4}" x2="{x0+w-177}" y2="{ly-4}" stroke="{col}" stroke-width="1.4" stroke-dasharray="{dash}"/>')
            A(f'<text x="{x0+w-172}" y="{ly}" font-size="9.5" text-anchor="start" fill="{col}">{label}</text>')

    # Grouped bars
    n_groups = len(models)
    n_bars = len(ifaces)
    gw = w / n_groups
    bw = (gw * 0.76) / n_bars
    for gi, (mkey, mline1, mline2) in enumerate(models):
        gx = x0 + gi * gw + gw * 0.12
        for bi, (ifn, col) in enumerate(zip(ifaces, colors)):
            v = val_map[(mkey, ifn)]
            bh = (v / ymax) * h
            bx = gx + bi * bw
            by = y0 + h - bh
            A(f'<rect x="{bx+1:.1f}" y="{by:.1f}" width="{bw-2:.1f}" height="{bh:.1f}" rx="1.5" fill="{col}" opacity="0.88"/>')
            A(f'<text x="{bx+bw/2:.1f}" y="{by-4:.1f}" font-size="8.8" font-weight="600" text-anchor="middle" fill="#2d3748">{v:.1f}</text>')
        cx = x0 + (gi + 0.5) * gw
        A(f'<text x="{cx:.1f}" y="{y0+h+17}" font-size="10.8" font-weight="600" text-anchor="middle" fill="#1b2330">{mline1}</text>')
        A(f'<text x="{cx:.1f}" y="{y0+h+32}" font-size="10.2" text-anchor="middle" fill="#4a5568">{mline2}</text>')


sf_models = [
    ("Qwen/Qwen2.5-7B-Instruct", "Qwen2.5", "7B"),
    ("Qwen/Qwen2.5-14B-Instruct", "Qwen2.5", "14B"),
    ("Qwen/Qwen2.5-32B-Instruct", "Qwen2.5", "32B"),
    ("deepseek-ai/DeepSeek-V3.2", "DeepSeek", "V3.2"),
]
pk_models = [
    ("Gemini-Helium-M", "Gemini", "Helium-M"),
    ("Gemini-Neon-M", "Gemini", "Neon-M"),
    ("Gemini-Carbon-M", "Gemini", "Carbon-M"),
    ("gpt-6.3-astra-medium", "GPT-6.3", "Astra-M"),
]

draw_panel(
    x0=58, y0=64, w=485, h=310,
    title="(a) 单条 API 主矩阵（SiliconFlow 4×4，严格独立单条）",
    models=sf_models,
    ifaces=["I0", "I1", "I2", "I2+I1"],
    colors=["#9dbaf0", "#e07a5f", "#2f6df6", "#1f7a45"],
    val_map=sf_map,
    ref_lines=[
        (50.0, "I0 贝叶斯上界 50.0%", "#64748b", "5,3", "left"),
        (87.5, "I1 贝叶斯上界 87.5%", "#c05621", "3,3", "left"),
    ],
)

draw_panel(
    x0=605, y0=64, w=485, h=310,
    title="(b) 跨模型族互补盲包（Gemini 三档 + GPT，分表报告）",
    models=pk_models,
    ifaces=["I0", "I1", "I2+I1"],
    colors=["#9dbaf0", "#e07a5f", "#1f7a45"],
    val_map=pk_map,
    ref_lines=[
        (87.5, "87.5%（T1/T2全对，仅漏T3）", "#c05621", "3,3", "legend"),
    ],
)

A('</svg>')
OUT_SVG.write_text("\n".join(S), encoding="utf-8")
print("OK", OUT_SVG, OUT_SVG.stat().st_size, "bytes")
