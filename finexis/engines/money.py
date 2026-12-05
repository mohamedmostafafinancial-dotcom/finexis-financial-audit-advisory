"""Decimal-safe money helpers. All financial engines use Decimal, never float."""
from decimal import Decimal, ROUND_HALF_UP, getcontext, InvalidOperation

getcontext().prec = 40

CURRENCIES = ("SAR", "EGP", "USD", "EUR", "AED", "GBP")
ZERO = Decimal(0)


def D(v, default=None):
    """Convert to Decimal safely. Strings, ints, Decimals and floats (via str) are accepted."""
    if v is None or v == "":
        if default is not None:
            return D(default)
        return ZERO
    if isinstance(v, Decimal):
        return v
    if isinstance(v, bool):
        raise ValueError("boolean is not a number")
    try:
        return Decimal(str(v).replace(",", "").strip())
    except InvalidOperation:
        raise ValueError(f"not a number: {v!r}")


def q2(v):
    return D(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def q4(v):
    return D(v).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def safe_div(a, b):
    """Return None (not zero, not infinity) when the denominator is zero."""
    b = D(b)
    if b == 0:
        return None
    return D(a) / b


def pct(a, b):
    r = safe_div(a, b)
    return None if r is None else r * 100


class FxTable:
    """Rates are units of SAR per 1 unit of the currency. The shipped table is a
    FICTIONAL DEMONSTRATION table; production users must load their own dated rates."""

    DEMO_RATES = {"SAR": "1", "USD": "3.75", "EUR": "4.05", "GBP": "4.75", "AED": "1.0211", "EGP": "0.0765"}

    def __init__(self, rates=None):
        self.rates = {k: D(v) for k, v in (rates or self.DEMO_RATES).items()}

    def convert(self, amount, src, dst):
        if src not in self.rates or dst not in self.rates:
            raise ValueError(f"unsupported currency {src}->{dst}")
        return q2(D(amount) * self.rates[src] / self.rates[dst])
