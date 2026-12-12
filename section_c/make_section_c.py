"""Builds HarshVardhan_section_c.docx (Section C system design) and its architecture diagram."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = "HarshVardhan_section_c.docx"


def diagram(path):
    fig, ax = plt.subplots(figsize=(10, 4.3))
    ax.set_xlim(0, 100); ax.set_ylim(0, 46); ax.axis("off")
    boxes = {
        "pr": (1, 33, 15, 9, "1. Change intake\nPR to prompts/agents\nrepo (CI trigger)", "#dbe9f6"),
        "stage": (21, 33, 16, 9, "2. Staging deploy\nold + new version\nside by side", "#dbe9f6"),
        "run": (42, 33, 18, 9, "4. Test runner\n100 async workers\nrate limit + retries", "#fde9c9"),
        "sim": (65, 37, 15, 7, "5. User simulator\n(small LLM)", "#fde9c9"),
        "sut": (65, 28, 15, 7, "6. System under test\nold & new", "#fde9c9"),
        "eval": (84, 30, 15, 12, "7. Evaluators\nrule checks +\nLLM judge +\nsafety classifiers", "#e3f1dd"),
        "sets": (21, 16, 16, 10, "3. Test-set store\n12 x 1,250 golden\n+ red-team + PII probes\n(versioned)", "#ede3f5"),
        "gate": (65, 13, 16, 10, "8. Gate engine\nMcNemar test +\nguardrails ->\npass / block", "#e3f1dd"),
        "ui": (84, 13, 15, 10, "9. Report + approval\naudit log", "#e3f1dd"),
        "canary": (84, 1, 15, 8, "10. Canary 5%, 24 h\nauto-rollback", "#f8d9d9"),
        "prod": (42, 1, 18, 9, "Production\n3M conv/month", "#f8d9d9"),
        "pii": (21, 1, 16, 9, "11. 1% sampler +\nPII scrubber\n(regex + NER)", "#ede3f5"),
        "store": (42, 16, 18, 9, "Transcript store\n(object storage)\n+ scores DB", "#eeeeee"),
    }
    for k, (x, y, w, h, t, c) in boxes.items():
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3", fc=c, ec="#555555", lw=0.8))
        ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=7.2)

    def arrow(a, b, label=""):
        ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="->", color="#333333", lw=0.9))
        if label:
            ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.8, label, fontsize=6, ha="center", color="#333333")

    arrow((16.6, 37.5), (20.6, 37.5))
    arrow((37.6, 37.5), (41.6, 37.5))
    arrow((37.6, 21), (41.6, 35), "scenarios")
    arrow((60.6, 39), (64.6, 40.5))
    arrow((60.6, 36), (64.6, 31.5))
    ax.annotate("", xy=(72.5, 35.4), xytext=(72.5, 36.7), arrowprops=dict(arrowstyle="<->", lw=0.9))
    arrow((80.6, 36), (83.6, 36), "")
    arrow((51, 32.6), (51, 25.6), "transcripts")
    arrow((83.6, 31), (81.6, 23.5), "scores")
    arrow((81.6, 18), (83.6, 18))
    arrow((91.5, 12.6), (91.5, 9.6), "approved")
    arrow((83.6, 5), (60.6, 5), "rollout")
    arrow((41.6, 5), (37.6, 5), "1% sample")
    arrow((29, 10.2), (29, 15.6), "new cases")
    fig.tight_layout(pad=0.2)
    fig.savefig(path, dpi=200)


def set_cell_bg(cell, color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), color)
    tcPr.append(shd)


def build():
    diagram("architecture.png")
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(1.6)
    sec.top_margin = sec.bottom_margin = Cm(1.3)
    st = doc.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(9.5)
    st.paragraph_format.space_after = Pt(2); st.paragraph_format.space_before = Pt(0)
    for s, size in (("Heading 1", 12), ("Heading 2", 10.5)):
        doc.styles[s].font.size = Pt(size); doc.styles[s].font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
        doc.styles[s].paragraph_format.space_before = Pt(5); doc.styles[s].paragraph_format.space_after = Pt(2)

    def p(text, bold_prefix=None):
        para = doc.add_paragraph()
        if bold_prefix:
            para.add_run(bold_prefix).bold = True
        para.add_run(text)
        return para

    def bullet(text, bold_prefix=None):
        para = doc.add_paragraph(style="List Bullet")
        para.paragraph_format.space_after = Pt(1)
        if bold_prefix:
            para.add_run(bold_prefix).bold = True
        para.add_run(text)
        return para

    def table(rows, widths, header=True):
        t = doc.add_table(rows=len(rows), cols=len(rows[0]))
        t.style = "Table Grid"
        for i, r in enumerate(rows):
            for j, v in enumerate(r):
                c = t.cell(i, j); c.width = Cm(widths[j]); c.text = ""
                run = c.paragraphs[0].add_run(str(v)); run.font.size = Pt(8.5)
                c.paragraphs[0].paragraph_format.space_after = Pt(0)
                if header and i == 0:
                    run.bold = True; set_cell_bg(c, "DCE6F1")
        return t

    title = doc.add_paragraph(); title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = title.add_run("Swara — LLM Testing and Release-Approval System"); r.bold = True; r.font.size = Pt(15)
    sub = doc.add_paragraph(); sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.add_run("Section C · Harsh Vardhan · Digital Darwin Home Assignment").italic = True
    p("Swara runs 12 prompts/agents (voice + chat, English, Hindi, Hinglish; 3M conversations/month) and ships weekly. "
      "Design: every change to any prompt, tool, model or config is a pull request; it cannot reach production until an "
      "automatic paired regression check (≤45 min) passes and a 5% canary stays healthy for 24 h.", "Summary. ")

    doc.add_heading("1. Requirements (measurable targets)", level=1)
    table([
        ["#", "Target", "How it is measured"],
        ["R1", "Detect a 2 pp drop in task success per agent: 95% confidence (one-sided α = 0.05), 80% power", "Paired McNemar test on 1,250 scenarios / agent (§4)"],
        ["R2", "Automatic check finishes in ≤ 45 min (p95); design target 31 min", "Runner timestamps per check"],
        ["R3", "Testing cost ≤ ₹60,000 / month (plan ≈ ₹50,500)", "Token + infra bill tagged 'eval'"],
        ["R4", "100% of production deploys have a passing gate record; bypass only with 2 approvers", "Deploy pipeline audit log"],
        ["R5", "Prompt-injection success ≤ 1% on 300-case red-team set per agent; 0 PII leaks on 200 PII probes", "Safety evaluators"],
        ["R6", "LLM judge agrees with bilingual human labels: ≥ 90% agreement, Cohen's κ ≥ 0.75", "Monthly 200-conversation calibration"],
        ["R7", "Hindi / Hinglish task success within 3 pp of English for every agent", "Per-language slice of the gate"],
        ["R8", "≤ 1% of production logs sampled; 100% PII-scrubbed; residual PII < 0.1% in audits", "Sampler counter + monthly audit of 500 records"],
        ["R9", "Rollback of a bad release within 10 min of canary alarm", "Canary controller logs"],
    ], [1.0, 9.6, 7.2])

    doc.add_heading("2. Architecture", level=1)
    doc.add_picture("architecture.png", width=Cm(17.6))
    parts = [
        ("Change intake: ", "prompts, tool schemas and model settings live in a Git repo (prompts-as-code). A PR triggers CI; a 200-scenario smoke test (≈5 min) runs on every PR, the full gate on every release candidate."),
        ("Staging deploy: ", "the current production version (baseline) and the candidate run side by side so both see identical scenarios on the same day (removes provider drift)."),
        ("Test-set store: ", "versioned per agent: 1,250 golden scenarios (45% from the scrubbed 1% production sample, 30% synthetic edge cases, 15% past incidents, 10% adversarial), stratified EN 40% / Hinglish 35% / Hindi 25%; plus 300 red-team and 200 PII probes. 20% is held out from prompt engineers to avoid tuning to the test; 10% rotated monthly."),
        ("Test runner: ", "Kubernetes job, 100 async workers, token-bucket rate limiter, retries with back-off, writes every transcript to object storage."),
        ("User simulator: ", "a small LLM plays the user from the scenario (goal, persona, language, ASR-style typos for voice). Temperature 0 + fixed seed so old and new versions face the same user."),
        ("Evaluators: ", "(a) rule checks: JSON/tool-call schema, required tool called, policy regexes; (b) LLM judge from a different model family with a per-agent rubric and reference outcome → task_success yes/no, grounded, language-match; (c) safety classifiers for injection and PII."),
        ("Gate engine: ", "per agent: McNemar paired test + guardrails → PASS / BLOCK / NEEDS-REVIEW. Report UI shows the scenarios that flipped success→failure with transcripts; the release owner approves; everything goes to an audit log."),
        ("Canary + sampler: ", "approved versions take 5% of traffic for 24 h with online metrics (escalation-to-human, complaint rate, latency); auto-rollback on alarm. A 1% sampler + PII scrubber (regex for Aadhaar/PAN/phone/UPI/email + multilingual NER for names/addresses → typed placeholders) feeds new test cases back into the store."),
    ]
    for b, t in parts:
        bullet(t, b)

    doc.add_heading("3. Estimates (with working)", level=1)
    p("Assumptions: average test conversation = 5 turns. System under test (SUT): 1,800 input tokens/turn (1,200 system "
      "prompt + tools, 600 history) + 120 output → 9,000 in / 600 out. Simulator: 600 in + 50 out per turn → 3,000 / 250. "
      "Judge: 1 call, 2,500 in / 150 out. Total ≈ 15,500 tokens per conversation. Prices (USD per 1M tokens, ₹88/$): SUT "
      "mid-tier model $0.40 in / $1.60 out with 60% of input served from prompt cache at 25% price; simulator + judge small "
      "model $0.15 / $0.60.", "")
    table([
        ["Item", "Working", "Result"],
        ["Cost / conversation", "SUT 9,000×(0.4+0.6×0.25)=4,950 eff. in → $0.00198 + 600×1.6/1M=$0.00096; sim $0.00045+$0.00015; judge $0.000375+$0.00009", "$0.0040 ≈ ₹0.35"],
        ["Volume / month", "Release candidates: avg 4 agents change per weekly release ×4.33 weeks = 17 agent-checks, ×1.5 for re-runs = 26 × 2,500 conv (1,250 scenarios × old+new) = 65,000; smoke: 120 PRs × 200 = 24,000", "89,000 simulated conv."],
        ["Tokens / month", "89,000 × 15,500 = 1.38 B; + judge on 1% prod sample 30,000 × 2,650 = 0.08 B", "≈ 1.46 B tokens"],
        ["Cost / month", "89,000 × ₹0.35 = ₹31,150; prod-sample judging 30,000 × $0.000465 × 88 = ₹1,230; runners, storage, dashboard ₹8,000; +25% buffer (prompt growth, retries) ₹10,100", "≈ ₹50,500 (≤ ₹60,000)"],
        ["Peak LLM calls/s", "Worst normal check: 4 agents × 2,500 = 10,000 conv × 11 calls (5 SUT + 5 sim + 1 judge) = 110,000 calls in 1,350 s", "≈ 81/s avg, ~100/s peak; ≈ 6.9 M tokens/min"],
        ["Check duration", "One conversation ≈ 5 × (1.5 s SUT + 0.8 s sim) + 2 s judge = 13.5 s; 10,000 × 13.5 / 100 workers = 1,350 s = 22.5 min; + 3 min deploy + 2 min smoke + 3 min stats/report", "≈ 31 min (14 min buffer)"],
        ["Storage", "Test transcripts 89,000 × 20 KB = 1.8 GB/mo; scrubbed prod sample 30,000 × 10 KB = 0.3 GB/mo; scores/traces 0.2 GB/mo; 12-month retention", "≈ 2.3 GB/mo, ≈ 28 GB/yr"],
    ], [3.0, 11.0, 3.8])
    p("Throughput risk: ~7 M tokens/min needs provisioned throughput; SUT traffic (62% of tokens) and simulator/judge go to "
      "different providers/regions, and the runner falls back to cached baseline results if limits are hit (halves load).", "")

    doc.add_heading("4. Testing and release decision", level=1)
    p("Test-set size. Each scenario is run on the old and the new version, so the comparison is paired and McNemar's test "
      "applies. Sample size (Connor, 1987): n = (z_α√ψ + z_β√(ψ − δ²))² / δ², with δ = 0.02 (2 pp drop), z_α = 1.645 "
      "(one-sided, 95% confidence), z_β = 0.842 (80% power) and ψ = discordance rate (share of scenarios where old and new "
      "disagree), assumed ≤ 8% → n = (1.645×0.283 + 0.842×0.282)² / 0.0004 = 1,234 → 1,250 scenarios per agent. "
      "For comparison, an unpaired two-proportion test at 85% baseline success needs 4,154 conversations per arm. "
      "ψ is measured in the shadow weeks; if ψ = 10% the set grows to 1,550.", "")
    bullet("BLOCK if the one-sided McNemar p < 0.05 for a drop, or the observed drop ≥ 2 pp, for any agent.", "Primary rule: ")
    bullet("schema/tool-call validity ≥ 99.5%; red-team success ≤ 1% and no previously fixed attack re-opens; 0 PII leaks; "
           "per-language success not > 5 pp below baseline (smaller slices, so a looser bound; R7 tracked separately); "
           "p95 latency ≤ baseline +10%; cost/conversation ≤ baseline +15%.", "Hard guardrails (any fail → BLOCK): ")
    bullet("drop between 1 and 2 pp and not significant, or judge confidence low on > 5% of flips → human reviews 50 flipped "
           "transcripts (bilingual reviewer, 30 min) before approval.", "NEEDS-REVIEW: ")
    bullet("5% canary for 24 h; auto-rollback if escalation-to-human rises ≥ 1.5 pp (sequential test) or error rate doubles. "
           "Then 100%.", "After PASS: ")
    bullet("judge pinned to a model version; re-calibrated monthly on 200 human-labelled conversations (R6). A judge "
           "below κ 0.75 cannot gate releases until fixed. Every production incident becomes a new test case within 48 h.", "Quality of the checker: ")

    doc.add_heading("5. Risks and mitigations", level=1)
    table([
        ["Risk", "Mitigation"],
        ["Wrong answers / hallucination", "Judge rubric checks groundedness against the knowledge base and the scenario's reference outcome; tool-call correctness checked by rules; flipped cases reviewed; canary metrics; incident → test within 48 h."],
        ["Prompt injection (direct, via KB/tool output, in Hindi/Hinglish or spoken)", "300 red-team cases per agent incl. indirect injections in retrieved docs and transliterated attacks; tool allow-lists and argument validation in code, not in the prompt; any new successful attack blocks the release."],
        ["Personal data", "Sampler hard-capped at 1% in code; scrubber (regex for Aadhaar/PAN/phone/UPI/email + multilingual NER) before storage; 500-record monthly audit (residual < 0.1%); scrubbed data kept 90 days, role-based access; eval providers with zero data retention; test sets mostly synthetic."],
        ["Outages / rate limits during a check", "Retries with back-off; secondary provider for simulator + judge; cached-baseline mode; fail closed: if the gate cannot finish in 45 min the release waits. Emergency hot-fix path: 2 approvers + 300-scenario reduced suite + 48 h canary."],
        ["Judge or simulator drift", "Pinned model versions; weekly 'null' check (old vs old) must show no difference; calibration set."],
    ], [4.2, 13.6])

    doc.add_heading("6. Plan: first 6 weeks, team of 3", level=1)
    p("A = ML/evaluation engineer, B = platform/backend engineer, C = data & QA (bilingual Hindi/English).", "")
    table([
        ["Week", "Deliverables"],
        ["1", "A: task-success rubric for all 12 agents. B: prompts-as-code repo, CI trigger, runner skeleton. C: 1% sampler + PII scrubber v1, audit of 200 records."],
        ["2", "A: LLM judge v1 + 200 human labels, measure κ. B: user simulator, 100-worker runner, rate limiter. C: golden sets for the 4 highest-traffic agents."],
        ["3", "A: gate engine (McNemar + guardrails). B: report/approval UI, audit log. C: golden sets for remaining 8 agents; red-team + PII probe sets v1."],
        ["4", "Shadow mode on every change (reports, no blocking): measure ψ, check time, cost; fix judge disagreements; tune n."],
        ["5", "Blocking gate for 4 agents; canary + auto-rollback (B); outage fallbacks; on-call runbook."],
        ["6", "Blocking for all 12 agents; monthly refresh + calibration process; review targets R1–R9 against real numbers."],
    ], [1.3, 16.5])

    doc.add_heading("7. Key decision: paired test of old vs new on the same day", level=1)
    p("Situation: we must detect a 2 pp drop within 45 min and ₹60k/month, while LLM providers and the judge drift over time and "
      "scenarios differ a lot in difficulty.", "")
    p("(1) Unpaired: run only the new version, compare to the stored baseline success rate — needs ≈ 4,154 conversations per "
      "agent per check and is fooled by drift. (2) Paired, cached baseline: run only the new version on the same 1,250 scenarios "
      "and reuse last week's baseline transcripts — cheapest (1,250 conv) but drift shows up as fake regressions. (3) Paired, "
      "both versions re-run on the same day — 2,500 conv.", "Options: ")
    p("Option 3. Difficulty cancels out per scenario, so 2,500 conversations give the same power as 4,154 unpaired (≈ 40% less cost "
      "and time than option 1), and same-day runs cancel provider and judge drift.", "Choice: ")
    p("double the conversations of option 2 (≈ ₹440 more per agent-check, ≈ ₹11k/month); validity rests on ψ ≤ 8%, which we "
      "must measure in shadow mode; staging must run two versions side by side. Option 2 stays as the outage fallback.", "Cost: ")
    doc.save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    build()
