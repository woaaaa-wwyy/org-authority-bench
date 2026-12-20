# -*- coding: utf-8 -*-
"""图 5-1  协调劳动摊销模型相图。
两个面板：
  (a) (x, y) 平面，x = c_reg / r，y = Δc − p_exc·c_exc − m，分界 y = x；
  (b) 临界复用次数 r* = c_reg / y，随 y ∈ (0, 4] 的分布（c_reg 取三档，纵轴上限 30）。
输出 SVG（零依赖），再用 Edge 转 PNG。
"""
import os

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
os.makedirs(OUT_DIR, exist_ok=True)

W, H = 1120, 470
PANEL_W, PANEL_H = 430, 330
P1_X, P1_Y = 86, 70
P2_X, P2_Y = 620, 70
MAXV = 10.0
Y2_MAX = 4.0
R2_MAX = 30.0

FONT = "'Microsoft YaHei','Segoe UI',sans-serif"


def tx(x):
    return P1_X + x / MAXV * PANEL_W


def ty(y):
    return P1_Y + PANEL_H - y / MAXV * PANEL_H


def tx2(y):
    return P2_X + y / Y2_MAX * PANEL_W


def ty2(r):
    r = max(0.0, min(r, R2_MAX))
    return P2_Y + PANEL_H - r / R2_MAX * PANEL_H


parts = []
A = parts.append

A(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">')
A('<rect width="100%" height="100%" fill="#ffffff"/>')
A('<style>'
  '.t{font-size:13px;fill:#1b2330}'
  '.ax{font-size:11px;fill:#4a5568}'
  '.sm{font-size:10.5px;fill:#64748b}'
  '.lg{font-size:12px;fill:#1b2330}'
  '</style>')

# ── 面板 a ─────────────────────────────────────────────────────────────────
A(f'<text class="t" x="{P1_X}" y="{P1_Y-26}" font-weight="700">(a) 单条变更的净收益：g = y − x</text>')
A(f'<rect x="{P1_X}" y="{P1_Y}" width="{PANEL_W}" height="{PANEL_H}" fill="#fbfcfe" stroke="#dce3ee"/>')

# 盈利 / 亏损 区域
A(f'<polygon points="{P1_X},{P1_Y} {P1_X},{P1_Y+PANEL_H} {P1_X+PANEL_W},{P1_Y}" fill="#eaf7ef" opacity="0.95"/>')
A(f'<polygon points="{P1_X},{P1_Y+PANEL_H} {P1_X+PANEL_W},{P1_Y+PANEL_H} {P1_X+PANEL_W},{P1_Y}" fill="#fdf1f1" opacity="0.95"/>')
A(f'<rect x="{P1_X}" y="{P1_Y}" width="{PANEL_W}" height="{PANEL_H}" fill="none" stroke="#dce3ee"/>')

# 分界线 y=x
A(f'<line x1="{tx(0)}" y1="{ty(0)}" x2="{tx(MAXV)}" y2="{ty(MAXV)}" stroke="#2f6df6" stroke-width="2.2"/>')

# 刻度
for v in range(0, 11, 2):
    A(f'<line x1="{tx(v)}" y1="{ty(0)}" x2="{tx(v)}" y2="{ty(0)+4}" stroke="#9aa7b8"/>')
    A(f'<text class="ax" x="{tx(v)}" y="{ty(0)+17}" text-anchor="middle">{v}</text>')
    A(f'<line x1="{tx(0)}" y1="{ty(v)}" x2="{tx(0)-4}" y2="{ty(v)}" stroke="#9aa7b8"/>')
    A(f'<text class="ax" x="{tx(0)-8}" y="{ty(v)+4}" text-anchor="end">{v}</text>')

A(f'<text class="ax" x="{P1_X+PANEL_W/2}" y="{P1_Y+PANEL_H+40}" text-anchor="middle">'
  f'x = c_reg / r　（每次复用分摊的登记成本）</text>')
A(f'<text class="ax" x="{P1_X-52}" y="{P1_Y+PANEL_H/2}" text-anchor="middle" '
  f'transform="rotate(-90 {P1_X-52} {P1_Y+PANEL_H/2})">'
  f'y = Δc − p_exc·c_exc − m　（扣维护后的单次收益）</text>')

A(f'<text class="lg" x="{tx(4.2)}" y="{ty(8.8)}" fill="#1f7a45" font-weight="700">g &gt; 0　摊销划算</text>')
A(f'<text class="lg" x="{tx(5.8)}" y="{ty(3.6)}" fill="#a33b3b" font-weight="700">g &lt; 0　不划算</text>')
A(f'<text class="sm" x="{tx(7.3)}" y="{ty(6.6)}" fill="#2f6df6">分界 y = x</text>')

# 样例点（错开标签避免遮挡）
pts = [
    (1.2, 6.6, '变更频繁、登记便宜', '#1f7a45', 10, -8),
    (2.1, 2.5, '临界附近', '#8a6a2f', -56, -10),
    (7.2, 1.8, '低频变更、登记贵', '#a33b3b', -56, 22),
]
for x, y, label, color, dx, dy in pts:
    A(f'<circle cx="{tx(x)}" cy="{ty(y)}" r="4.2" fill="{color}"/>')
    A(f'<text class="sm" x="{tx(x)+dx}" y="{ty(y)+dy}" fill="{color}">{label}</text>')

A(f'<text class="sm" x="{P1_X+PANEL_W/2}" y="{P1_Y+PANEL_H+58}" text-anchor="middle">y &lt; 0 时 r 再大也无法回本</text>')

# ── 面板 b ─────────────────────────────────────────────────────────────────
A(f'<text class="t" x="{P2_X}" y="{P2_Y-26}" font-weight="700">(b) 临界复用次数 r* = c_reg / y（y ∈ (0, 4]）</text>')
A(f'<rect x="{P2_X}" y="{P2_Y}" width="{PANEL_W}" height="{PANEL_H}" fill="#fbfcfe" stroke="#dce3ee"/>')

# 轻网格线
for r in (5, 10, 15, 20, 25):
    A(f'<line x1="{P2_X}" y1="{ty2(r)}" x2="{P2_X+PANEL_W}" y2="{ty2(r)}" stroke="#eef2f7" stroke-width="1"/>')

colors = {1: '#2f6df6', 2: '#e09a2a', 4: '#8b5cf6'}
for creg, color in colors.items():
    path = []
    y_start = max(0.05, creg / R2_MAX)
    y = y_start
    first = True
    while y <= Y2_MAX + 1e-9:
        r = creg / y
        X, Y = tx2(y), ty2(r)
        path.append(('M' if first else 'L') + f'{X:.1f},{Y:.1f}')
        first = False
        y += 0.03
    A(f'<path d="{" ".join(path)}" fill="none" stroke="{color}" stroke-width="2.4"/>')

for v in (0, 1, 2, 3, 4):
    A(f'<line x1="{tx2(v)}" y1="{P2_Y+PANEL_H}" x2="{tx2(v)}" y2="{P2_Y+PANEL_H+4}" stroke="#9aa7b8"/>')
    A(f'<text class="ax" x="{tx2(v)}" y="{P2_Y+PANEL_H+17}" text-anchor="middle">{v}</text>')
for r in range(0, 31, 5):
    A(f'<line x1="{P2_X}" y1="{ty2(r)}" x2="{P2_X-4}" y2="{ty2(r)}" stroke="#9aa7b8"/>')
    A(f'<text class="ax" x="{P2_X-8}" y="{ty2(r)+4}" text-anchor="end">{r}</text>')

A(f'<text class="ax" x="{P2_X+PANEL_W/2}" y="{P2_Y+PANEL_H+40}" text-anchor="middle">'
  f'y = Δc − p_exc·c_exc − m</text>')
A(f'<text class="ax" x="{P2_X-52}" y="{P2_Y+PANEL_H/2}" text-anchor="middle" '
  f'transform="rotate(-90 {P2_X-52} {P2_Y+PANEL_H/2})">'
  f'所需复用次数 r*</text>')

lx = P2_X + 260
for i, (creg, color) in enumerate(colors.items()):
    A(f'<line x1="{lx}" y1="{P2_Y+28+i*22}" x2="{lx+20}" y2="{P2_Y+28+i*22}" stroke="{color}" stroke-width="2.6"/>')
    A(f'<text class="sm" x="{lx+26}" y="{P2_Y+32+i*22}">c_reg = {creg}</text>')

A(f'<text class="sm" x="{P2_X+PANEL_W/2}" y="{P2_Y+PANEL_H+58}" text-anchor="middle">'
  f'y → 0 时 r* → ∞（纵轴截断于 r* = 30）</text>')

A('</svg>')

svg_path = os.path.join(OUT_DIR, 'fig5-1_phase.svg')
with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(parts))
print('OK', svg_path, os.path.getsize(svg_path))
