"""IFRS accounting intelligence: reference catalog plus calculators and validation tests.
The catalog is a working summary for professionals. It is not a substitute for the standards text or judgment."""
from .money import D, q2, ZERO, safe_div

DISCLAIMER = ("Reference summary prepared for professional use. Always read the full standard. "
              "Outputs do not replace professional accounting judgment.")

def _std(code, title_en, title_ar, req, recog, meas, je, sched, disc, tests):
    return {"code": code, "title_en": title_en, "title_ar": title_ar, "requirements": req, "recognition": recog,
            "measurement": meas, "journal_templates": je, "schedules": sched, "disclosure_checklist": disc, "validation_tests": tests}

CATALOG = {s["code"]: s for s in [
    _std("IFRS 3", "Business Combinations", "تجميع الأعمال",
         ["Apply the acquisition method", "Identify the acquirer and acquisition date", "Recognise identifiable assets and liabilities at fair value", "Recognise goodwill or a bargain purchase gain"],
         "Recognise identifiable net assets and goodwill at the acquisition date", "Consideration + NCI + previously held interest - fair value of identifiable net assets",
         [{"name": "Acquisition", "lines": [["Dr", "Identifiable assets (FV)"], ["Dr", "Goodwill"], ["Cr", "Liabilities assumed (FV)"], ["Cr", "Cash / consideration"]]}],
         ["Purchase price allocation", "Goodwill roll-forward"], ["Acquisition date and acquirer", "Consideration by type", "Goodwill and factors", "Acquisition-related costs"],
         ["Goodwill = consideration + NCI - net identifiable assets", "Acquisition costs are expensed"]),
    _std("IFRS 9", "Financial Instruments", "الأدوات المالية",
         ["Classify by business model and cash flow characteristics", "Measure at amortised cost, FVOCI or FVTPL", "Apply expected credit loss model"],
         "Recognise when the entity becomes party to the contract", "Amortised cost uses effective interest; ECL = PD x LGD x EAD or provision matrix for trade receivables",
         [{"name": "ECL provision", "lines": [["Dr", "Impairment loss"], ["Cr", "Loss allowance"]]}], ["ECL provision matrix", "Effective interest schedule"],
         ["Classification basis", "ECL inputs and assumptions", "Reconciliation of loss allowance"], ["Matrix rates between 0 and 1", "Allowance not above gross carrying amount"]),
    _std("IFRS 15", "Revenue from Contracts with Customers", "الإيراد من العقود مع العملاء",
         ["Five steps: contract, performance obligations, transaction price, allocation, recognition"],
         "Recognise revenue when control of the good or service transfers", "Allocate transaction price on relative stand-alone selling prices",
         [{"name": "Revenue on delivery", "lines": [["Dr", "Receivable / contract asset"], ["Cr", "Revenue"]]}, {"name": "Advance billing", "lines": [["Dr", "Cash"], ["Cr", "Contract liability"]]}],
         ["Allocation of transaction price", "Contract balances"], ["Disaggregation of revenue", "Contract balances", "Remaining performance obligations"],
         ["Allocated amounts sum to transaction price"]),
    _std("IFRS 16", "Leases", "عقود الإيجار",
         ["Lessee recognises a right-of-use asset and lease liability", "Short-term and low-value exemptions are optional"],
         "Recognise at commencement date", "Liability = PV of unpaid lease payments at the incremental borrowing rate; ROU asset = liability + initial direct costs + prepayments",
         [{"name": "Commencement", "lines": [["Dr", "Right-of-use asset"], ["Cr", "Lease liability"]]}, {"name": "Payment", "lines": [["Dr", "Lease liability"], ["Dr", "Interest expense"], ["Cr", "Cash"]]}],
         ["Lease liability amortisation schedule", "ROU depreciation"], ["Maturity analysis", "Depreciation and interest by class", "Short-term lease expense"],
         ["Closing liability reaches zero at end of term", "Total payments = principal + interest"]),
    _std("IAS 2", "Inventories", "المخزون",
         ["Measure at the lower of cost and net realisable value", "Use FIFO or weighted average, not LIFO"],
         "Recognise when control and risks pass", "Cost includes purchase, conversion and other costs to bring to location and condition",
         [{"name": "Write-down to NRV", "lines": [["Dr", "Cost of sales"], ["Cr", "Inventory allowance"]]}], ["NRV test by item"], ["Cost formula", "Write-downs recognised and reversed"],
         ["Carrying amount <= NRV for every item"]),
    _std("IAS 7", "Statement of Cash Flows", "قائمة التدفقات النقدية",
         ["Classify cash flows as operating, investing or financing", "Reconcile cash and cash equivalents"],
         "Cash flows presented for the period", "Indirect method adjusts profit for non-cash items and working capital",
         [], ["Indirect cash flow reconciliation"], ["Components of cash equivalents", "Non-cash transactions", "Liabilities from financing activities"],
         ["Net change in cash equals closing less opening cash"]),
    _std("IAS 10", "Events after the Reporting Period", "الأحداث بعد فترة التقرير",
         ["Adjust for events giving evidence of conditions at period end", "Disclose material non-adjusting events"],
         "Evaluate events up to the authorisation date", "Adjusting events change recognised amounts",
         [], ["Subsequent events log"], ["Date of authorisation", "Nature and estimate of non-adjusting events"], ["Each event classified and dated"]),
    _std("IAS 12", "Income Taxes", "ضرائب الدخل",
         ["Recognise current and deferred tax", "Deferred tax on temporary differences", "Recognise deferred tax assets only when probable taxable profit exists"],
         "Recognise deferred tax liability on taxable temporary differences", "Temporary difference x enacted tax rate",
         [{"name": "Deferred tax liability", "lines": [["Dr", "Deferred tax expense"], ["Cr", "Deferred tax liability"]]}], ["Deferred tax schedule", "Tax rate reconciliation"], ["Components of tax expense", "Rate reconciliation", "Unrecognised deferred tax assets"],
         ["Deferred tax = temporary difference x rate"]),
    _std("IAS 16", "Property, Plant and Equipment", "الممتلكات والآلات والمعدات",
         ["Recognise when probable future benefits and cost is measurable", "Depreciate over useful life", "Cost or revaluation model"],
         "Recognise on control and when costs can be measured reliably", "Cost less accumulated depreciation and impairment",
         [{"name": "Depreciation", "lines": [["Dr", "Depreciation expense"], ["Cr", "Accumulated depreciation"]]}], ["Fixed asset register roll-forward"], ["Depreciation methods and lives", "Gross carrying amount reconciliation"],
         ["Net book value never below residual value"]),
    _std("IAS 21", "Effects of Changes in Foreign Exchange Rates", "آثار التغيرات في أسعار صرف العملات الأجنبية",
         ["Determine functional currency", "Translate monetary items at closing rate", "Recognise exchange differences in profit or loss"],
         "Initial recognition at spot rate", "Monetary items retranslated at closing rate; non-monetary at historical rate",
         [{"name": "Unrealised FX loss", "lines": [["Dr", "FX loss"], ["Cr", "Foreign currency payable"]]}], ["FX revaluation schedule"], ["Exchange differences recognised", "Functional currency and changes"],
         ["Difference = foreign amount x (closing - booked rate)"]),
    _std("IAS 36", "Impairment of Assets", "اضمحلال قيمة الأصول",
         ["Test when indicators exist; goodwill annually", "Recoverable amount = higher of fair value less costs of disposal and value in use"],
         "Recognise impairment when carrying amount exceeds recoverable amount", "Impairment = carrying amount - recoverable amount",
         [{"name": "Impairment", "lines": [["Dr", "Impairment loss"], ["Cr", "Asset / accumulated impairment"]]}], ["Impairment test by CGU"], ["Key assumptions", "Discount rate", "Impairment by class"],
         ["Recoverable amount is the higher of FVLCD and VIU"]),
    _std("IAS 37", "Provisions, Contingent Liabilities and Contingent Assets", "المخصصات والالتزامات المحتملة والأصول المحتملة",
         ["Provision when present obligation, probable outflow, reliable estimate", "Disclose contingent liabilities unless remote", "Do not recognise contingent assets"],
         "Probable means more likely than not", "Best estimate of expenditure; discount when material",
         [{"name": "Provision", "lines": [["Dr", "Expense"], ["Cr", "Provision"]]}], ["Provision movement schedule"], ["Carrying amount reconciliation", "Nature and timing", "Contingent liabilities"],
         ["Recognise only if all three criteria hold"]),
]}


def lease_schedule(payment, rate, periods, in_advance=False, initial_direct_costs=0, prepayments=0, incentives=0):
    """Annual (or per-period) lease schedule; rate is the per-period incremental borrowing rate."""
    pmt, r, n = D(payment), D(rate), int(periods)
    if n <= 0:
        raise ValueError("periods must be positive")
    if r == 0:
        pv = pmt * n
    elif in_advance:
        pv = pmt * (1 + (1 - (1 + r) ** (-(n - 1))) / r)
    else:
        pv = pmt * (1 - (1 + r) ** (-n)) / r
    rows, bal = [], pv
    for t in range(1, n + 1):
        if in_advance:
            bal -= pmt; interest = bal * r if t < n else ZERO; bal += interest
            rows.append({"period": t, "payment": pmt, "interest": interest, "closing_liability": bal})
        else:
            interest = bal * r; bal = bal + interest - pmt
            rows.append({"period": t, "payment": pmt, "interest": interest, "closing_liability": bal})
    rou = pv + D(initial_direct_costs) + D(prepayments) - D(incentives)
    dep = rou / n
    return {"lease_liability_initial": pv, "rou_asset_initial": rou, "depreciation_per_period": dep, "schedule": rows,
            "total_payments": pmt * n, "total_interest": sum((x["interest"] for x in rows), ZERO),
            "closing_liability_final": rows[-1]["closing_liability"]}


def ecl_matrix(buckets):
    """buckets: [{name, gross, loss_rate}] with rate as decimal 0..1."""
    rows, tot_g, tot_e = [], ZERO, ZERO
    for b in buckets:
        g, r = D(b["gross"]), D(b["loss_rate"])
        if not (0 <= r <= 1):
            raise ValueError("loss rate must be between 0 and 1")
        e = g * r; rows.append({"bucket": b["name"], "gross": g, "loss_rate": r, "ecl": e}); tot_g += g; tot_e += e
    return {"rows": rows, "total_gross": tot_g, "total_allowance": tot_e, "coverage_pct": safe_div(tot_e * 100, tot_g)}


def inventory_nrv(items):
    """items: [{name, cost, estimated_selling_price, costs_to_complete_and_sell}] -> write-down per item."""
    rows, wd = [], ZERO
    for i in items:
        nrv = D(i["estimated_selling_price"]) - D(i["costs_to_complete_and_sell"])
        cost = D(i["cost"]); w = max(cost - nrv, ZERO)
        rows.append({"name": i["name"], "cost": cost, "nrv": nrv, "carrying_amount": min(cost, nrv), "write_down": w}); wd += w
    return {"rows": rows, "total_write_down": wd}


def impairment_test(carrying_amount, fair_value_less_costs, value_in_use):
    rec = max(D(fair_value_less_costs), D(value_in_use))
    loss = max(D(carrying_amount) - rec, ZERO)
    return {"recoverable_amount": rec, "impairment_loss": loss, "impaired": loss > 0, "basis": "higher of FVLCD and VIU"}


def provision_test(present_obligation, probability, reliable_estimate, amount=0):
    """Probable = more than 50%. Returns recognise / disclose / none."""
    p = D(probability)
    if present_obligation and p > D("0.5") and reliable_estimate:
        return {"treatment": "recognise_provision", "amount": D(amount)}
    if p > D("0.05"):
        return {"treatment": "disclose_contingent_liability", "amount": None, "note": "possible or not reliably estimable; remote (<=5% here) is not disclosed. Threshold is a working convention, apply judgment."}
    return {"treatment": "no_action", "amount": None}


def revenue_allocation(transaction_price, obligations):
    """obligations: [{name, standalone_price}] -> relative SSP allocation; rounding difference goes to the largest line."""
    tp = D(transaction_price); total = sum((D(o["standalone_price"]) for o in obligations), ZERO)
    if total <= 0:
        raise ValueError("stand-alone prices must be positive")
    rows = [{"name": o["name"], "ssp": D(o["standalone_price"]), "allocated": q2(tp * D(o["standalone_price"]) / total)} for o in obligations]
    diff = q2(tp) - sum((r["allocated"] for r in rows), ZERO)
    if diff != 0:
        max(rows, key=lambda r: r["ssp"])["allocated"] += diff
    return {"rows": rows, "total_allocated": sum((r["allocated"] for r in rows), ZERO), "discount_allocated": total - tp}


def deferred_tax(items, rate):
    """items: [{name, carrying_amount, tax_base, kind: asset|liability}] -> DTL (+) / DTA (-)."""
    rows, net = [], ZERO
    for i in items:
        diff = D(i["carrying_amount"]) - D(i["tax_base"])
        if i["kind"] == "liability":
            diff = -diff
        dt = diff * D(rate)  # positive = taxable difference -> DTL
        rows.append({"name": i["name"], "temporary_difference": diff, "deferred_tax": dt, "type": "DTL" if dt > 0 else "DTA" if dt < 0 else "none"})
        net += dt
    return {"rows": rows, "net_deferred_tax_liability": net, "note": "DTA recognised only if future taxable profit is probable (IAS 12.24)"}


def goodwill(consideration, nci, previously_held, identifiable_assets, identifiable_liabilities):
    net = D(identifiable_assets) - D(identifiable_liabilities)
    g = D(consideration) + D(nci) + D(previously_held) - net
    return {"net_identifiable_assets": net, "goodwill": g if g > 0 else ZERO, "bargain_purchase_gain": -g if g < 0 else ZERO}


def classify_subsequent_event(evidence_of_condition_at_period_end):
    return "adjusting" if evidence_of_condition_at_period_end else "non-adjusting (disclose if material)"


def cash_flow_indirect(net_income, depreciation, delta_receivables, delta_inventory, delta_payables, capex, debt_change, dividends, opening_cash):
    cfo = D(net_income) + D(depreciation) - D(delta_receivables) - D(delta_inventory) + D(delta_payables)
    cfi = -D(capex); cff = D(debt_change) - D(dividends)
    net = cfo + cfi + cff
    return {"cfo": cfo, "cfi": cfi, "cff": cff, "net_change": net, "closing_cash": D(opening_cash) + net}
