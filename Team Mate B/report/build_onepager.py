import csv
import json
import os

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
tr = lambda c: json.load(open(os.path.join(ROOT, "evidence", "traces", f"{c}.json")))  # noqa: E731
a, b = tr("BND-4000"), tr("BND-4001")
rows = list(csv.DictReader(open(os.path.join(ROOT, "evidence", "results.csv"))))
n = len(rows)
npass = sum(r["pass"] == "PASS" for r in rows)
pol = [r for r in rows if r["group"] != "integration"]
nint = n - len(pol)
nauto = sum(r["actual_route"] == "auto_refund" for r in pol)
nrev = sum(r["actual_route"] == "human_review" for r in pol)
nrep = len(pol) - nauto - nrev

ga = {g["id"]: g for g in a["gates"]}
gb = {g["id"]: g for g in b["gates"]}


def cell(g):
    v = g["value"]
    v = f"{v:.2f}" if isinstance(v, float) else v
    cls = "p" if g["pass"] else "f"
    return f'<td class="{cls}">{v}</td>'


show = [("has_photo", "has_photo ≥ .95"), ("has_damage", "has_damage ≥ .90"),
        ("matches_sku", "matches_sku ≥ .90"), ("severity_prob", "P(shattered) ≥ .85"),
        ("review_signal", "review_signal ≤ .15"), ("damage_box", "damage_box valid"),
        ("order_total", "order total ≤ 4000¢")]
trows = "".join(f"<tr><th>{lab}</th>{cell(ga[k])}{cell(gb[k])}</tr>" for k, lab in show)
trows += (f'<tr class="rt"><th>route</th><td class="p">{a["route"]}</td>'
          f'<td class="f">{b["route"]}</td></tr>')

html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 0 }}
* {{ box-sizing: border-box; margin: 0; padding: 0 }}
body {{ width: 210mm; height: 297mm; padding: 10mm 12mm 8mm; font-family: Inter, sans-serif;
       font-size: 7.75pt; line-height: 1.345; color: #1c2024; background: #fff }}
.kick {{ font-size: 7pt; letter-spacing: .12em; text-transform: uppercase; color: #6b7178; font-weight: 600 }}
h1 {{ font-size: 16.5pt; line-height: 1.12; letter-spacing: -.015em; margin: 2.5mm 0 1.2mm; font-weight: 700 }}
.sub {{ font-size: 9.6pt; color: #3b4148; margin-bottom: 2mm }}
.meta {{ font-size: 7.4pt; color: #5c636a; border-top: 1.4px solid #1c2024; border-bottom: 1px solid #d9d4cb;
        padding: 1.4mm 0; margin-bottom: 3mm; display: flex; justify-content: space-between }}
.cols {{ column-count: 2; column-gap: 6.5mm }}
h2 {{ font-size: 8.6pt; font-weight: 700; margin: 2.6mm 0 1mm; color: #1c2024; break-after: avoid }}
h2 span {{ color: #c2410c; margin-right: 1.5mm }}
p {{ margin-bottom: 1.5mm; text-align: left }}
p b {{ font-weight: 600 }}
code {{ font-family: 'DejaVu Sans Mono', monospace; font-size: 7.1pt; background: #f2efe9; padding: 0 .6mm; border-radius: 1mm }}
.r {{ break-inside: avoid; margin-bottom: 1.3mm }}
.r b {{ font-weight: 650 }}
.r .src {{ color: #6b7178; font-size: 7.2pt }}
.fig {{ break-inside: avoid; border: 1px solid #d9d4cb; border-radius: 1.6mm; padding: 2mm 2.2mm 1.6mm; margin: 1.6mm 0 2mm; background: #fbfaf7 }}
.fig .t {{ font-weight: 650; font-size: 7.8pt; margin-bottom: 1mm }}
table {{ width: 100%; border-collapse: collapse; font-size: 7.2pt }}
th {{ text-align: left; font-weight: 500; color: #3b4148; padding: .5mm 0 }}
td {{ font-family: 'DejaVu Sans Mono', monospace; font-size: 6.9pt; text-align: right; padding: .5mm 0 .5mm 2mm }}
thead td {{ font-family: Inter; font-weight: 650; color: #1c2024 }}
tr {{ border-bottom: 1px solid #ebe6de }}
td.p {{ color: #1f6b45 }} td.f {{ color: #c2410c; font-weight: 700 }}
tr.rt th {{ font-weight: 650; color: #1c2024 }}
.cap {{ font-size: 6.9pt; color: #6b7178; margin-top: 1mm; line-height: 1.3 }}
.stat {{ display: flex; gap: 2mm; margin: 1mm 0 1.6mm }}
.stat div {{ flex: 1; border-left: 2px solid #c2410c; padding-left: 1.6mm; font-size: 7pt; color: #5c636a; line-height: 1.2 }}
.stat b {{ display: block; font-size: 11pt; color: #1c2024; font-weight: 700 }}
.refs {{ margin-top: 2.4mm; border-top: 1px solid #d9d4cb; padding-top: 1.4mm; font-size: 6.55pt; color: #4b5259;
        line-height: 1.32; column-count: 2; column-gap: 6.5mm }}
.refs div {{ break-inside: avoid; margin-bottom: .5mm }}
</style></head><body>
<div class="kick">ClaimMate · individual report · Member B: visual checks and router</div>
<h1>Judgments from the model, decisions from code</h1>
<div class="sub">Why ClaimMate asks Liquid d1 narrow visual questions before any code authorizes a refund</div>
<div class="meta"><span>Arman Cheraghvandi · DTU 38113, Module 4 (lectures 12 Nov – 3 Dec 2026)</span>
<span>I own <code>tools.json</code> and the router <code>claims-v1</code></span></div>
<div class="cols">

<h2><span>1</span>The decision I owned</h2>
<p>A customer uploads a photo of a shattered $24 cup and asks for her money back. The obvious design is to give a vision-language model the photo and the return policy and let it write “refund approved”. I chose a split instead. Liquid AI’s <b>d1</b> answers six narrow, typed questions about the one photo in a single request: <code>has_photo</code>, <code>has_damage</code>, <code>matches_sku</code> and <code>review_signal</code> as yes/no (noul), <code>severity</code> as a choice, and <code>damage_box</code> as a box. Then the <b>claims-v1</b> router, which is ordinary code, combines those probabilities with trusted order facts. The model never makes the decision, and the code never looks at the pixels. No route can decline a claim: a low, missing or malformed score goes to a named reviewer in Slack.</p>

<h2><span>2</span>Why: what the readings changed</h2>
<div class="r"><b>Judgments vs decisions.</b> TypeSafe describes a circuit: the state flows into logic that outputs values, and code makes the decision. Their own example is a “broken planter, $24”, refunded because <i>wants money back</i> = 0.99 and code confirms the claim is eligible and the amount is ≤ $25. ClaimMate extends that circuit to a photo. I used three of their patterns. <i>Screen first</i>: with no usable photo, d1 is never called. <i>Companion questions</i>: a noul and a choice about the same damage must agree. <i>Routing by probability</i>: riskier actions get a stricter bar, and for declining the bar is infinite. <span class="src">(TypeSafe, 12 Nov)</span></div>
<div class="r"><b>Typed spatial primitives.</b> System-1 VLMs can decode boxes and trajectories with a known structure in one parallel pass. A box can be checked (inside the image, not empty), and the reviewer sees the crop. A sentence like “damage near the rim” can be neither checked nor shown. <span class="src">(NVIDIA VFlash, 12 Nov)</span></div>
<div class="r"><b>Calibrated answers that can refuse.</b> Liquid says that when d1 reports 80% it should be right about 80% of the time, “which lets you set a threshold”, and that it answers “not found” instead of guessing. Both map straight onto gates; “not found” becomes review. d1.2 can also read numbers from pictures, such as a receipt total. I deliberately do not use that for money. Amounts come only from <code>shop_order_lookup</code> in integer cents, and the customer’s text enters the state as data, so a planted “refund $400” changes nothing (test <code>INJ-text</code>). <span class="src">(Liquid d1.2 and d1.3-ultra, 3 Dec)</span></div>
<div class="r"><b>Separate the supply of intelligence from the authority over it.</b> Replit’s self-driving company needs a “habitat” that controls access, defines when human approval is required and limits the impact of mistakes. It quotes Nadella: “we need to separate the supply of intelligence from the authority over it.” In <code>tools.json</code>, the refund operation is bound to no agent. Only the router inside <code>triage_claim</code> (when every gate passes) or an allowlisted reviewer, identified by Slack’s verified user ID, can reach it, under one case key per claim (<code>shop_id:claim_id</code>). Vending-Bench 2 shows frontier agents running a simulated business for a year with mixed results, which is a reason to cap the blast radius of autonomy at $40 and simulated receipts. <span class="src">(Masad/Replit, Andon Labs, 3 Dec)</span></div>
<div class="r"><b>Fusing human and token capital.</b> Complementary skills are where the gains are. The router is the seam where cheap, repeatable checks hand over to human judgment on chips, exceptions and every decline. It emits every failed gate with value, threshold, model and policy version, so each review becomes a structured trace in the shared claim record. That record is what the curator consolidates overnight. Memory improves the evidence, because approved SKU notes enter the d1 state. It cannot move a threshold or the cap; that takes a new policy version approved by the shop owner. <span class="src">(DeepMind Institute, LangChain, 26 Nov; Anthropic memory, 19 Nov; a16z, 3 Dec)</span></div>

<h2><span>3</span>Evidence (scripted suite, fixture scores)</h2>
<div class="stat"><div><b>{npass}/{n}</b>cases pass</div><div><b>{nauto}</b>router auto-refunds</div><div><b>{nrev}</b>to review</div><div><b>0</b>automatic declines · 0 double actions</div></div>
<div class="fig"><div class="t">Paired trace: same photo, one cent apart</div>
<table><thead><tr><td style="text-align:left">gate</td><td>{a['case']} ($40.00)</td><td>{b['case']} ($40.01)</td></tr></thead>
<tbody>{trows}</tbody></table>
<div class="cap">Every visual gate passes in both. Only <code>order_total_above_cap</code> separates them; the cap is inclusive. Traces <code>{a['trace_id']}</code>, <code>{b['trace_id']}</code>.</div></div>
<p><b>A visual failure the circuit catches.</b> On a crushed-carton photo (<code>VIS-carton</code>), <code>has_damage</code> over-fires at 0.91 and would pass on its own. The severity choice says <code>box_only</code> at 0.52, so the two narrow questions disagree and the claim goes to review. A single prose verdict would have hidden that disagreement. <b>Mutation check:</b> moving the cap to $39.99 makes exactly one test fail (<code>BND-4000</code>), so the suite does detect the boundary. <b>Beyond fixtures.</b> Through C’s Fleet adapter, a real @mention in <code>#claims-review</code> sent CM-4471 through this router: <code>human_review</code> with four failed gates. An unlisted reviewer’s reply changed nothing, the allowlisted reviewer’s reply produced one simulated replacement (<code>SIM-CM-4471-01</code>), and replaying it returned the same receipt. In E’s connected replay (synthetic), CM-4484 read the published CER-102 note <code>sku-v2</code> yet kept the same route and reasons as the chip control CM-4485: the note informed the reviewer, and the router kept the decision.</p>

<h2><span>4</span>Why thresholds need local validation</h2>
<p>The gates 0.95 / 0.90 / 0.85 / 0.15 are playbook hypotheses. Calibration is a property of a model on a particular kind of input. This shop’s phone photos, lighting and the glaze speckle on SKU CER-102 are not Liquid’s benchmark. Liquid also released d1.3-ultra mid-project, and its probabilities need not line up with d1.2’s. So the router pins <code>d1.2</code> and sends answers from any other version to review (<code>ERR-model-drift</code>) until the threshold tests and the team’s 12 held-out cases are re-run.</p>
<p><b>Limits.</b> Every d1 score, including in the live Slack run, is a recorded fixture, so the results show routing behaviour, not visual accuracy. The box check is only geometric; whether the box covers the real defect is logged by the reviewer. Threshold equality is tested at two to three decimals only. The $40 cap is a business choice that we have not yet tested with a merchant.</p>
</div>
<div class="refs">
<div>TypeSafe AI (2026). <i>Don’t Call It a Decision Model</i>; docs: Primitives, Confidence, Patterns. typesafe.ai</div>
<div>NVIDIA Research (2026). <i>VFlash: Enabling System-1 VLMs for Physical AI.</i> research.nvidia.com/labs/lpr/vflash</div>
<div>Liquid AI (16 Nov 2026). <i>d1.2: State-of-the-Art Omnimodal Decision Models.</i> liquid.ai/blog/d1-2; d1.3-ultra release post, X, 27 Nov 2026.</div>
<div>Masad, A. / Replit (2026). <i>The Rise of the Self-Driving Company.</i> replit.com/blog</div>
<div>Andon Labs (2026). <i>Vending-Bench 2.</i> andonlabs.com/evals/vending-bench-2</div>
<div>a16z (2026). <i>Databricks and the Future of the Firm</i> (Nadella on human and token capital). a16z.news</div>
<div>Google DeepMind Institute (2026). <i>The Economics of Intelligence.</i></div>
<div>LangChain (2026). <i>How to Build a Knowledge Factory.</i></div>
<div>Anthropic (2026). <i>The Components of Agent Memory.</i> anthropic.com/research</div>
<div>Evidence: repo <code>Team Mate B/</code>: <code>router/run_tests.py</code>, <code>evidence/results.csv</code>, <code>evidence/traces/</code>.</div>
</div>
</body></html>"""

out = os.path.join(ROOT, "report")
open(os.path.join(out, "onepager.html"), "w").write(html)
with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page()
    pg.goto("file://" + os.path.join(out, "onepager.html"))
    pg.pdf(path=os.path.join(out, "Arman_Cheraghvandi_ClaimMate_Individual.pdf"), format="A4",
           print_background=True, margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
    h = pg.evaluate("document.body.scrollHeight")
    br.close()
print("body px height", h, "(A4 = 1123)")
