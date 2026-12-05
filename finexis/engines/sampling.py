"""Audit sampling: five selection methods, sample-size calculation, reproducible selection (seed + population hash) and evaluation.
Statistical sampling gives a stated level of assurance about the population, not a guarantee that every material
misstatement is found. Sample sizes and projections here are textbook approximations; the auditor's judgment decides."""
import hashlib, json, math, random
from decimal import Decimal
from .money import D, q2, ZERO

METHODS = ["random", "systematic", "stratified", "mus", "risk_based"]
# Reliability factors for zero expected misstatement (Poisson, AICPA audit sampling guide) and expansion factors for expected misstatement.
RELIABILITY = {90: D("2.31"), 95: D("3.00"), 99: D("4.61")}
EXPANSION = {90: D("1.6"), 95: D("1.9"), 99: D("2.7")}
RISK_FLAGS = ("round_amount", "large_amount", "weekend", "manual", "related_party", "period_end")

def population_hash(population):
    items = sorted(({"id": str(p["id"]), "amount": str(D(p["amount"]))} for p in population), key=lambda x: x["id"])
    return hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()

def clean_population(population):
    seen, out = set(), []
    for p in population:
        pid = str(p.get("id", "")).strip()
        if not pid:
            raise ValueError("every population item needs an id")
        if pid in seen:
            raise ValueError(f"duplicate population id {pid}")
        seen.add(pid)
        a = D(p.get("amount"))
        out.append({**{k: v for k, v in p.items() if k not in ("id", "amount")}, "id": pid, "amount": a})
    if not out:
        raise ValueError("population is empty")
    return out

def sample_size(method, n_items, value, tolerable, expected=0, confidence=95, risk="moderate"):
    """Returns (size, explanation). MUS uses n = BV x RF / (TM - EE x EF). Other methods use attribute-style sizing
    n = ln(1-CL)/ln(1-TER) (TER = tolerable misstatement / population value), with finite population correction."""
    confidence = int(confidence)
    if confidence not in RELIABILITY:
        raise ValueError("confidence must be 90, 95 or 99")
    value, tolerable, expected = D(value), D(tolerable), D(expected)
    if tolerable <= 0 or value <= 0:
        raise ValueError("population value and tolerable misstatement must be positive")
    if expected >= tolerable:
        raise ValueError("expected misstatement must be below tolerable misstatement; a larger sample cannot fix that, consider substantive alternatives")
    if risk not in ("low", "moderate", "high"):
        raise ValueError("risk must be low, moderate or high")
    if method == "mus":
        denom = tolerable - expected * EXPANSION[confidence]
        if denom <= 0:
            raise ValueError("expected misstatement is too close to tolerable misstatement for MUS sizing")
        n = math.ceil(value * RELIABILITY[confidence] / denom)
        how = f"MUS: ceil(BV {value} x RF {RELIABILITY[confidence]} / (TM {tolerable} - EE {expected} x EF {EXPANSION[confidence]}))"
    else:
        ter = float(tolerable / value)
        cl = confidence / 100.0
        if ter >= 1:
            n = 1
        else:
            n = math.ceil(math.log(1 - cl) / math.log(1 - ter))
        n = math.ceil(n / (1 + n / n_items)) if n_items else n
        if expected > 0:
            n = math.ceil(n * (1 + float(expected / tolerable)))
        how = f"attribute sizing ln(1-{cl})/ln(1-TER), TER={ter:.6f}, finite population correction, expected-misstatement uplift"
    if risk == "high":
        n = math.ceil(n * 1.25); how += "; +25% for high assessed risk (judgmental uplift, document your reasoning)"
    elif risk == "low":
        how += "; low assessed risk (no reduction applied automatically)"
    n = max(1, min(n, n_items))
    return n, how

def select(method, population, size, seed, tolerable=None, strata=None, key_threshold=None):
    """Deterministic given (population, size, seed). Returns {selected:[items], key_items, interval, strata_detail}."""
    pop = clean_population(population)
    pop.sort(key=lambda p: p["id"])
    rnd = random.Random(int(seed))
    size = int(size)
    if size < 1:
        raise ValueError("sample size must be at least 1")
    size = min(size, len(pop))
    detail = {}
    key_items = []
    if method == "random":
        sel = rnd.sample(pop, size)
    elif method == "systematic":
        interval = len(pop) / size
        start = rnd.random() * interval
        idx = sorted({min(int(start + interval * k), len(pop) - 1) for k in range(size)})
        sel = [pop[i] for i in idx]; detail["interval"] = interval
    elif method == "stratified":
        bounds = [D(b) for b in (strata or [])]
        if not bounds:   # default strata: top 10% by value, middle, bottom
            amounts = sorted((p["amount"] for p in pop), reverse=True)
            bounds = [amounts[max(len(amounts) // 10 - 1, 0)], amounts[len(amounts) * 6 // 10 - 1 if len(amounts) >= 10 else 0]]
        bounds = sorted(set(bounds), reverse=True)
        groups = [[] for _ in range(len(bounds) + 1)]
        for p in pop:
            for gi, b in enumerate(bounds):
                if p["amount"] >= b:
                    groups[gi].append(p); break
            else:
                groups[-1].append(p)
        total = sum((p["amount"] for p in pop), ZERO) or D(1)
        alloc = []
        for gi, g in enumerate(groups):
            if not g:
                alloc.append(0); continue
            if gi == 0:   # highest-value stratum: audited more heavily, allocation by value share, min 1
                a = max(1, round(size * float(sum((p["amount"] for p in g), ZERO) / total)))
            else:
                a = max(1, round(size * float(sum((p["amount"] for p in g), ZERO) / total)))
            alloc.append(min(a, len(g)))
        while sum(alloc) > size and max(alloc) > 1:
            alloc[alloc.index(max(alloc))] -= 1
        sel = []
        for gi, g in enumerate(groups):
            sel += rnd.sample(g, alloc[gi]) if alloc[gi] else []
        detail["strata"] = [{"lower_bound": str(bounds[i]) if i < len(bounds) else "0", "count": len(g), "value": str(sum((p["amount"] for p in g), ZERO)), "selected": alloc[i]} for i, g in enumerate(groups)]
    elif method == "mus":
        items = [p for p in pop if p["amount"] > 0]
        thr = D(key_threshold) if key_threshold not in (None, "") else (D(tolerable) if tolerable is not None else None)
        key_items = [p for p in items if thr is not None and p["amount"] >= thr]
        rest = [p for p in items if p not in key_items]
        n = max(size - len(key_items), 0)
        total = sum((p["amount"] for p in rest), ZERO)
        sel = []
        if n and total > 0:
            interval = total / n
            start = D(str(rnd.random())) * interval
            targets = [start + interval * k for k in range(n)]
            cum, ti = ZERO, 0
            for it in rest:
                cum += it["amount"]
                hit = False
                while ti < len(targets) and targets[ti] <= cum:
                    hit = True; ti += 1
                if hit:
                    sel.append(it)
            detail["interval"] = str(interval); detail["start"] = str(start)
        sel = key_items + sel
    elif method == "risk_based":
        def score(p):
            s = 0
            if p["amount"] == p["amount"].to_integral_value() and p["amount"] % 1000 == 0 and p["amount"] > 0: s += 2
            if p.get("weekend") or p.get("manual") or p.get("related_party") or p.get("period_end"): s += 3
            if p.get("risk_score") not in (None, ""): s += int(D(p["risk_score"]))
            return s
        mx = max((p["amount"] for p in pop), default=ZERO)
        ranked = sorted(pop, key=lambda p: (-(score(p) + (3 if p["amount"] >= mx * D("0.5") else 0)), -p["amount"], rnd.random(), p["id"]))
        sel = ranked[:size]; detail["rule"] = "score = round amount 2, weekend/manual/related-party/period-end flags 3 each, explicit risk_score, large amount 3; ties by amount then seeded random"
    else:
        raise ValueError(f"method must be one of {METHODS}")
    # dedupe preserving order
    seen, uniq = set(), []
    for p in sel:
        if p["id"] not in seen:
            seen.add(p["id"]); uniq.append(p)
    total_value = sum((p["amount"] for p in pop), ZERO)
    sel_value = sum((p["amount"] for p in uniq), ZERO)
    return {"method": method, "seed": int(seed), "population_items": len(pop), "population_value": q2(total_value), "population_hash": population_hash(pop),
            "selected": [{"id": p["id"], "amount": q2(p["amount"])} for p in uniq], "selected_count": len(uniq), "selected_value": q2(sel_value),
            "coverage_items_pct": q2(D(len(uniq)) / len(pop) * 100), "coverage_value_pct": q2(sel_value / total_value * 100) if total_value else None,
            "key_item_ids": [p["id"] for p in key_items], "detail": detail}

def evaluate(result, exceptions, tolerable, method=None):
    """exceptions: [{id, audit_amount}] for selected items found misstated. Projects the misstatement; never concludes on the opinion."""
    method = method or result["method"]
    sel = {s["id"]: D(s["amount"]) for s in result["selected"]}
    tol = D(tolerable)
    errs = []
    for e in exceptions:
        pid = str(e["id"])
        if pid not in sel:
            raise ValueError(f"exception {pid} is not in the selected sample")
        book = sel[pid]; audited = D(e["audit_amount"]); diff = book - audited   # positive = overstatement
        errs.append({"id": pid, "book": q2(book), "audited": q2(audited), "misstatement": q2(diff), "taint": (diff / book) if book else ZERO})
    known = sum((e["misstatement"] for e in errs), ZERO)
    n_sel = len(sel)
    if method == "mus":
        interval = D(result["detail"].get("interval", "0")); keys = set(result.get("key_item_ids", []))
        proj = ZERO; rows = []
        for e in errs:
            if e["id"] in keys or interval == 0:
                p_ = e["misstatement"]
            else:
                p_ = e["taint"] * interval
            proj += p_; rows.append({**e, "taint": q2(e["taint"] * 100), "projected": q2(p_)})
        out_rows = rows
        basis = "MUS: tainting x sampling interval for sampled items, actual misstatement for key items"
    else:
        sel_val = sum(sel.values(), ZERO); pop_val = D(result["population_value"])
        ratio = (known / sel_val) if sel_val else ZERO
        proj = ratio * pop_val if method != "risk_based" else known
        out_rows = [{**e, "taint": q2(e["taint"] * 100)} for e in errs]
        basis = ("ratio projection: error rate in sample value x population value" if method != "risk_based"
                 else "risk-based (judgmental) selection cannot be projected statistically: only the misstatements found are reported")
    proj = q2(proj)
    return {"exceptions": out_rows, "exception_count": len(errs), "known_misstatement": q2(known), "projected_misstatement": proj, "tolerable_misstatement": q2(tol),
            "projection_basis": basis, "exceeds_tolerable": proj > tol,
            "action": "Projected misstatement exceeds tolerable misstatement: investigate causes, extend testing or propose adjustment." if proj > tol else
                      "Projected misstatement is below tolerable misstatement for this sample. This is not a guarantee that no material misstatement exists.",
            "limitations": "Sampling risk remains. Projection is an estimate; the auditor must evaluate qualitative factors and the aggregate of misstatements."}
