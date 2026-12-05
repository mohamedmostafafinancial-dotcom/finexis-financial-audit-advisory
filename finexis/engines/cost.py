"""Cost engineering: manufacturing (BOM, standard costing, variances), contracting (BOQ), catering (recipes)."""
from .money import D, q2, ZERO, safe_div


def bom_cost(components, labor_hours, labor_rate, overhead_rate_per_hour, machine_hours=0, machine_rate=0, yield_pct=100):
    """components: [{name, qty, unit_cost, scrap_pct}] -> unit cost breakdown per good unit."""
    mat = ZERO; rows = []
    for c in components:
        qty = D(c["qty"]) * (1 + D(c.get("scrap_pct", 0)) / 100)
        cost = qty * D(c["unit_cost"]); mat += cost
        rows.append({"name": c["name"], "qty_with_scrap": qty, "cost": cost})
    labor = D(labor_hours) * D(labor_rate)
    overhead = D(labor_hours) * D(overhead_rate_per_hour) + D(machine_hours) * D(machine_rate)
    total = mat + labor + overhead
    y = D(yield_pct) / 100
    if y <= 0:
        raise ValueError("yield must be positive")
    return {"components": rows, "material": mat, "labor": labor, "overhead": overhead, "total_cost_per_batch_unit": total,
            "cost_per_good_unit": total / y}


def production_variances(std, actual):
    """std/actual: {output_units, material_qty, material_price, labor_hours, labor_rate, var_oh, fixed_oh_budget}.
    Standards are per unit of output in std; flexed to actual output. Positive variance = unfavourable."""
    out_u = D(actual["output_units"])
    std_qty = D(std["material_qty_per_unit"]) * out_u
    std_hours = D(std["labor_hours_per_unit"]) * out_u
    mpv = (D(actual["material_price"]) - D(std["material_price"])) * D(actual["material_qty"])
    muv = (D(actual["material_qty"]) - std_qty) * D(std["material_price"])
    lrv = (D(actual["labor_rate"]) - D(std["labor_rate"])) * D(actual["labor_hours"])
    lev = (D(actual["labor_hours"]) - std_hours) * D(std["labor_rate"])
    voh = D(actual["variable_overhead"]) - std_hours * D(std["variable_oh_rate_per_hour"])
    foh = D(actual["fixed_overhead"]) - D(std["fixed_overhead_budget"])
    items = {"material_price": mpv, "material_usage": muv, "labor_rate": lrv, "labor_efficiency": lev,
             "variable_overhead": voh, "fixed_overhead_spending": foh}
    std_cost = (std_qty * D(std["material_price"]) + std_hours * D(std["labor_rate"]) + std_hours * D(std["variable_oh_rate_per_hour"]) + D(std["fixed_overhead_budget"]))
    act_cost = (D(actual["material_qty"]) * D(actual["material_price"]) + D(actual["labor_hours"]) * D(actual["labor_rate"]) + D(actual["variable_overhead"]) + D(actual["fixed_overhead"]))
    return {"variances": {k: {"amount": v, "type": "unfavourable" if v > 0 else "favourable" if v < 0 else "none"} for k, v in items.items()},
            "standard_cost_flexed": std_cost, "actual_cost": act_cost, "total_variance": act_cost - std_cost,
            "check": (sum(items.values(), ZERO) - (act_cost - std_cost)) == 0}


def contract_margin(budget_boq, actual_costs, variation_orders=()):
    """budget_boq: [{item, qty, rate, cost_rate}] sells at rate, budget cost at cost_rate; actual_costs: {category: amount}.
    variation_orders: [{ref, revenue, cost, approved}] only approved VOs count."""
    contract_value = sum((D(b["qty"]) * D(b["rate"]) for b in budget_boq), ZERO)
    budget_cost = sum((D(b["qty"]) * D(b["cost_rate"]) for b in budget_boq), ZERO)
    vo_rev = sum((D(v["revenue"]) for v in variation_orders if v.get("approved")), ZERO)
    vo_cost = sum((D(v["cost"]) for v in variation_orders if v.get("approved")), ZERO)
    actual = sum((D(v) for v in actual_costs.values()), ZERO)
    rev_total = contract_value + vo_rev
    return {"contract_value": contract_value, "approved_variation_revenue": vo_rev, "total_revenue": rev_total,
            "budget_cost": budget_cost + vo_cost, "actual_cost": actual, "cost_variance": actual - (budget_cost + vo_cost),
            "budget_margin_pct": safe_div((rev_total - budget_cost - vo_cost) * 100, rev_total),
            "actual_margin_pct": safe_div((rev_total - actual) * 100, rev_total),
            "unapproved_variations_excluded": sum(1 for v in variation_orders if not v.get("approved"))}


def recipe_cost(ingredients, portions, waste_pct=0, kitchen_overhead=0, storage=0, distribution=0, persons_per_portion=1):
    """ingredients: [{name, qty, unit_cost}] for the whole batch. Waste inflates ingredient cost."""
    if int(portions) <= 0:
        raise ValueError("portions must be positive")
    raw = sum((D(i["qty"]) * D(i["unit_cost"]) for i in ingredients), ZERO)
    waste = raw * D(waste_pct) / 100
    total = raw + waste + D(kitchen_overhead) + D(storage) + D(distribution)
    p = D(portions)
    return {"raw_ingredient_cost": raw, "waste_cost": waste, "total_batch_cost": total, "cost_per_meal": total / p,
            "cost_per_person": total / (p * D(persons_per_portion))}
