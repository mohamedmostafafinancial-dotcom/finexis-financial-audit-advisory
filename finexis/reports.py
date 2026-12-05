"""Professional report generator: 13 report types, PDF / DOCX / XLSX, Arabic RTL and English LTR, branded."""
import shutil
import html, io, json, os, subprocess, tempfile, shutil
from datetime import date
from decimal import Decimal
from jinja2 import Template
from .engines import accounting as ac, fsa, ifrs, audit as audit_eng, risk as risk_eng
from .engines.money import D, q2
from .glossary import G
from . import calcs

BRAND = "Mohamed Mostafa Financial Consulting"
BRAND_AR = "محمد مصطفى للاستشارات المالية"
DEMO_NOTE = ("DEMONSTRATION DATA – FICTIONAL", "بيانات تجريبية – وهمية")

LINE_AR = {"revenue": "الإيرادات", "cogs": "تكلفة المبيعات", "gross_profit": "مجمل الربح", "opex": "المصروفات التشغيلية", "ebitda": "الأرباح قبل الفوائد والضرائب والإهلاك", "depreciation": "الإهلاك",
 "other_income": "إيرادات أخرى", "ebit": "الربح التشغيلي", "interest": "تكلفة التمويل", "ebt": "الربح قبل الضريبة", "tax": "الضريبة", "net_income": "صافي الدخل", "cash": "النقد",
 "receivables": "الذمم المدينة", "inventory": "المخزون", "other_current_assets": "أصول متداولة أخرى", "current_assets": "إجمالي الأصول المتداولة", "fixed_assets_net": "الأصول الثابتة (صافي)",
 "other_noncurrent_assets": "أصول غير متداولة أخرى", "noncurrent_assets": "إجمالي الأصول غير المتداولة", "total_assets": "إجمالي الأصول", "payables": "الذمم الدائنة",
 "other_current_liabilities": "التزامات متداولة أخرى", "current_liabilities": "إجمالي الالتزامات المتداولة", "debt": "القروض", "noncurrent_liabilities": "إجمالي الالتزامات غير المتداولة",
 "total_liabilities": "إجمالي الالتزامات", "equity": "حقوق الملكية", "total_liabilities_equity": "إجمالي الالتزامات وحقوق الملكية"}
def line_label(k, L):
    return LINE_AR.get(k, k) if L else k.replace("_", " ").capitalize()

KINDS = {
 "independent_financial_analysis": ("Independent Financial Analysis", "التحليل المالي المستقل"),
 "audit_management": ("Audit Management Report", "تقرير إدارة المراجعة"),
 "financial_due_diligence": ("Financial Due Diligence", "الفحص المالي النافي للجهالة"),
 "business_valuation": ("Business Valuation", "تقييم الأعمال"),
 "feasibility_study": ("Feasibility Study", "دراسة الجدوى"),
 "financial_restructuring": ("Financial Restructuring", "إعادة الهيكلة المالية"),
 "working_capital_review": ("Working Capital Review", "مراجعة رأس المال العامل"),
 "cost_analysis": ("Cost Analysis", "تحليل التكاليف"),
 "budget_variance": ("Budget Variance", "انحرافات الموازنة"),
 "financial_risk_assessment": ("Financial Risk Assessment", "تقييم المخاطر المالية"),
 "ifrs_review": ("IFRS Review", "مراجعة المعايير الدولية"),
 "zakat_vat_analysis": ("Zakat and VAT Analysis", "تحليل الزكاة وضريبة القيمة المضافة"),
 "management_advisory": ("Management Advisory Report", "تقرير استشاري للإدارة"),
}
MODEL_PREFIX = {"financial_due_diligence": ["dd_"], "business_valuation": ["val_"], "feasibility_study": ["feas_"], "financial_restructuring": ["rest_"],
                "cost_analysis": ["cost_"], "budget_variance": ["fpa_"], "ifrs_review": ["ifrs_"], "zakat_vat_analysis": ["tax_"]}
T = {
 "cover_for": ("Prepared for", "أعدّ لصالح"), "date": ("Date", "التاريخ"), "toc": ("Table of contents", "فهرس المحتويات"), "exec": ("Executive summary", "الملخص التنفيذي"),
 "method": ("Methodology", "المنهجية"), "assump": ("Assumptions and limitations", "الافتراضات والقيود"), "findings": ("Findings", "النتائج"), "recs": ("Recommendations", "التوصيات"), "appx": ("Appendices", "الملاحق"),
 "no_data": ("No approved trial balance is available for this client. Import and approve data first.", "لا يوجد ميزان مراجعة معتمد لهذا العميل. استورد البيانات واعتمدها أولا."),
 "no_model": ("No saved {k} calculation exists for this client. Run the module and save it first. Nothing has been estimated.", "لا توجد حسابات محفوظة لـ {k} لهذا العميل. شغّل الوحدة واحفظها أولا. لم يتم تقدير أي شيء."),
 "draft": ("DRAFT - not approved", "مسودة - غير معتمدة"), "status_model": ("Source calculation status", "حالة الحساب المصدر"),
 "disclaimer": ("This report is advisory output based on the data and assumptions stated. It is not an audit opinion, assurance conclusion or official tax determination. Professional judgment and review are required before reliance.",
                "هذا التقرير مخرجات استشارية مبنية على البيانات والافتراضات المذكورة. وهو ليس رأي مراجعة ولا استنتاج تأكيد ولا تحديدا ضريبيا رسميا. يلزم الحكم المهني والمراجعة قبل الاعتماد عليه."),
 "ratio": ("Ratio", "النسبة"), "value": ("Value", "القيمة"), "formula": ("Formula", "المعادلة"), "item": ("Item", "البند"), "amount": ("Amount", "المبلغ"),
 "approved": ("approved", "معتمد"), "draftst": ("draft", "مسودة"), "page": ("Page", "صفحة"),
}
def tr(_key, lang, **kw):
    s = T[_key][1 if lang == "ar" else 0]
    return s.format(**kw) if kw else s

def label(key, lang):
    if key in G:
        return G[key][1 if lang == "ar" else 0]
    return key.replace("_", " ")

def flatten(res, lang, max_tables=6):
    """Turn a calculator result into (kv rows, tables) generically."""
    kv, tables = [], []
    def walk(o, path):
        if isinstance(o, dict):
            scal = [(k, v) for k, v in o.items() if not isinstance(v, (dict, list))]
            for k, v in scal:
                kv.append((path + [k], v))
            for k, v in o.items():
                if isinstance(v, (dict, list)):
                    walk(v, path + [k])
        elif isinstance(o, list):
            if o and all(isinstance(x, dict) for x in o):
                cols = [c for c in o[0].keys() if not isinstance(o[0][c], (dict, list))]
                if cols and len(tables) < max_tables:
                    tables.append({"title": " / ".join(label(p, lang) for p in path), "cols": [label(c, lang) for c in cols], "rows": [[x.get(c) for c in cols] for x in o[:60]]})
    walk(res, [])
    return [(" / ".join(label(p, lang) for p in path[-2:]), v) for path, v in kv[:40]], tables

def fmt(v):
    if v is None:
        return "-"
    try:
        d = Decimal(str(v))
        if abs(d) >= 1000:
            return f"{d:,.2f}"
        return f"{d:.4f}".rstrip("0").rstrip(".") if "." in f"{d:.4f}" else str(d)
    except Exception:
        return str(v)

def build(db, kind, client, engagement, lang, datasets, models, wps=None, findings=None, risks=None, demo=False):
    """Assemble the report structure. datasets: [(ds, lines)] approved; models: [ModelRun]."""
    en, ar = KINDS[kind]
    L = 1 if lang == "ar" else 0
    sections, findings_out, recs, assumptions = [], [], [], [DEMO_NOTE[L]] if demo else []
    summary = []
    st = prev = None
    if datasets:
        datasets = sorted(datasets, key=lambda x: x[0].period_end or "")
        def mk(ds, lines):
            return ac.statements([{"code": l.code, "name": l.name, "debit": l.debit, "credit": l.credit, "category": l.category} for l in lines])
        st = mk(*datasets[-1]); prev = mk(*datasets[-2]) if len(datasets) > 1 else None
    chart = None
    if kind in ("independent_financial_analysis", "working_capital_review", "financial_risk_assessment", "management_advisory") or kind in ("audit_management",):
        if st is None:
            sections.append({"h": tr("exec", lang), "p": [tr("no_data", lang)]})
        else:
            rs_ = fsa.ratios(st, prev)
            i = st["income"]
            summary.append(f"{datasets[-1][0].period_label}: " + (f"الإيراد {fmt(i['revenue'])}، صافي الدخل {fmt(i['net_income'])}" if L else f"revenue {fmt(i['revenue'])}, net income {fmt(i['net_income'])}"))
            if kind in ("independent_financial_analysis", "management_advisory"):
                sections.append({"h": "قائمة الدخل" if L else "Income statement", "tables": [{"cols": [tr("item", lang), tr("amount", lang)], "rows": [[line_label(k, L), fmt(v)] for k, v in i.items()]}]})
                sections.append({"h": "المركز المالي" if L else "Balance sheet", "tables": [{"cols": [tr("item", lang), tr("amount", lang)], "rows": [[line_label(k, L), fmt(v)] for k, v in st["balance_sheet"].items()]}]})
            sel = rs_ if kind != "working_capital_review" else [r for r in rs_ if r["key"] in ("current_ratio", "quick_ratio", "dso", "dio", "dpo", "ccc")]
            sections.append({"h": "النسب المالية" if L else "Financial ratios", "tables": [{"cols": [tr("ratio", lang), tr("value", lang), tr("formula", lang)], "rows": [[r["name_ar" if L else "name_en"], fmt(r["value"]) if r["value"] is not None else ("غير قابل للحساب: " if L else "not computable: ") + str(r["note"] or ""), r["formula"]] for r in sel]}]})
            h = fsa.health_assessment(rs_)
            for f in h["flags"]:
                findings_out.append(f["message"])
            if h["flags"]:
                recs.append("مراجعة السيولة وهيكل التمويل مع الإدارة." if L else "Review liquidity and funding structure with management.")
            chart = {"title": "الإيراد وصافي الدخل" if L else "Revenue and net income", "x": [d[0].period_label for d in datasets], "series": {("الإيراد" if L else "Revenue"): [mk(*d)["income"]["revenue"] for d in datasets], ("صافي الدخل" if L else "Net income"): [mk(*d)["income"]["net_income"] for d in datasets]}}
            if len(datasets) < 2:
                assumptions.append("فترة واحدة معتمدة فقط: النسب تستخدم الأرصدة الختامية." if L else "Only one approved period: ratios use closing balances, not averages.")
    if kind == "audit_management":
        wl = wps or []
        sections.append({"h": "أوراق العمل" if L else "Working papers", "tables": [{"cols": ["Type", "Status", "Preparer", "Reviewer"] if not L else ["النوع", "الحالة", "المعد", "المراجع"], "rows": [[w.kind, w.status, (w.data or {}).get("preparer") or "-", (w.data or {}).get("reviewer") or "-"] for w in wl]}]} if wl else {"h": "أوراق العمل" if L else "Working papers", "p": ["لا توجد أوراق عمل." if L else "No working papers exist yet."]})
        cc = audit_eng.completion_check([{"kind": w.kind, "status": w.status} for w in wl])
        sections.append({"h": "جاهزية تقرير الإنجاز" if L else "Completion readiness", "p": [("جاهز" if cc["ready_for_completion_report"] else "غير جاهز: أوراق عمل غير معتمدة") if L else ("Ready" if cc["ready_for_completion_report"] else f"Not ready: {len(cc['open'])} working paper(s) not approved"), cc["opinion"]]})
        fl = findings or []
        if fl:
            sections.append({"h": tr("findings", lang), "tables": [{"cols": ["Title", "Severity", "Status"] if not L else ["العنوان", "الخطورة", "الحالة"], "rows": [[f.title, f.severity, f.status] for f in fl]}]})
            findings_out += [f"{f.title} ({f.severity})" for f in fl]
        summary.append(f"{len(wl)} working papers, {len(fl)} findings; no audit opinion is generated by this system.")
    if kind == "financial_risk_assessment":
        rl = risks or []
        if rl:
            rows = sorted(({"ref": r.ref, "title": r.title, **risk_eng.risk_rating(r.likelihood, r.impact)} for r in rl), key=lambda x: -x["score"])
            sections.append({"h": "سجل المخاطر" if L else "Risk register", "tables": [{"cols": ["Ref", "Risk", "Score", "Rating"], "rows": [[r["ref"], r["title"], r["score"], r["rating"]] for r in rows]}]})
            findings_out += [f"{r['title']} ({r['rating']})" for r in rows if r["rating"] in ("high", "critical")]
    prefixes = MODEL_PREFIX.get(kind, [])
    if kind == "management_advisory":
        prefixes = ["val_", "feas_", "rest_", "dd_", "fpa_"]
    if prefixes:
        found = False
        latest = {}
        for m in sorted(models, key=lambda m: m.created_at):
            if any(m.kind.startswith(p) for p in prefixes):
                latest[m.kind] = m
        for k, m in latest.items():
            found = True
            title = calcs.REG[k][f"title_{'ar' if L else 'en'}"] if k in calcs.REG else k
            kv, tables = flatten(m.outputs.get("result", m.outputs), lang)
            stat = tr("approved", lang) if m.status == "approved" else tr("draftst", lang)
            sec = {"h": title, "p": [f"{tr('status_model', lang)}: {stat} ({m.created_at})"], "kv": [[a, fmt(b)] for a, b in kv if not str(a).endswith("note")], "tables": tables}
            sections.append(sec)
            if m.outputs.get("charts") and chart is None:
                ch = m.outputs["charts"][0]
                chart = {"title": ch["title"], "x": ch["x"], "series": {k2: [D(x) for x in v] for k2, v in ch["series"].items()}}
            if m.status != "approved":
                assumptions.append((f"نتيجة {title} مسودة غير معتمدة" if L else f"{title} result is an unapproved draft"))
            else:
                summary.append(f"{title}: " + ", ".join(f"{a} {fmt(b)}" for a, b in kv[:3]))
        if not found:
            sections.append({"h": tr("exec", lang), "p": [tr("no_model", lang, k=", ".join(prefixes))]})
    if kind == "ifrs_review":
        sections.append({"h": "قائمة الإفصاحات" if L else "Disclosure checklist", "tables": [{"cols": ["Standard", "Checklist"] if not L else ["المعيار", "قائمة الفحص"], "rows": [[s["code"], "; ".join(s["disclosure_checklist"])] for s in ifrs.CATALOG.values()]}]})
        recs.append("استكمال قائمة الإفصاحات مقابل القوائم المالية الفعلية." if L else "Complete the disclosure checklist against the actual financial statements.")
    if kind == "zakat_vat_analysis":
        from .engines import tax
        sections.append({"h": "مصادر المعدلات" if L else "Rate sources", "tables": [{"cols": ["Rate", "Value", "From", "Source"], "rows": [[k, r[-1]["rate"], r[-1]["effective_from"], r[-1]["source"]] for k, r in tax.RATES.items()]}], "p": [tax.RATES_VERIFICATION]})
    method = [("المنهجية: حسابات عشرية دقيقة (Decimal) وفق المعادلات المذكورة في كل قسم. كل رقم قابل للتتبع إلى بيانات معتمدة." if L else "Methodology: exact Decimal arithmetic using the formulas shown in each section. Every figure traces to approved data or a saved calculation record.")]
    if not summary:
        summary.append("لا توجد بيانات معتمدة كافية لملخص رقمي." if L else "There is not enough approved data for a numeric summary.")
    if not recs:
        recs.append("راجع المسودات واعتمدها قبل التسليم للعميل." if L else "Review and approve drafts before client delivery.")
    sections_all = [{"h": tr("exec", lang), "p": summary}] + sections
    return {"kind": kind, "title": ar if L else en, "lang": lang, "client": client.name_ar if (L and client.name_ar) else client.name_en, "brand": BRAND_AR if L else BRAND,
            "date": date.today().isoformat(), "demo": demo, "demo_note": DEMO_NOTE[L], "sections": sections_all, "method": method, "assumptions": assumptions + [tr("disclaimer", lang)],
            "findings": findings_out or (["لا توجد نتائج مسجلة." if L else "No findings recorded."]), "recommendations": recs, "chart": chart,
            "appendix": [("مصادر البيانات: ميزان المراجعة المعتمد وسجلات الحسابات المحفوظة." if L else "Data sources: approved trial balances and saved calculation records.")]}

def svg_chart(ch, w=640, h=260):
    if not ch:
        return ""
    xs = ch["x"]; series = list(ch["series"].items())
    vals = [float(v) for _, vs in series for v in vs]
    lo, hi = min(0, min(vals)), max(vals) if max(vals) > 0 else 1
    pad = 40; n = len(xs); gw = (w - 2 * pad) / max(n, 1); bw = gw / (len(series) + 1)
    colors = ["#0B2545", "#C9A227", "#5B7DB1", "#8A8D91"]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img">']
    def y(v):
        return h - 40 - (float(v) - lo) / (hi - lo or 1) * (h - 80)
    parts.append(f'<line x1="{pad}" y1="{y(0)}" x2="{w - pad}" y2="{y(0)}" stroke="#999"/>')
    for si, (name, vs) in enumerate(series):
        for i, v in enumerate(vs):
            x = pad + i * gw + bw * (si + 0.5)
            top = min(y(v), y(0)); ht = abs(y(v) - y(0))
            parts.append(f'<rect x="{x:.1f}" y="{top:.1f}" width="{bw * 0.9:.1f}" height="{ht:.1f}" fill="{colors[si % 4]}"/>')
    for i, xl in enumerate(xs):
        parts.append(f'<text x="{pad + i * gw + gw / 2:.1f}" y="{h - 20}" font-size="10" text-anchor="middle">{html.escape(str(xl)[:14])}</text>')
    for si, (name, _) in enumerate(series):
        parts.append(f'<rect x="{pad + si * 150}" y="8" width="10" height="10" fill="{colors[si % 4]}"/><text x="{pad + si * 150 + 14}" y="17" font-size="11">{html.escape(str(name))}</text>')
    parts.append("</svg>")
    return "".join(parts)

HTML_T = Template("""<!doctype html><html lang="{{ d.lang }}" dir="{{ 'rtl' if d.lang=='ar' else 'ltr' }}"><head><meta charset="utf-8"><title>{{ d.title }}</title>
<style>
@page { size: A4; margin: 18mm 15mm 18mm 15mm; }
body { font-family: 'Noto Kufi Arabic','DejaVu Sans',Arial,sans-serif; color:#1b2433; font-size:11px; line-height:1.55; }
.cover { page-break-after: always; height: 250mm; background: #0B2545; color: #fff; padding: 40mm 20mm; box-sizing:border-box; }
.cover .brand { color:#C9A227; font-size: 14px; letter-spacing:1px; } .cover h1 { font-size: 30px; margin: 30mm 0 6mm; } .cover h2 { font-weight: 400; color:#e6d8a0; font-size:16px }
.cover .demo { margin-top: 20mm; border:1px solid #C9A227; color:#C9A227; padding:6px 10px; display:inline-block }
h2.sec { color:#0B2545; border-bottom:2px solid #C9A227; padding-bottom:3px; margin-top:20px; page-break-after: avoid; font-size:15px }
table { border-collapse: collapse; width:100%; margin:8px 0 14px; page-break-inside:auto } tr { page-break-inside: avoid }
th { background:#0B2545; color:#fff; font-weight:600; padding:4px 6px; text-align:start; font-size:10px } td { border-bottom:1px solid #d9dde4; padding:3px 6px; font-size:10px; word-break: break-word }
caption { text-align:start; font-weight:600; color:#0B2545; padding:4px 0 }
.toc a { color:#0B2545; text-decoration:none } .toc li { margin:3px 0 } .note { font-size:9.5px; color:#555; background:#f6f3e6; border-inline-start:3px solid #C9A227; padding:6px 8px }
.kv td:first-child { width:45%; color:#333 } .footer { margin-top:24px; font-size:9px; color:#777; border-top:1px solid #ccc; padding-top:6px }
</style></head><body>
<div class="cover"><div class="brand">{{ d.brand }}</div><h1>{{ d.title }}</h1><h2>{{ d.cover_for }}: {{ d.client }}</h2><h2>{{ d.date_label }}: {{ d.date }}</h2>
{% if d.demo %}<div class="demo">{{ d.demo_note }}</div>{% endif %}</div>
<h2 class="sec">{{ d.toc_title }}</h2><ol class="toc">{% for s in d.all_sections %}<li><a href="#s{{ loop.index }}">{{ s.h }}</a></li>{% endfor %}</ol>
{% for s in d.all_sections %}<h2 class="sec" id="s{{ loop.index }}">{{ s.h }}</h2>
{% for p in s.get('p', []) %}<p>{{ p }}</p>{% endfor %}
{% if s.get('kv') %}<table class="kv">{% for a,b in s.kv %}<tr><td>{{ a }}</td><td>{{ b }}</td></tr>{% endfor %}</table>{% endif %}
{% for t in s.get('tables', []) %}<table>{% if t.get('title') %}<caption>{{ t.title }}</caption>{% endif %}<tr>{% for c in t.cols %}<th>{{ c }}</th>{% endfor %}</tr>{% for r in t.rows %}<tr>{% for c in r %}<td>{{ c if c is not none else '-' }}</td>{% endfor %}</tr>{% endfor %}</table>{% endfor %}
{% if s.get('chart') %}{{ s.chart|safe }}{% endif %}{% endfor %}
<div class="footer">{{ d.brand }} | FINEXIS v1.0.0 | {{ d.demo_note if d.demo else '' }}</div></body></html>""")

def structure(d):
    lang = d["lang"]
    secs = list(d["sections"])
    if d.get("chart"):
        secs.append({"h": d["chart"]["title"], "chart": svg_chart(d["chart"])})
    secs += [{"h": tr("method", lang), "p": d["method"]}, {"h": tr("assump", lang), "p": d["assumptions"]},
             {"h": tr("findings", lang), "p": d["findings"]}, {"h": tr("recs", lang), "p": d["recommendations"]}, {"h": tr("appx", lang), "p": d["appendix"]}]
    return secs

def render_html(d):
    lang = d["lang"]
    return HTML_T.render(d={**d, "cover_for": tr("cover_for", lang), "date_label": tr("date", lang), "toc_title": tr("toc", lang), "all_sections": structure(d)})

def render_pdf(d, out_path):
    h = render_html(d)
    tmp = tempfile.mkdtemp()
    try:
        p = os.path.join(tmp, "r.html")
        open(p, "w", encoding="utf-8").write(h)
        cmd = [os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium") or "chromium", "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--no-pdf-header-footer", f"--user-data-dir={tmp}/prof", f"--print-to-pdf={out_path}", "file://" + p]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if not os.path.exists(out_path) or os.path.getsize(out_path) < 1000:
            raise RuntimeError("PDF rendering failed: " + r.stderr[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out_path

def render_docx(d, out_path):
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    rtl = d["lang"] == "ar"
    doc = Document()
    st = doc.styles["Normal"]; st.font.name = "Noto Kufi Arabic" if rtl else "Calibri"; st.font.size = Pt(10)
    st.element.rPr.rFonts.set(qn("w:cs"), "Noto Kufi Arabic")
    def para(text, bold=False, size=None, color=None, align=None, style=None):
        p = doc.add_paragraph(style=style); r = p.add_run(str(text)); r.bold = bold
        if size: r.font.size = Pt(size)
        if color: r.font.color.rgb = RGBColor(*color)
        if rtl:
            pPr = p._p.get_or_add_pPr(); b = OxmlElement("w:bidi"); pPr.append(b); p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            r._r.get_or_add_rPr().append(OxmlElement("w:rtl"))
        return p
    para(d["brand"], True, 14, (0x0B, 0x25, 0x45)); para(d["title"], True, 26, (0x0B, 0x25, 0x45)); para(f"{tr('cover_for', d['lang'])}: {d['client']}", size=13); para(f"{tr('date', d['lang'])}: {d['date']}")
    if d["demo"]:
        para(d["demo_note"], True, 11, (0xC9, 0xA2, 0x27))
    doc.add_page_break()
    para(tr("toc", d["lang"]), True, 14)
    secs = structure(d)
    p = doc.add_paragraph(); run = p.add_run()
    for t, txt in (("begin", None), (None, 'TOC \\o "1-2" \\h \\z \\u'), ("end", None)):
        if t:
            e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), t); run._r.append(e)
        else:
            e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = txt; run._r.append(e)
    for i, s in enumerate(secs, 1):
        para(f"{i}. {s['h']}", style=None)
    doc.add_page_break()
    for s in secs:
        h = doc.add_heading(s["h"], level=1)
        if rtl:
            h._p.get_or_add_pPr().append(OxmlElement("w:bidi")); h.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for t in s.get("p", []):
            para(t)
        if s.get("kv"):
            tb = doc.add_table(rows=0, cols=2); tb.style = "Light Grid Accent 1"
            for a, b in s["kv"]:
                c = tb.add_row().cells; c[0].text = str(a); c[1].text = str(b)
        for t in s.get("tables", []):
            if t.get("title"):
                para(t["title"], True)
            tb = doc.add_table(rows=1, cols=len(t["cols"])); tb.style = "Light Grid Accent 1"
            for j, c in enumerate(t["cols"]):
                tb.rows[0].cells[j].text = str(c)
            for r in t["rows"]:
                cells = tb.add_row().cells
                for j, c in enumerate(r):
                    cells[j].text = "-" if c is None else str(c)
            if rtl:
                tblPr = tb._tbl.tblPr; bv = OxmlElement("w:bidiVisual"); tblPr.append(bv)
        if s.get("chart") is not None and d.get("chart"):
            img = _chart_png(d["chart"])
            if img:
                doc.add_picture(img, width=Inches(6))
    doc.save(out_path)
    return out_path

def _chart_png(ch):
    try:
        import matplotlib; matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7, 3)); n = len(ch["series"]); w = 0.8 / n
        for i, (name, vs) in enumerate(ch["series"].items()):
            ax.bar([x + i * w for x in range(len(ch["x"]))], [float(v) for v in vs], w, color=["#0B2545", "#C9A227", "#5B7DB1"][i % 3], label=f"S{i + 1}")
        ax.set_xticks([x + w * (n - 1) / 2 for x in range(len(ch["x"]))]); ax.set_xticklabels([str(x) for x in ch["x"]], fontsize=7); ax.legend(fontsize=7)
        buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=130, bbox_inches="tight"); plt.close(fig); buf.seek(0)
        return buf
    except Exception:
        return None

def render_xlsx(d, out_path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook(); ws = wb.active; ws.title = "Summary"
    ws.sheet_view.rightToLeft = d["lang"] == "ar"
    ws.append([d["brand"]]); ws.append([d["title"]]); ws.append([d["client"]]); ws.append([d["date"]])
    if d["demo"]:
        ws.append([d["demo_note"]])
    ws["A1"].font = Font(bold=True, size=14, color="0B2545"); ws["A2"].font = Font(bold=True, size=12)
    ws.append([]); [ws.append([x]) for x in structure(d)[0].get("p", [])]
    ws.column_dimensions["A"].width = 60
    used = {"Summary"}
    for k, s in enumerate(structure(d)[1:], 1):
        tabs = s.get("tables", [])
        if not tabs and not s.get("kv"):
            continue
        name = "".join(c for c in s["h"] if c not in '[]:*?/\\')[:28] or f"S{k}"
        while name in used:
            name = name[:25] + f"_{k}"
        used.add(name)
        w = wb.create_sheet(name); w.sheet_view.rightToLeft = d["lang"] == "ar"
        w.append([s["h"]]); w["A1"].font = Font(bold=True, size=12, color="0B2545")
        for a, b in s.get("kv", []):
            w.append([a, b])
        for t in tabs:
            w.append([]); w.append(t["cols"])
            for c in w[w.max_row]:
                c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0B2545")
            for r in t["rows"]:
                w.append(["-" if x is None else x for x in r])
        for col in w.columns:
            w.column_dimensions[col[0].column_letter].width = 28
    wb.save(out_path)
    return out_path
