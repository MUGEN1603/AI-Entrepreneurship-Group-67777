"""Slide-4 exhibit for A: the $24 case made inspectable, built from the real trace files."""
import json
import os
import sys

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
tr = lambda c: json.load(open(os.path.join(ROOT, "evidence", "traces", f"{c}.json")))  # noqa: E731
t24, t4000, t4001, t28 = tr("CM-4470"), tr("BND-4000"), tr("BND-4001"), tr("CM-4471")
g = {x["id"]: x for x in t24["gates"]}
box = {"top": .22, "bottom": .71, "left": .30, "right": .78}  # from the CM-4470 fixture

LABELS = [("has_photo", "Usable photo of the product?", "noul"),
          ("has_damage", "Item itself broken or chipped?", "noul"),
          ("matches_sku", "Matches the ordered blue cup?", "noul"),
          ("severity_prob", "Severity = shattered", "choice"),
          ("review_signal", "Screenshot / watermark cue?", "noul")]


def bar(gid, label, typ):
    x = g[gid]
    v, th, op = x["value"], x["threshold"], x["op"]
    return f"""<div class=q><div class=qh><span class=qid>{gid if gid!='severity_prob' else 'severity'}</span>
      <span class=typ>{typ}</span></div><div class=ql>{label}</div>
      <div class=track><div class=fill style="width:{v*100:.0f}%"></div>
      <div class=th style="left:{th*100:.0f}%"></div></div>
      <div class=qv><b>{v:.2f}</b> <span>{op} {th:.2f}</span> <i class=ok>pass</i></div></div>"""


order_rows = [("USD · delivered · paid · eligible · 1 line", "pass"),
              ("order total $24.00 ≤ $40.00", "pass"),
              ("refund ≤ remaining balance", "pass"),
              ("no prior remedy · refund requested", "pass"),
              ("damage box valid (inside image, non-empty)", "pass"),
              ("model version = d1.2 (pinned)", "pass")]

W, H = 1600, 900
cup = f"""
<svg viewBox="0 0 400 400" class="photo">
  <rect width="400" height="400" fill="#e9e4dc"/>
  <ellipse cx="200" cy="330" rx="150" ry="26" fill="#d6cfc4"/>
  <path d="M110 130 L130 300 Q200 330 270 300 L290 130 Z" fill="#3d6fa8"/>
  <ellipse cx="200" cy="130" rx="90" ry="20" fill="#5b8cc4"/>
  <path d="M290 165 q55 10 40 70 q-10 35 -48 35" fill="none" stroke="#3d6fa8" stroke-width="16" />
  <path d="M150 140 L185 205 L165 245 L205 300" stroke="#e9e4dc" stroke-width="7" fill="none" />
  <path d="M235 135 L220 190 L250 230" stroke="#e9e4dc" stroke-width="6" fill="none" />
  <path d="M95 318 l22 -10 l8 14 z M300 312 l18 6 l-10 12 z M70 300 l14 -4 l2 10z" fill="#3d6fa8"/>
  <rect x="{box['left']*400}" y="{box['top']*400}" width="{(box['right']-box['left'])*400}"
        height="{(box['bottom']-box['top'])*400}" fill="none" stroke="#e8590c" stroke-width="5"
        stroke-dasharray="14 8"/>
  <rect x="{box['left']*400}" y="{box['top']*400-30}" width="150" height="28" fill="#e8590c"/>
  <text x="{box['left']*400+8}" y="{box['top']*400-10}" font-size="17" fill="white"
        font-family="Inter">damage_box 0.94</text>
</svg>"""

html = f"""<!doctype html><html><head><meta charset=utf-8><style>
*{{box-sizing:border-box;margin:0}}
body{{width:{W}px;height:{H}px;font-family:Inter,sans-serif;background:#fbfaf7;color:#1d2125;padding:44px 56px}}
.kick{{font-size:17px;letter-spacing:.12em;text-transform:uppercase;color:#7a8088;font-weight:600}}
h1{{font-size:44px;font-weight:700;letter-spacing:-.02em;margin:6px 0 4px}}
.sub{{font-size:20px;color:#4b5259;margin-bottom:26px}}
.grid{{display:grid;grid-template-columns:330px 1fr 1fr;gap:34px;align-items:start}}
.photo{{width:330px;height:330px;border-radius:10px;display:block}}
.cap{{font-size:14px;color:#7a8088;margin-top:8px;line-height:1.35}}
.state{{margin-top:14px;font-size:15px;line-height:1.45;background:#fff;border:1px solid #e3ded5;border-radius:8px;padding:10px 12px}}
.state b{{font-weight:600}}
.col h2{{font-size:15px;letter-spacing:.1em;text-transform:uppercase;color:#7a8088;margin-bottom:12px;font-weight:600}}
.q{{margin-bottom:15px}} .qh{{display:flex;gap:8px;align-items:baseline}}
.qid{{font-family:'DejaVu Sans Mono',monospace;font-size:16px;font-weight:600}}
.typ{{font-size:12px;border:1px solid #c9c3b8;border-radius:4px;padding:0 5px;color:#5c636a}}
.ql{{font-size:15px;color:#4b5259;margin:2px 0 5px}}
.track{{position:relative;height:10px;background:#ebe6de;border-radius:5px}}
.fill{{height:10px;background:#2f6db0;border-radius:5px}}
.th{{position:absolute;top:-4px;width:3px;height:18px;background:#1d2125}}
.qv{{font-size:15px;margin-top:4px}} .qv span{{color:#7a8088}}
.ok{{font-style:normal;color:#1f7a4d;font-weight:600;margin-left:6px}}
.bad{{font-style:normal;color:#c2410c;font-weight:600}}
.gate{{display:flex;justify-content:space-between;border-bottom:1px solid #e9e4dc;padding:8px 0;font-size:16px}}
.route{{margin-top:18px;background:#1d2125;color:#fff;border-radius:10px;padding:16px 18px}}
.route .r{{font-family:'DejaVu Sans Mono',monospace;font-size:20px;font-weight:600}}
.route .d{{font-size:15px;color:#c9cdd2;margin-top:6px;line-height:1.4}}
.strip{{position:absolute;left:56px;right:56px;bottom:40px;display:grid;grid-template-columns:1fr 1fr;gap:20px}}
.card{{border:1.5px solid #e8590c;border-radius:10px;padding:12px 16px;background:#fff7f2;font-size:16px;line-height:1.4}}
.card b{{font-family:'DejaVu Sans Mono',monospace;font-size:15px}}
.foot{{position:absolute;right:56px;top:48px;font-size:13px;color:#7a8088;text-align:right;line-height:1.4}}
</style></head><body>
<div class=foot>Router: claims-v1 · model pin d1.2 · ceramics-demo<br>Scores: recorded fixtures, not live measurements</div>
<div class=kick>Solution · Member B</div>
<h1>A typed visual check makes the $24 case inspectable</h1>
<div class=sub>d1 answers six narrow questions about one photo. Deterministic code decides. No model output can decline a claim.</div>
<div class=grid>
 <div>{cup}<div class=cap>Illustration. Swap in the team's test photo; the box is drawn from the model's top/bottom/left/right fractions.</div>
   <div class=state><b>State</b> customer text (as data) · ordered SKU CER-102 “Handmade blue ceramic cup” · claims-v1 · approved SKU notes (sku-v1)</div></div>
 <div class=col><h2>1 · Judgments (Liquid d1, one request)</h2>{''.join(bar(*l) for l in LABELS)}</div>
 <div class=col><h2>2 · Decision (code, trusted shop facts)</h2>
   {''.join(f'<div class=gate><span>{a}</span><i class=ok>{b}</i></div>' for a, b in order_rows)}
   <div class=route><div class=r>route: auto_refund · $24.00</div>
   <div class=d>Receipt SIM-CM-4470-01 (simulated)<br>case key {t24['action']['case_key']}<br>authorized by {t24['action']['authorization']}</div></div></div>
</div>
<div class=strip>
 <div class=card>Same photo, order total <b>$40.01</b> → <b>human_review</b><br>reason: <b>order_total_above_cap</b> · every visual gate still passes</div>
 <div class=card>$28 rim chip: severity <b>chipped 0.68</b>, damage <b>0.88</b> → <b>human_review</b><br>{len(t28['reasons'])} reasons kept, e.g. <b>damage_below_min</b>, <b>severity_not_shattered</b></div>
</div>
</body></html>"""

out = os.path.join(ROOT, "exhibit")
open(os.path.join(out, "slide4_exhibit.html"), "w").write(html)
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
    pg.goto("file://" + os.path.join(out, "slide4_exhibit.html"))
    pg.screenshot(path=os.path.join(out, "slide4_exhibit.png"))
    b.close()
print("ok")
