"""Saudi tax and Zakat: configurable, dated rates with official source references.
Outputs are analysis only and not official determinations; verify with a licensed professional / ZATCA."""
import base64, re
from datetime import date
from xml.etree import ElementTree as ET
from .money import D, q2, ZERO, safe_div

SRC_VAT = "https://zatca.gov.sa/en/RulesRegulations/VAT/Pages/About-Vat.aspx"
SRC_WHT = "https://zatca.gov.sa/en/HelpCenter/guidelines/Documents/General-Guideline-for-Withholding-Tax-In-accordance-with-the-provisions-of-the-Income-Tax-Law-and-its-Implementing-Regulations.pdf"
SRC_ZAKAT = "https://zatca.gov.sa/en/RulesRegulations/Documents/ZAKAT%20COLLECTION.pdf"

# Each entry: rate (decimal), effective_from (ISO date), source, note. Admins may add dated rows; the latest effective row <= the transaction date applies.
RATES = {
    "vat_standard": [
        {"rate": "0.05", "effective_from": "2018-01-01", "source": SRC_VAT, "note": "VAT introduced at 5%"},
        {"rate": "0.15", "effective_from": "2020-07-01", "source": SRC_VAT, "note": "VAT raised to 15% on 1 July 2020"},
    ],
    "zakat": [{"rate": "0.025", "effective_from": "2019-03-13", "source": SRC_ZAKAT, "note": "2.5% of the zakat base (Article 15 of the 1445H regulation; same rate earlier regulation). Hijri-year basis; Gregorian fiscal years are prorated by days / 354 (verify per taxpayer)."}],
    "wht_management_fees": [{"rate": "0.20", "effective_from": "2004-07-01", "source": SRC_WHT, "note": "Management fees to non-residents"}],
    "wht_royalties": [{"rate": "0.15", "effective_from": "2004-07-01", "source": SRC_WHT, "note": "Royalties"}],
    "wht_dividends": [{"rate": "0.05", "effective_from": "2004-07-01", "source": SRC_WHT, "note": "Dividends"}],
    "wht_rent": [{"rate": "0.05", "effective_from": "2004-07-01", "source": SRC_WHT, "note": "Rent"}],
    "wht_loan_interest": [{"rate": "0.05", "effective_from": "2004-07-01", "source": SRC_WHT, "note": "Loan returns"}],
    "wht_insurance": [{"rate": "0.05", "effective_from": "2004-07-01", "source": SRC_WHT, "note": "Insurance / reinsurance premiums"}],
    "wht_technical_consulting": [{"rate": "0.05", "effective_from": "2004-07-01", "source": SRC_WHT, "note": "Technical and consulting services"}],
    "wht_air_sea_freight_tickets": [{"rate": "0.05", "effective_from": "2004-07-01", "source": SRC_WHT, "note": "Air tickets, air or sea freight"}],
    "wht_telecom": [{"rate": "0.05", "effective_from": "2004-07-01", "source": SRC_WHT, "note": "International telecommunications"}],
    "wht_other": [{"rate": "0.15", "effective_from": "2004-07-01", "source": SRC_WHT, "note": "Other payments"}],
}
RATES_VERIFICATION = ("Rates were checked against the ZATCA pages listed in 'source' on 2026-12-05 (web). "
                      "The WHT effective dates are the year the current structure was introduced and are marked as approximate; confirm before reliance.")


def rate_on(kind, on_date, table=None):
    t = (table or RATES).get(kind)
    if not t:
        raise ValueError(f"unknown rate kind {kind}")
    d = on_date if isinstance(on_date, date) else date.fromisoformat(on_date)
    eligible = [r for r in t if date.fromisoformat(r["effective_from"]) <= d]
    if not eligible:
        raise ValueError(f"no {kind} rate effective on {d}")
    r = max(eligible, key=lambda r: r["effective_from"])
    return {**r, "rate": D(r["rate"])}


# ---------- VAT ----------
def vat_amount(net, on_date):
    r = rate_on("vat_standard", on_date)
    return {"net": q2(net), "rate": r["rate"], "vat": q2(D(net) * r["rate"]), "gross": q2(D(net) * (1 + r["rate"])), "source": r["source"]}


def vat_reconciliation(sales, purchases, return_filed=None, gl_output=None, gl_input=None):
    """sales/purchases: [{id, date, net, vat, vat_rate_class: standard|zero|exempt}]. Recomputes expected VAT per document,
    compares with recorded VAT, then (optionally) with the filed return and the GL balances."""
    exc, out_vat, in_vat = [], ZERO, ZERO
    def scan(rows, side):
        tot = ZERO
        for r in rows:
            cls = r.get("vat_rate_class", "standard")
            exp = q2(D(r["net"]) * rate_on("vat_standard", r["date"])["rate"]) if cls == "standard" else ZERO
            rec = q2(r["vat"])
            if abs(exp - rec) > D("0.01"):
                exc.append({"side": side, "id": r["id"], "expected_vat": exp, "recorded_vat": rec, "difference": rec - exp, "issue": "VAT differs from net x rate"})
            tot += rec
        return tot
    out_vat, in_vat = scan(sales, "output"), scan(purchases, "input")
    res = {"output_vat": q2(out_vat), "input_vat": q2(in_vat), "net_vat_payable": q2(out_vat - in_vat), "exceptions": exc}
    if return_filed:
        res["vs_return"] = {"output_diff": q2(out_vat - D(return_filed["output_vat"])), "input_diff": q2(in_vat - D(return_filed["input_vat"]))}
    if gl_output is not None and gl_input is not None:
        res["vs_gl"] = {"output_diff": q2(out_vat - D(gl_output)), "input_diff": q2(in_vat - D(gl_input)),
                        "note": "Compare activity-period VAT with GL activity, not cumulative closing balances after settlements."}
    return res


VAT_NO = re.compile(r"^3\d{13}3$")

def review_tax_invoice(inv):
    """Checks a full tax invoice for required elements. Returns list of findings (empty = no exceptions found)."""
    f = []
    for k, label in [("seller_name", "seller name"), ("seller_vat", "seller VAT number"), ("date", "issue date"),
                     ("invoice_number", "sequential invoice number"), ("net", "taxable amount"), ("vat", "VAT amount"), ("total", "total")]:
        if inv.get(k) in (None, ""):
            f.append({"severity": "high", "issue": f"missing {label}"})
    if inv.get("seller_vat") and not VAT_NO.match(str(inv["seller_vat"])):
        f.append({"severity": "high", "issue": "VAT number must be 15 digits starting and ending with 3"})
    if all(inv.get(k) not in (None, "") for k in ("net", "vat", "total", "date")):
        exp = q2(D(inv["net"]) * rate_on("vat_standard", inv["date"])["rate"]) if inv.get("vat_rate_class", "standard") == "standard" else ZERO
        if abs(exp - q2(inv["vat"])) > D("0.01"):
            f.append({"severity": "high", "issue": f"VAT {q2(inv['vat'])} differs from expected {exp}"})
        if q2(D(inv["net"]) + D(inv["vat"])) != q2(inv["total"]):
            f.append({"severity": "high", "issue": "total is not net + VAT"})
    return f


# ---------- Zakat ----------
def zakat(a):
    """a: equity, opening_provisions, noncurrent_liabilities (financing), adjusted_net_profit, deductions:
    {net_fixed_assets, investments, other}, additions: {other}, days_in_fiscal_year (default 354 Hijri), on_date.
    Base = additions + equity items - deductions. Zakat = rate x max(base, adjusted net profit) x days/354.
    Simplified: it does not model Saudi/GCC ownership split, Article-specific exclusions or minimum rules."""
    r = rate_on("zakat", a.get("on_date", "2026-01-01"))
    add = D(a.get("equity")) + D(a.get("opening_provisions")) + D(a.get("noncurrent_liabilities")) + D(a.get("adjusted_net_profit")) + sum((D(v) for v in a.get("additions", {}).values()), ZERO)
    ded = sum((D(v) for v in a.get("deductions", {}).values()), ZERO)
    base = add - ded
    anp = D(a.get("adjusted_net_profit"))
    taxable = max(base, anp)
    days = D(a.get("days_in_fiscal_year", 354))
    z = taxable * r["rate"] * days / D(354)
    return {"additions_total": q2(add), "deductions_total": q2(ded), "zakat_base_before_floor": q2(base), "adjusted_net_profit": q2(anp),
            "zakat_base_used": q2(taxable), "floor_applied": anp > base, "rate": r["rate"], "days_factor": days / D(354),
            "zakat_due": q2(z), "source": r["source"], "note": r["note"], "disclaimer": "Analysis only. Not an official zakat determination."}


def zakat_reconciliation(computed, assessed):
    d = D(assessed) - D(computed)
    return {"computed": q2(computed), "assessed": q2(assessed), "difference": q2(d), "difference_pct": safe_div(d * 100, computed)}


# ---------- WHT ----------
WHT_MAP = {"management_fees": "wht_management_fees", "royalties": "wht_royalties", "dividends": "wht_dividends", "rent": "wht_rent",
           "loan_interest": "wht_loan_interest", "insurance": "wht_insurance", "technical_consulting": "wht_technical_consulting",
           "air_sea_freight_tickets": "wht_air_sea_freight_tickets", "telecom": "wht_telecom", "other": "wht_other"}

def wht(payment_amount, payment_type, on_date, vendor_resident=False, grossed_up=False, treaty_rate=None):
    """WHT applies to payments to NON-residents from Saudi sources. Resident vendors: no WHT (flagged).
    treaty_rate: optional decimal; must be supplied and evidenced by the user, never assumed."""
    if vendor_resident:
        return {"wht": q2(0), "applies": False, "reason": "vendor is resident: WHT regime for non-residents does not apply"}
    if payment_type not in WHT_MAP:
        raise ValueError(f"payment type must be one of {sorted(WHT_MAP)}")
    r = rate_on(WHT_MAP[payment_type], on_date)
    rate = D(treaty_rate) if treaty_rate is not None else r["rate"]
    amt = D(payment_amount)
    tax = amt * rate / (1 - rate) if grossed_up else amt * rate
    gross = amt + tax if grossed_up else amt
    return {"applies": True, "payment_type": payment_type, "rate": rate, "rate_basis": "treaty (user supplied)" if treaty_rate is not None else "domestic",
            "gross_payment": q2(gross), "wht": q2(tax), "net_paid_to_vendor": q2(gross - tax), "source": r["source"]}


# ---------- ZATCA e-invoicing ----------
def qr_encode(seller, vat_no, timestamp, total, vat_total):
    """Phase-1 style TLV (tags 1-5) base64."""
    def tlv(t, v):
        b = v.encode("utf-8")
        if len(b) > 255:
            raise ValueError("TLV value too long")
        return bytes([t, len(b)]) + b
    return base64.b64encode(tlv(1, seller) + tlv(2, vat_no) + tlv(3, timestamp) + tlv(4, str(total)) + tlv(5, str(vat_total))).decode()


def qr_validate(b64, expected_total=None, expected_vat=None):
    """Decode TLV and check tags 1-5. Does not verify cryptographic stamp tags 6-9 (Phase 2)."""
    issues = []
    try:
        raw = base64.b64decode(b64, validate=True)
    except Exception:
        return {"valid": False, "issues": ["not valid base64"], "fields": {}}
    i, fields = 0, {}
    while i < len(raw):
        if i + 2 > len(raw):
            issues.append("truncated TLV"); break
        t, l = raw[i], raw[i + 1]
        v = raw[i + 2:i + 2 + l]
        if len(v) != l:
            issues.append("truncated TLV value"); break
        fields[t] = v.decode("utf-8", "replace"); i += 2 + l
    for t, n in [(1, "seller name"), (2, "VAT number"), (3, "timestamp"), (4, "invoice total"), (5, "VAT total")]:
        if t not in fields:
            issues.append(f"missing tag {t} ({n})")
    if 2 in fields and not VAT_NO.match(fields[2]):
        issues.append("VAT number format invalid")
    try:
        if expected_total is not None and 4 in fields and q2(fields[4]) != q2(expected_total):
            issues.append("QR total differs from invoice total")
        if expected_vat is not None and 5 in fields and q2(fields[5]) != q2(expected_vat):
            issues.append("QR VAT differs from invoice VAT")
    except ValueError:
        issues.append("QR amounts not numeric")
    return {"valid": not issues, "issues": issues, "fields": fields, "note": "Structure and amounts only. Stamp/signature tags are not verified."}


NS = {"cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
      "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"}

def xml_validate(xml_text):
    """Structural validation of a UBL 2.1 invoice for core ZATCA fields and arithmetic. Not a substitute for the official SDK validator."""
    issues = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        return {"valid": False, "issues": [f"XML not well formed: {e}"]}
    def val(path):
        el = root.find(path, NS)
        return None if el is None or el.text is None else el.text.strip()
    for path, label in [("cbc:ID", "invoice number (BT-1)"), ("cbc:UUID", "UUID"), ("cbc:IssueDate", "issue date"),
                        ("cbc:InvoiceTypeCode", "invoice type code"), ("cbc:DocumentCurrencyCode", "document currency"),
                        ("cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID", "seller VAT number"),
                        ("cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount", "tax exclusive amount"),
                        ("cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount", "tax inclusive amount"),
                        ("cac:TaxTotal/cbc:TaxAmount", "tax amount")]:
        if val(path) is None:
            issues.append(f"missing {label}")
    vn = val("cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID")
    if vn and not VAT_NO.match(vn):
        issues.append("seller VAT number format invalid")
    try:
        ex, inc, tx = val("cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount"), val("cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount"), val("cac:TaxTotal/cbc:TaxAmount")
        if None not in (ex, inc, tx) and q2(D(ex) + D(tx)) != q2(inc):
            issues.append("tax inclusive amount is not tax exclusive + tax")
    except ValueError:
        issues.append("amounts not numeric")
    return {"valid": not issues, "issues": issues, "note": "Core structural checks only; run the official ZATCA SDK for certification."}


COMPLIANCE_CHECKLIST = [
    "VAT registration number valid and shown on every invoice", "Sequential invoice numbering without gaps",
    "Simplified invoices carry the QR code (TLV tags 1-5 minimum)", "Phase 2: cryptographic stamp and UUID on invoices",
    "Tax invoices issued within the time limit in the VAT regulations", "Credit and debit notes reference the original invoice",
    "Invoices archived in electronic form for the legal retention period", "Arabic language on invoices (English optional)",
    "Reporting/clearance status monitored for every invoice", "Input VAT claimed only with a valid tax invoice"]

def submission_monitor(invoices):
    """invoices: [{id, status: cleared|reported|rejected|pending, hours_pending}] -> summary and exceptions."""
    counts, exc = {}, []
    for i in invoices:
        counts[i["status"]] = counts.get(i["status"], 0) + 1
        if i["status"] == "rejected":
            exc.append({"id": i["id"], "issue": "rejected, correct and resubmit"})
        elif i["status"] == "pending" and D(i.get("hours_pending", 0)) > 24:
            exc.append({"id": i["id"], "issue": "pending over 24 hours"})
    return {"counts": counts, "exceptions": exc, "total": len(invoices)}
