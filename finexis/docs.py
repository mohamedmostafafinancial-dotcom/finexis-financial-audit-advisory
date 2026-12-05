"""Document intelligence: import, extraction, classification, validation, duplicate detection, traceability."""
import csv, hashlib, io, os, re, shutil, subprocess, tempfile
from decimal import Decimal
from openpyxl import load_workbook
from .engines import accounting as ac
from .engines.money import D, q2, ZERO

HEADER_ALIASES = {
    "code": ["code", "account code", "account no", "account number", "acc code", "رقم الحساب", "كود الحساب", "الرمز"],
    "name": ["name", "account", "account name", "description", "اسم الحساب", "الحساب", "البيان"],
    "debit": ["debit", "dr", "مدين"],
    "credit": ["credit", "cr", "دائن"],
    "balance": ["balance", "net", "الرصيد"],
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

def parse_trial_balance(data, filename):
    """Return {rows:[{code,name,debit,credit,category,mapping_confidence,source_sheet,source_row}], issues:[]}.
    Every row carries the sheet and the 1-based row number it came from."""
    ext = os.path.splitext(filename)[1].lower()
    sheets = []
    if ext in (".xlsx", ".xlsm"):
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        for ws in wb.worksheets:
            sheets.append((ws.title, [list(r) for r in ws.iter_rows(values_only=True)]))
    elif ext in (".csv", ".txt"):
        text = data.decode("utf-8-sig", "replace")
        sheets.append(("csv", [r for r in csv.reader(io.StringIO(text))]))
    else:
        raise ValueError("trial balance import supports .xlsx and .csv")
    issues, rows = [], []
    for title, grid in sheets:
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
            rows.append({"code": code, "name": str(name or "").strip(), "debit": dr, "credit": cr, "category": cat, "mapping_confidence": conf,
                         "source_sheet": title, "source_row": ri + 1})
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
            txt = "\n".join((p.extract_text() or "") for p in rd.pages)
            if len(txt.strip()) >= 20:
                return txt, f"pdf text layer, {len(rd.pages)} page(s)"
            return ocr_pdf(data)
        if ext == ".docx":
            from docx import Document as Docx
            d = Docx(io.BytesIO(data))
            parts = [p.text for p in d.paragraphs] + [" | ".join(c.text for c in row.cells) for t in d.tables for row in t.rows]
            return "\n".join(parts), "docx paragraphs and tables"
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
    p = subprocess.run(["tesseract", path, "stdout", "-l", "eng"], capture_output=True, text=True, timeout=60)
    return p.stdout, "OCR (English only; Arabic language data is not installed)"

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
    return "\n".join(out), note + f", first {min(len(pdf), 10)} page(s)"

def dataset_fingerprint(rows):
    h = hashlib.sha256()
    for r in sorted(rows, key=lambda r: (r["code"], r["name"])):
        h.update(f"{r['code']}|{r['name']}|{r['debit']}|{r['credit']}\n".encode())
    return h.hexdigest()
