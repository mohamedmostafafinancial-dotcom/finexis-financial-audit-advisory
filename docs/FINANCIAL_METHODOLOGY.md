# Financial methodology
Engines: `fsa` (ratios, trend, common-size), `valuation` (DCF with Gordon or exit multiple, FCFE, multiples, NAV, capitalised earnings), `feasibility` (NPV, IRR, payback, break-even, three-statement projection), `restructuring` (13-week cash flow, debt capacity, working-capital release), `cost` (manufacturing, contracting, catering), `fpa` (variance, rolling forecast), `qoe` (quality of earnings with adjustment status).
Principles
- Each result carries a `trace` listing the formula and the inputs used.
- Ratios divide with `safe_div`; a zero denominator gives "not available", never a made-up number.
- Quality of earnings counts only adjustments with status `approved`; proposed items are shown separately.
- Valuation requires WACC greater than terminal growth and rejects otherwise.
- Output is analysis support for a professional to review. It is not a valuation opinion or audit opinion.
