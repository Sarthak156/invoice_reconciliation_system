"""Monetary helpers.

All financial values inside the reconciliation pipeline are handled as
:class:`decimal.Decimal` objects quantised to two decimal places using
``ROUND_HALF_UP``.  Binary floating point is never used for comparisons or
sums, so a value such as ``0.1 + 0.2`` cannot silently fail an equality test.

The module also contains the string -> Decimal parser used when reading CSV
cells, which tolerates the formatting that appears in real remittance files
(currency symbols, thousands separators, accounting-style parentheses for
negatives, non-breaking spaces).
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Optional, Tuple

#: Quantisation step: one paisa / one cent.
CENTS = Decimal("0.01")

#: Values above this are treated as data-entry errors rather than money.
MAX_ABS_AMOUNT = Decimal("1000000000000")  # 1 trillion

#: Characters stripped from a numeric cell before parsing.
_STRIP_CHARS = "\u00a0\u2007\u202f \t"
_CURRENCY_TOKENS = (
    "inr", "usd", "eur", "gbp", "aed", "rs.", "rs", "₹", "$", "€", "£", "¥",
)
_CLEAN_RE = re.compile(r"[^0-9eE+\-.]")


def quantize(value: Decimal) -> Decimal:
    """Return ``value`` rounded to two decimals with commercial rounding."""
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)


def parse_amount(raw: Any) -> Tuple[Optional[Decimal], Optional[str]]:
    """Parse a CSV cell into a quantised :class:`Decimal`.

    Returns a ``(value, error_code)`` tuple.  ``error_code`` is ``None`` when
    parsing succeeded and otherwise holds one of the documented codes used by
    the validation layer:

    ``MISSING_AMOUNT``, ``INVALID_AMOUNT``, ``AMOUNT_TOO_LARGE``.

    Negative values are parsed successfully (``-500`` -> ``Decimal('-500.00')``)
    because whether a negative amount is admissible is a *business* decision
    that belongs to the validation layer, not to the parser.
    """
    if raw is None:
        return None, "MISSING_AMOUNT"

    if isinstance(raw, Decimal):
        return quantize(raw), None
    if isinstance(raw, (int,)) and not isinstance(raw, bool):
        return quantize(Decimal(raw)), None
    if isinstance(raw, float):
        # Route through str() so that 1234.56 does not arrive as 1234.5599999.
        raw = repr(raw)

    text = str(raw)
    if text.strip().lower() in {"", "nan", "none", "null", "na", "n/a", "-"}:
        return None, "MISSING_AMOUNT"

    for ch in _STRIP_CHARS:
        text = text.replace(ch, "")
    text = text.strip()

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]

    lowered = text.lower()
    for token in _CURRENCY_TOKENS:
        if lowered.startswith(token):
            text = text[len(token):]
            lowered = text.lower()
    text = text.replace(",", "").replace("_", "")
    text = _CLEAN_RE.sub("", text)

    if text in {"", "+", "-", ".", "+.", "-."}:
        return None, "INVALID_AMOUNT"

    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError):
        return None, "INVALID_AMOUNT"

    if not value.is_finite():
        return None, "INVALID_AMOUNT"

    value = quantize(value)
    if negative:
        value = -value
    if abs(value) > MAX_ABS_AMOUNT:
        return None, "AMOUNT_TOO_LARGE"
    return value, None


def format_amount(value: Optional[Decimal]) -> str:
    """Format a Decimal for CSV/report output (``1234.5`` -> ``'1234.50'``)."""
    if value is None:
        return ""
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    return f"{quantize(value):.2f}"


def money_sum(values) -> Decimal:
    """Sum an iterable of Decimals/None defensively, ignoring ``None``."""
    total = Decimal("0.00")
    for value in values:
        if value is None:
            continue
        total += value if isinstance(value, Decimal) else Decimal(str(value))
    return quantize(total)


def to_json_number(value: Optional[Decimal]) -> Optional[float]:
    """Convert a Decimal into a JSON-friendly number for charts.

    Chart libraries require plain numbers; the conversion happens only at the
    presentation boundary, never inside reconciliation logic.
    """
    if value is None:
        return None
    return float(quantize(value))
