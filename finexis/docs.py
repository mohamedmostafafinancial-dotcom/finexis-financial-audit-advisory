"""Document intelligence: import, extraction, classification, validation, duplicate detection, traceability."""
import csv, hashlib, io, os, re, shutil, subprocess, tempfile
from decimal import Decimal
from openpyxl import load_workbook
from .engines import accounting as ac
from .engines.money import D, q2, ZERO

HEADER_ALIASES = {
    "code": ["code", "account code", "account no", "account number", "acc code", "رقم الحساب", "كود الحساب", "الرمز"],
    "name": ["name", "account", "account name", "description", "اسم الحساب", "الحساب", "البيان"],
    "debit": ["debit", "dr", "مدين", "closing debit", "الرصيد مدين"],
    "credit": ["credit", "cr", "دائن", "closing credit", "الرصيد دائن"],
    "balance": ["balance", "net", "الرصيد", "closing balance", "closing", "الرصيد الختامي"],
    "opening": ["opening balance", "opening", "الرصيد الافتتاحي", "رصيد أول المدة"],
    "mov_debit": ["movement debit", "period debit", "debit movement", "حركة مدين", "مدين الفترة"],
    "mov_credit": ["movement credit", "period credit", "credit movement", "حركة دائن", "دائن الفترة"],
}

def sha256(b):
    return hashlib.sha256(b).hexdigest()

def _norm(v):
    return re.sub(r"\s+", " ", str(v or "").strip().lower())

def _find_header(rows):
    for idx, row in enumerate(rows[:30]):
        cells = [_norm(c) for c in row]
        found = {}
        for key, aliases in HEADER_ALIASES.items():
            for ci, c in enumerate(cells):
                if c in aliases and key not in found:
                    found[key] = ci
        if "name" in found and (("debit" in found and "credit" in found) or "balance" in found):
            return idx, found
    return None, None

def preview_columns(data, filename, sheet=None):
    """For manual column mapping: sheet names, the auto-detected header row and columns, and the first rows of the grid."""
    ext = os.path.splitext(filename)[1].lower(); sheets = _read_sheets(data, ext)
    out = []
    for title, grid in sheets:
        if sheet and title != sheet: continue
        hidx, cols = _find_header(grid)
        out.append({"sheet": title, "detected_header_row": None if hidx is None else hidx + 1, "detected_columns": cols, "rows": [[("" if c is None else str(c)) for c in r] for r in grid[:12]]})
    return out

def _read_sheets(data, ext):
    sheets = []
    if ext in (".xlsx", ".xlsm"):
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        for ws in wb.worksheets:
            sheets.append((ws.title, [list(r) for r in ws.iter_rows(values_only=True)]))
    elif ext == ".xls":
        import xlrd
        bk = xlrd.open_workbook(file_contents=data)
        for sh in bk.sheets():
            sheets.append((sh.name, [sh.row_values(r) for r in range(sh.nrows)]))
    elif ext in (".csv", ".txt"):
        text = data.decode("utf-8-sig", "replace")
        sheets.append(("csv", [r for r in csv.reader(io.StringIO(text))]))
    else:
        raise ValueError("trial balance import supports .xlsx, .xls and .csv")
    return sheets

def parse_trial_balance(data, filename, column_map=None):
    """Return {rows:[{code,name,debit,credit,category,mapping_confidence,source_sheet,source_row}], issues:[]}.
    Every row carries the sheet and the 1-based row number it came from."""
    ext = os.path.splitext(filename)[1].lower()
    sheets = _read_sheets(data, ext)
    issues, rows = [], []
    cm = column_map or {}
    for title, grid in sheets:
        if cm.get("sheet") and title != cm["sheet"]:
            continue
        if cm:
            hidx = int(cm.get("header_row", 1)) - 1
            hdr = [_norm(c) for c in (grid[hidx] if 0 <= hidx < len(grid) else [])]
            cols = {}
            for k in ("code", "name", "debit", "credit", "balance", "opening", "mov_debit", "mov_credit"):
                v = cm.get(k)
                if v in (None, ""): continue
                if isinstance(v, int) or str(v).isdigit(): cols[k] = int(v)
                elif _norm(v) in hdr: cols[k] = hdr.index(_norm(v))
                else: raise ValueError(f"column {v!r} not found in header row {hidx + 1}")
            if "name" not in cols or not (("debit" in cols and "credit" in cols) or "balance" in cols):
                raise ValueError("manual mapping needs the name column and either debit and credit or balance")
        else:
            hidx, cols = _find_header(grid)
        if hidx is None:
            issues.append({"sheet": title, "severity": "info", "issue": "no trial balance header found, sheet skipped"})
            continue
        for ri in range(hidx + 1, len(grid)):
            r = grid[ri]
            name = r[cols["name"]] if cols["name"] < len(r) else None
            if name in (None, "") and all(c in (None, "") for c in r):
                continue
            code0 = r[cols["code"]] if cols.get("code") is not None and cols["code"] < len(r) else None
            if str(name or "").strip().lower() in ("total", "totals", "الإجمالي", "المجموع") or str(code0 or "").strip().lower() in ("total", "totals", "الإجمالي", "المجموع"):
                continue
            try:
                if "debit" in cols:
                    dr, cr = D(r[cols["debit"]] if cols["debit"] < len(r) else 0), D(r[cols["credit"]] if cols["credit"] < len(r) else 0)
                else:
                    b = D(r[cols["balance"]]); dr, cr = (b, ZERO) if b >= 0 else (ZERO, -b)
            except ValueError as e:
                issues.append({"sheet": title, "row": ri + 1, "severity": "error", "issue": f"amount not numeric ({e})"})
                continue
            code = str(r[cols["code"]]).strip() if "code" in cols and cols["code"] < len(r) and r[cols["code"]] is not None else ""
            cat, conf = ac.auto_map(code, str(name or ""))
            rec = {"code": code, "name": str(name or "").strip(), "debit": dr, "credit": cr, "category": cat, "mapping_confidence": conf, "source_sheet": title, "source_row": ri + 1}
            if "opening" in cols or "mov_debit" in cols:
                try:
                    g = lambda k: D(r[cols[k]] if k in cols and cols[k] < len(r) else 0)
                    rec.update(opening=g("opening"), mov_debit=g("mov_debit"), mov_credit=g("mov_credit"))
                except ValueError as e:
                    issues.append({"sheet": title, "row": ri + 1, "severity": "error", "issue": f"opening/movement not numeric ({e})"})
            rows.append(rec)
    return {"rows": rows, "issues": issues}

def validate_rows(rows):
    """Data validation + duplicate detection on parsed rows. Returns issues and summary. Nothing is approved here."""
    issues = []
    tb = ac.trial_balance(rows)
    if not tb["balanced"]:
        issues.append({"severity": "error", "issue": f"trial balance is out of balance by {tb['difference']}"})
    seen = {}
    for r in rows:
        key = (r["code"], r["name"].lower())
        if r["code"] and key in seen:
            issues.append({"severity": "warning", "issue": f"duplicate account {r['code']} {r['name']}", "rows": [seen[key], r["source_row"]]})
        seen[key] = r["source_row"]
        if r["debit"] > 0 and r["credit"] > 0:
            issues.append({"severity": "warning", "issue": f"row {r['source_row']} has both debit and credit"})
        if not r["code"]:
            issues.append({"severity": "info", "issue": f"row {r['source_row']} has no account code"})
    for r in rows:
        if r.get("opening") is not None and (r.get("mov_debit") is not None):
            exp = D(r["opening"]) + D(r["mov_debit"]) - D(r["mov_credit"]); got = D(r["debit"]) - D(r["credit"])
            if q2(exp) != q2(got):
                issues.append({"severity": "error", "issue": f"row {r['source_row']} {r['code']}: opening {q2(r['opening'])} + debits {q2(r['mov_debit'])} - credits {q2(r['mov_credit'])} = {q2(exp)} but closing is {q2(got)}", "rows": [r["source_row"]]})
    if any(r.get("opening") is not None for r in rows):
        od = sum((D(r.get("opening")) for r in rows), ZERO)
        if q2(od) != 0:
            issues.append({"severity": "error", "issue": f"opening balances do not sum to zero (difference {q2(od)})"})
    from .engines.statements2 import SUSPENSE_WORDS
    for r in rows:
        if any(w in r["name"].lower() for w in SUSPENSE_WORDS):
            issues.append({"severity": "warning", "issue": f"suspense/clearing account {r['code']} {r['name']} carries {q2(D(r['debit']) - D(r['credit']))}: investigate and clear before finalising", "rows": [r["source_row"]]})
    low = [r["source_row"] for r in rows if r["mapping_confidence"] == "low"]
    if low:
        issues.append({"severity": "warning", "issue": f"{len(low)} account(s) mapped by code only (low confidence), review mapping", "rows": low})
    if not rows:
        issues.append({"severity": "error", "issue": "no rows imported"})
    return {"summary": tb, "issues": issues, "has_errors": any(i["severity"] == "error" for i in issues)}

CLASS_KEYWORDS = [
    ("trial_balance", ["trial balance", "ميزان المراجعة"]), ("bank_statement", ["bank statement", "كشف حساب", "iban"]),
    ("invoice", ["tax invoice", "فاتورة ضريبية", "invoice no"]), ("contract", ["agreement", "contract", "عقد"]),
    ("financial_statements", ["statement of financial position", "balance sheet", "قائمة المركز المالي", "statement of profit"]),
    ("vat_return", ["vat return", "إقرار ضريبة القيمة المضافة"]), ("zakat_return", ["zakat return", "الإقرار الزكوي"]),
    ("engagement_letter", ["engagement letter", "خطاب ارتباط"]),
]

def classify(filename, text=""):
    blob = (filename + " " + (text or "")[:5000]).lower()
    for cls, kws in CLASS_KEYWORDS:
        if any(k in blob for k in kws):
            return cls
    return "unclassified"

def extract_text(data, filename):
    """Returns (text, note). PDF text layer first, OCR (English) for scanned pages/images. Arabic OCR is not installed."""
    ext = os.path.splitext(filename)[1].lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            rd = PdfReader(io.BytesIO(data))
            txt = "\f".join((p.extract_text() or "") for p in rd.pages)
            if len(txt.strip()) >= 20:
                return txt, f"pdf text layer, {len(rd.pages)} page(s)"
            return ocr_pdf(data)
        if ext == ".docx":
            from docx import Document as Docx
            d = Docx(io.BytesIO(data))
            parts = [p.text for p in d.paragraphs] + [" | ".join(c.text for c in row.cells) for t in d.tables for row in t.rows]
            return "\n".join(parts), "docx paragraphs and tables"
        if ext == ".xls":
            import xlrd
            bk = xlrd.open_workbook(file_contents=data)
            return "\n".join(f"[{sh.name}] " + " | ".join(str(c) for c in sh.row_values(r) if c not in ("", None)) for sh in bk.sheets() for r in range(sh.nrows)), "xls cells"
        if ext in (".xlsx", ".xlsm"):
            wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
            return "\n".join(f"[{ws.title}] " + " | ".join(str(c) for c in row if c is not None) for ws in wb.worksheets for row in ws.iter_rows(values_only=True)), "xlsx cells"
        if ext in (".csv", ".txt"):
            return data.decode("utf-8-sig", "replace"), "plain text"
        if ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
            return ocr_image(data, ext)
    except Exception as e:
        return "", f"extraction failed: {type(e).__name__}"
    return "", "unsupported type"

def _tesseract(path):
    if not shutil.which("tesseract"):
        return "", "OCR engine not installed"
    langs = ocr_langs()
    cmd = ["tesseract", path, "stdout", "-l", "+".join(langs)]
    if os.environ.get("FINEXIS_TESSDATA"):
        cmd += ["--tessdata-dir", os.environ["FINEXIS_TESSDATA"]]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return p.stdout, "OCR (" + "+".join(langs) + ("; Arabic language data not installed, Arabic text will not be read" if "ara" not in langs else "") + ")"

_LANGS = None
def ocr_langs():
    """English always; Arabic when ara.traineddata is installed (set FINEXIS_TESSDATA to its folder)."""
    global _LANGS
    if _LANGS is None:
        cmd = ["tesseract", "--list-langs"] + (["--tessdata-dir", os.environ["FINEXIS_TESSDATA"]] if os.environ.get("FINEXIS_TESSDATA") else [])
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.split()
        except Exception:
            out = []
        _LANGS = [l for l in ("ara", "eng") if l in out] or ["eng"]
    return _LANGS

def ocr_image(data, ext):
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as f:
        f.write(data); path = f.name
    try:
        return _tesseract(path)
    finally:
        os.unlink(path)

def ocr_pdf(data):
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(data)
    out = []
    for i in range(min(len(pdf), 10)):
        img = pdf[i].render(scale=2).to_pil()
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            img.save(f.name); path = f.name
        try:
            t, note = _tesseract(path); out.append(t)
        finally:
            os.unlink(path)
    return "\f".join(out), note + f", first {min(len(pdf), 10)} page(s)"

def dataset_fingerprint(rows):
    h = hashlib.sha256()
    for r in sorted(rows, key=lambda r: (r["code"], r["name"])):
        h.update(f"{r['code']}|{r['name']}|{r['debit']}|{r['credit']}\n".encode())
    return h.hexdigest()


# ---------------------------------------------------------------- field extraction (suggestions only; a person verifies before use)
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
NUM = r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?"

def extract_fields(text):
    """Rule-based extraction for Arabic and English invoices and similar documents. Returns [{field, value, confidence, page}].
    Confidence is a heuristic: 90 when a label sits next to the value, 60 for an unlabelled pattern match. Never used without human verification."""
    out = []
    for pi, page in enumerate((text or "").translate(AR_DIGITS).split("\f"), 1):
        def add(field, value, conf):
            v = value.strip(" :-\t")
            if v and not any(o["field"] == field and o["value"] == v and o["page"] == pi for o in out):
                out.append({"field": field, "value": v[:300], "confidence": conf, "page": pi})
        for m in re.finditer(r"(?:invoice\s*(?:no|number|#)|doc(?:ument)?\s*(?:no|number)|رقم\s*الفاتورة|رقم\s*المستند)\s*[:.#-]?\s*([A-Za-z0-9][A-Za-z0-9\-/]{2,30})", page, re.I):
            add("document_number", m.group(1), 90)
        for m in re.finditer(r"\b(\d{4}-\d{2}-\d{2})\b|\b(\d{1,2}[/-]\d{1,2}[/-]\d{4})\b", page):
            add("date", m.group(1) or m.group(2), 75)
        for m in re.finditer(r"(?:grand\s*total|total\s*amount|amount\s*due|total|الإجمالي|الاجمالي|المجموع|المبلغ\s*الإجمالي)\s*(?:\(?(?:SAR|SR|ر\.?س)\)?)?\s*[:=]?\s*(" + NUM + ")", page, re.I):
            add("amount", m.group(1).replace(",", ""), 85)
        for m in re.finditer(r"(?:vat|tax|ضريبة\s*القيمة\s*المضافة|الضريبة)\s*(?:amount|مبلغ)?\s*(?:\(\d+%?\)|\d+%)?\s*[:=]?\s*(" + NUM + ")", page, re.I):
            add("tax_amount", m.group(1).replace(",", ""), 80)
        for m in re.finditer(r"\b(3\d{13}3)\b", page):
            lab = re.search(r"(vat|tax|ضريب|الرقم\s*الضريبي)", page[max(0, m.start() - 40):m.start()], re.I)
            add("vat_number", m.group(1), 90 if lab else 60)
        for m in re.finditer(r"(?:\bCR\b|commercial\s*registration|c\.?r\.?\s*no|السجل\s*التجاري)\s*(?:no\.?|number|رقم)?\s*[:.#-]?\s*(\d{10})\b", page, re.I):
            add("commercial_registration", m.group(1), 90)
        for m in re.finditer(r"(?:supplier|vendor|seller|المورد|البائع)\s*[:\-]\s*([^\n|]{3,80})", page, re.I):
            add("supplier_name", m.group(1), 85)
        for m in re.finditer(r"(?:customer|buyer|bill\s*to|client|العميل|المشتري)\s*[:\-]\s*([^\n|]{3,80})", page, re.I):
            add("customer_name", m.group(1), 85)
        for m in re.finditer(r"^\s*(.{3,60}?)\s+(\d+(?:\.\d+)?)\s*[x×*]\s*(" + NUM + r")\s*=?\s*(" + NUM + r")\s*$", page, re.M):
            q, p_, t_ = D(m.group(2)), D(m.group(3).replace(",", "")), D(m.group(4).replace(",", ""))
            add("invoice_line", f"{m.group(1).strip()} | qty {m.group(2)} | unit {m.group(3)} | total {m.group(4)}" + ("" if q * p_ == t_ else " | CHECK: qty x unit differs from total"), 80 if q * p_ == t_ else 50)
    return out
