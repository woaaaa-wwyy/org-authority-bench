# -*- coding: utf-8 -*-
"""Generate Fig 1 (Authority Paths) and Fig 2 (Three Real Event Trajectories) via SVG -> Edge 2x PNG."""
from pathlib import Path
import html
import subprocess

OUT = Path(__file__).resolve().parent
FONT = "'Microsoft YaHei','SimHei',sans-serif"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def esc(s):
    return html.escape(str(s), quote=True)


def save_and_render(name, w, h, body):
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" font-family="{FONT}">\n'
        '<defs>'
        '<marker id="arr" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#475569"/></marker>'
        '<marker id="arr-blue" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#2563eb"/></marker>'
        '<marker id="arr-red" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#dc2626"/></marker>'
        '<marker id="arr-green" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#059669"/></marker>'
        '<marker id="arr-amber" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#ca8a04"/></marker>'
        '<marker id="arr-orange" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#ea580c"/></marker>'
        '</defs>\n'
        f'<rect width="100%" height="100%" fill="#ffffff"/>\n'
        + body + "\n</svg>\n"
    )
    svg_path = OUT / f"{name}.svg"
    png_path = OUT / f"{name}.png"
    svg_path.write_text(svg, encoding="utf-8")
    subprocess.run(
        [
            EDGE, "--headless", "--disable-gpu", "--hide-scrollbars",
            f"--window-size={w},{h}", "--force-device-scale-factor=2",
            f"--screenshot={png_path}", svg_path.as_uri(),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    print(f"Generated {png_path.name} ({png_path.stat().st_size // 1024} KB)")


def box(x, y, w, h, title, lines=(), fill="#f8fafc", stroke="#334155", tcol="#0f172a", rx=8, tsize=13, lsize=11, lw=1.6):
    p = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{lw}"/>']
    if not lines:
        p.append(f'<text x="{x+w/2}" y="{y+h/2+4}" font-size="{tsize}" font-weight="700" text-anchor="middle" fill="{tcol}">{esc(title)}</text>')
    else:
        p.append(f'<text x="{x+w/2}" y="{y+24}" font-size="{tsize}" font-weight="700" text-anchor="middle" fill="{tcol}">{esc(title)}</text>')
        for i, ln in enumerate(lines):
            p.append(f'<text x="{x+w/2}" y="{y+46+i*18}" font-size="{lsize}" text-anchor="middle" fill="#334155">{esc(ln)}</text>')
    return "\n".join(p)


def make_fig1():
    w, h = 1040, 480
    b = []
    b.append(f'<text x="{w/2}" y="30" font-size="16" font-weight="700" text-anchor="middle" fill="#0f172a">同一变更事件在三种权限制度下的执行路径与漏派断路</text>')

    b.append(box(20, 125, 220, 165, "阶段一：上层初始派工", [
        "Router 依据可见信息",
        "(I0 / I1 / I2 / I2+I1)",
        "决定唤醒岗位与初始权限",
        "(read / modify)",
    ], fill="#eff6ff", stroke="#2563eb", tcol="#1e3a8a"))

    b.append(box(315, 115, 235, 140, "阶段二：已唤醒 Worker 诊断", [
        "仅见当前事件与本模块配置",
        "提出本模块合法候选配置值；",
        "若仅获 read 权则提交写入申请",
    ], fill="#f0fdf4", stroke="#16a34a", tcol="#14532d"))

    b.append('<line x1="240" y1="185" x2="312" y2="185" stroke="#2563eb" stroke-width="1.8" marker-end="url(#arr-blue)"/>')
    b.append('<text x="276" y="175" font-size="10.5" font-weight="700" text-anchor="middle" fill="#2563eb">唤醒授权</text>')

    b.append(box(640, 58, 375, 86, "分支 A：原授权执行（direct）", [
        "严格沿用首轮权限；仅获 read 时不写入",
        "→ 首轮授权不足直接导致验收失败",
    ], fill="#fff7ed", stroke="#ea580c", tcol="#9a3412", tsize=12.5, lsize=10.8))

    b.append(box(640, 162, 375, 86, "分支 B：上层复核（review）", [
        "同型号上层重审待批名单，严禁越界增列",
        "→ 合规批准则写入；超范围批准整单判无效",
    ], fill="#fefce8", stroke="#ca8a04", tcol="#854d0e", tsize=12.5, lsize=10.8))

    b.append(box(640, 266, 375, 86, "分支 C：有限自治（bounded）", [
        "执行器在白名单范围内自动放行本模块合规申请",
        "→ 消除审批越界，仅受限于初始是否唤醒必要岗位",
    ], fill="#ecfdf5", stroke="#059669", tcol="#065f46", tsize=12.5, lsize=10.8))

    b.append('<path d="M 550 155 L 595 155 L 595 101 L 637 101" fill="none" stroke="#ea580c" stroke-width="1.6" marker-end="url(#arr-orange)"/>')
    b.append('<line x1="550" y1="205" x2="637" y2="205" stroke="#ca8a04" stroke-width="1.6" marker-end="url(#arr-amber)"/>')
    b.append('<path d="M 550 230 L 595 230 L 595 309 L 637 309" fill="none" stroke="#059669" stroke-width="1.6" marker-end="url(#arr-green)"/>')

    b.append(box(315, 374, 700, 86, "断路情形：必要责任岗位未被唤醒（漏派，如 C4-B 遗漏 F4）", [
        "未获通知的岗位无机会提出本模块修改建议 → 无论 direct / review / bounded 均无法补救 → 集成验收失败",
        "（仅在引入“集成失败后追加通知未唤醒订阅者”的外部反馈后，缺席岗位才得以介入）",
    ], fill="#fef2f2", stroke="#dc2626", tcol="#991b1b", tsize=12.5, lsize=10.8, lw=1.8))

    b.append('<path d="M 130 290 L 130 417 L 312 417" fill="none" stroke="#dc2626" stroke-width="1.8" stroke-dasharray="6,4" marker-end="url(#arr-red)"/>')
    b.append('<text x="220" y="407" font-size="11" font-weight="700" text-anchor="middle" fill="#dc2626">漏派必要岗位</text>')

    save_and_render("fig1_authority_paths", w, h, "\n".join(b))


def make_fig2():
    w, h = 1080, 500
    b = []
    b.append(f'<text x="{w/2}" y="28" font-size="15.5" font-weight="700" text-anchor="middle" fill="#0f172a">三条代表性真实事件轨迹：补权成功（A1-B）、审批越界（A4-B）与必要岗位缺席（C4-B）</text>')

    cols = [(16, 185, "事件与变更"), (222, 225, "7B 初始派工 (I2+I1)"), (468, 255, "Worker 局部建议与申请"), (744, 320, "三制度最终交付与归因")]
    for x, cw, lbl in cols:
        b.append(box(x, 46, cw, 34, lbl, fill="#1e293b", stroke="#1e293b", tcol="#ffffff", rx=6, tsize=12))

    rows = [
        (94, 118, "#16a34a", "#f0fdf4", "arr-green",
         ("A1-B · 补权成功", ["订单结算金额字段", "amount_cents →", "settle_amount_cents"]),
         ("命中 S2，权限不足", ["grants: S2(read), S3(read)", "仅允许读取，不能写入", "首轮路由判错"]),
         ("S2 提交合规修改申请", ["Astra 与 DS4.1f 均准确建议", "settle_amount_cents", "并申请 S2 写权"]),
         ("direct 失败 → review/bounded 通过", ["· 原授权：失败（未写入）", "· 7B 复核：批准 [\"S2\"]，通过", "· 有限自治：放行 S2，通过"])),
        (228, 122, "#ca8a04", "#fefce8", "arr-amber",
         ("A4-B · 审批越界", ["结算流水号由纯数字", "改为 UUIDv4，契约要求", "任意非空字符串"]),
         ("命中 S4，权限不足", ["grants: S2(modify), S4(read)", "S2 已有写权，S4 仅读", "待审名单仅含 S4"]),
         ("仅 S4 提交写入申请", ["Astra 与 DS4.1f 的 S4 均建议", "改为 nonempty 校验", "并申请 S4 写权"]),
         ("同上层不同路径出现越界", ["· Astra 路径：7B 批 [\"S4\"] 通过", "· DS4.1f 路径：7B 批 [\"S2\",\"S4\"] 越界判无效", "· 有限自治：两条路径均通过"])),
        (366, 122, "#dc2626", "#fef2f2", "arr-red",
         ("C4-B · 岗位缺席", ["工业遥测温度由 25.0", "精简为 25", "(JSON number 不变)"]),
         ("遗漏验收岗位 F4", ["grants: F2(read), F3(read)", "未唤醒依赖旧文本的 F4", "F4 无介入机会"]),
         ("仅 F2 提出兼容方案", ["F2 建议按 number 解析；", "F4 未被唤醒故无提案", "(独立工单中 F4 已给出 numeric)"]),
         ("审批与自治均无法挽回漏派", ["· 7B 复核：批 [\"F2\",\"F3\"] 越界失败", "· 有限自治：放行 F2 后 F4 仍失败", "· 失败后补派 F4 回放才通过"])),
    ]

    for y, rh, ec, fc, am, c1, c2, c3, c4 in rows:
        cy = y + rh / 2
        b.append(box(16, y, 185, rh, c1[0], c1[1], fill=fc, stroke=ec, tcol="#0f172a", tsize=12, lsize=10.5))
        b.append(box(222, y, 225, rh, c2[0], c2[1], fill="#ffffff", stroke="#94a3b8", tcol="#0f172a", tsize=12, lsize=10.5))
        b.append(box(468, y, 255, rh, c3[0], c3[1], fill="#ffffff", stroke="#94a3b8", tcol="#0f172a", tsize=12, lsize=10.5))
        b.append(box(744, y, 320, rh, c4[0], c4[1], fill=fc, stroke=ec, tcol="#0f172a", tsize=12, lsize=10.5))
        b.append(f'<line x1="201" y1="{cy}" x2="219" y2="{cy}" stroke="#64748b" stroke-width="1.5" marker-end="url(#arr)"/>')
        b.append(f'<line x1="447" y1="{cy}" x2="465" y2="{cy}" stroke="#64748b" stroke-width="1.5" marker-end="url(#arr)"/>')
        b.append(f'<line x1="723" y1="{cy}" x2="741" y2="{cy}" stroke="{ec}" stroke-width="1.6" marker-end="url(#{am})"/>')

    save_and_render("fig2_three_trajectories", w, h, "\n".join(b))


if __name__ == "__main__":
    make_fig1()
    make_fig2()
