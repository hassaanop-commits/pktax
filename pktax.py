"""pktax: Pakistani salaried income tax as code, with the source for every rate.

    >>> from pktax import annual_tax
    >>> r = annual_tax(5_350_000, tax_year=2027)
    >>> r.total, r.slab
    (903500, '4,100,001 - 5,600,000: 541,000 + 29% of the amount above 4,100,000')
    >>> annual_tax(12_000_000, tax_year=2026).surcharge      # 9% surcharge applied above Rs 10m until TY2026
    304290

Pakistan's tax year runs 1 July - 30 June and is named after the year it ends in: tax year 2027 is
1 July 2026 - 30 June 2027. Salaried slabs change almost every June with the Finance Act, and web
calculators routinely mix up years. `pktax` keeps each year's table as data with its legal source,
computes with exact fractions, and adds what payroll systems need: the monthly Section 149 deduction,
take-home pay, and solving the gross salary for a target take-home.

Standard library only. Not tax advice: check the official rate card for your case.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from fractions import Fraction
from typing import Dict, List, Optional, Sequence, Tuple

__version__ = "0.1.0"

# ---------------------------------------------------------------------------
# Rate tables (Division I, Part I, First Schedule, Income Tax Ordinance 2001: salaried individuals)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Slab:
    lower: int            # slab applies to taxable income above this amount
    upper: Optional[int]  # ... up to and including this amount (None = no upper limit)
    fixed: int            # tax on the amount up to `lower`
    rate: Fraction        # rate on the amount above `lower`


@dataclass(frozen=True)
class TaxYear:
    year: int
    period: str
    slabs: Tuple[Slab, ...]
    surcharge_rate: Fraction        # applied to the tax itself
    surcharge_threshold: Optional[int]
    law: str
    sources: Tuple[str, ...]


def _s(lower, upper, fixed, pct):
    return Slab(lower, upper, fixed, Fraction(pct, 100))


TAX_YEARS: Dict[int, TaxYear] = {
    2026: TaxYear(
        2026, "1 July 2025 - 30 June 2026",
        (_s(0, 600_000, 0, 0), _s(600_000, 1_200_000, 0, 1), _s(1_200_000, 2_200_000, 6_000, 11),
         _s(2_200_000, 3_200_000, 116_000, 23), _s(3_200_000, 4_100_000, 346_000, 30), _s(4_100_000, None, 616_000, 35)),
        Fraction(9, 100), 10_000_000,
        "Finance Act 2025",
        ("KPMG Taseer Hadi & Co., Withholding Tax Rate Card TY 2026 (section 149; surcharge 9% of tax on salary where "
         "taxable income exceeds Rs 10 million)",),
    ),
    2027: TaxYear(
        2027, "1 July 2026 - 30 June 2027",
        (_s(0, 600_000, 0, 0), _s(600_000, 1_200_000, 0, 1), _s(1_200_000, 2_200_000, 6_000, 11),
         _s(2_200_000, 3_200_000, 116_000, 20), _s(3_200_000, 4_100_000, 316_000, 25),
         _s(4_100_000, 5_600_000, 541_000, 29), _s(5_600_000, 7_000_000, 976_000, 32), _s(7_000_000, None, 1_424_000, 35)),
        Fraction(0), None,
        "Finance Act 2026 (enacted 27 June 2026, effective 1 July 2026)",
        ("KPMG Taseer Hadi & Co., A Brief of Finance Act 2026 (tax rate card; surcharge no longer applies to income "
         "taxable under the salaried slabs)",
         "PwC Worldwide Tax Summaries, Pakistan, sample personal income tax calculation 2026/27 "
         "(taxable income 5,350,000 -> tax 903,500)"),
    ),
}
LATEST = max(TAX_YEARS)


def tax_year_for(year: int, month: int) -> int:
    """Tax year containing a calendar month: July 2026 - June 2027 is tax year 2027."""
    return year + 1 if month >= 7 else year


def _table(tax_year: int) -> TaxYear:
    if tax_year not in TAX_YEARS:
        raise ValueError(f"tax year {tax_year} not available; known: {sorted(TAX_YEARS)}")
    return TAX_YEARS[tax_year]


def _round(x: Fraction) -> int:
    """Round half up to whole rupees."""
    return int((x * 2 + 1) // 2)


def _fmt(n: int) -> str:
    return f"{n:,}"


# ---------------------------------------------------------------------------
# Annual tax
# ---------------------------------------------------------------------------


@dataclass
class TaxResult:
    tax_year: int
    taxable_income: int
    tax: int                 # from the slab table
    surcharge: int
    total: int
    effective_rate: float    # total / taxable income
    marginal_rate: float     # rate on the next rupee (incl. surcharge where it applies)
    slab: str
    law: str


def _exact_tax(income: Fraction, t: TaxYear) -> Tuple[Fraction, Fraction, Slab]:
    if income < 0:
        raise ValueError("taxable income cannot be negative")
    slab = next(s for s in t.slabs if s.upper is None or income <= s.upper)
    tax = slab.fixed + slab.rate * (income - slab.lower) if income > slab.lower else Fraction(slab.fixed)
    sur = tax * t.surcharge_rate if t.surcharge_threshold is not None and income > t.surcharge_threshold else Fraction(0)
    return tax, sur, slab


def annual_tax(taxable_income: float, tax_year: int = LATEST) -> TaxResult:
    """Income tax on annual taxable salary income (salary more than 75% of taxable income)."""
    t = _table(tax_year)
    inc = Fraction(str(taxable_income))
    tax, sur, slab = _exact_tax(inc, t)
    total = _round(tax + sur)
    rng = f"{_fmt(slab.lower + 1 if slab.lower else 0)} - {_fmt(slab.upper)}" if slab.upper else f"above {_fmt(slab.lower)}"
    if slab.rate == 0:
        desc = f"{rng}: 0%"
    elif slab.fixed:
        desc = f"{rng}: {_fmt(slab.fixed)} + {float(slab.rate * 100):g}% of the amount above {_fmt(slab.lower)}"
    else:
        desc = f"{rng}: {float(slab.rate * 100):g}% of the amount above {_fmt(slab.lower)}"
    surcharged = t.surcharge_threshold is not None and inc > t.surcharge_threshold
    marginal = slab.rate * (1 + t.surcharge_rate) if surcharged else slab.rate
    return TaxResult(tax_year, _round(inc), _round(tax), _round(sur), total,
                     round(float((tax + sur) / inc), 4) if inc else 0.0, float(marginal), desc, t.law)


# ---------------------------------------------------------------------------
# Payroll: monthly deduction, take-home, gross-up
# ---------------------------------------------------------------------------


def monthly_tax(monthly_taxable_salary: float, tax_year: int = LATEST) -> int:
    """Flat monthly deduction for a salary that is the same all year: annual tax / 12."""
    t = _table(tax_year)
    tax, sur, _ = _exact_tax(Fraction(str(monthly_taxable_salary)) * 12, t)
    return _round((tax + sur) / 12)


@dataclass
class PayrollMonth:
    month: str
    taxable_salary: int
    projected_annual_income: int
    projected_annual_tax: int
    deducted_before: int
    deduction: int


MONTHS = ("Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun")


def withholding_schedule(monthly_salaries: Sequence[float], tax_year: int = LATEST,
                         start_month: int = 1) -> List[PayrollMonth]:
    """Section 149 deductions when pay changes during the year (raises, bonuses, joining mid-year).

    Each month the employer projects the annual taxable income (salary paid so far + this month's salary
    for each remaining month), computes the tax on it, and deducts the part not yet deducted spread over
    the remaining months. `start_month` is the first payroll month (1 = July, 12 = June). Bonus months
    are handled by passing the bonus in that month's salary.
    """
    t = _table(tax_year)
    if not 1 <= start_month <= 12 or len(monthly_salaries) > 13 - start_month:
        raise ValueError("salaries must fit between start_month and June")
    paid = Fraction(0)
    deducted = Fraction(0)
    out: List[PayrollMonth] = []
    n = len(monthly_salaries)
    for i, s in enumerate(monthly_salaries):
        s = Fraction(str(s))
        remaining = n - i
        projected = paid + s * remaining
        tax, sur, _ = _exact_tax(projected, t)
        due = tax + sur
        this = max(Fraction(0), (due - deducted) / remaining) if remaining else Fraction(0)
        this_r = _round(this)
        out.append(PayrollMonth(MONTHS[start_month - 1 + i], _round(s), _round(projected), _round(due),
                                _round(deducted), this_r))
        paid += s
        deducted += this_r
    # last month settles rounding so deductions add up to the tax on actual income
    final_tax, final_sur, _ = _exact_tax(paid, t)
    gap = _round(final_tax + final_sur) - _round(deducted)
    if out and gap:
        out[-1].deduction = max(0, out[-1].deduction + gap)
    return out


def take_home(monthly_gross: float, tax_year: int = LATEST, monthly_exempt: float = 0) -> Dict[str, int]:
    """Monthly take-home after income tax. `monthly_exempt`: exempt or deductible part of pay."""
    taxable = max(0.0, float(monthly_gross) - float(monthly_exempt))
    tax = monthly_tax(taxable, tax_year)
    return {"gross": round(monthly_gross), "taxable": round(taxable), "income_tax": tax,
            "take_home": round(monthly_gross) - tax}


def gross_for_take_home(monthly_take_home: float, tax_year: int = LATEST) -> int:
    """Smallest whole-rupee monthly gross whose take-home reaches the target (salary negotiation, gross-up)."""
    target = Fraction(str(monthly_take_home))
    lo, hi = int(target), int(target * 2) + 10
    while lo < hi:
        mid = (lo + hi) // 2
        if mid - monthly_tax(mid, tax_year) >= target:
            hi = mid
        else:
            lo = mid + 1
    return lo


def compare_years(taxable_income: float, years: Sequence[int] = (2026, 2027)) -> Dict[int, int]:
    return {y: annual_tax(taxable_income, y).total for y in years}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _table_text(tax_year: int) -> str:
    t = _table(tax_year)
    lines = [f"Tax year {t.year} ({t.period}), salaried individuals - {t.law}"]
    for s in t.slabs:
        rng = f"{_fmt(s.lower + 1 if s.lower else 0):>11} - {_fmt(s.upper):>11}" if s.upper else f"{'above ' + _fmt(s.lower):>25}"
        rate = f"{float(s.rate * 100):g}%"
        lines.append(f"  {rng}   {_fmt(s.fixed):>9} + {rate:>4} of the amount above {_fmt(s.lower)}")
    if t.surcharge_threshold is not None:
        lines.append(f"  surcharge: {float(t.surcharge_rate * 100):g}% of the tax where taxable income exceeds "
                     f"{_fmt(t.surcharge_threshold)}")
    else:
        lines.append("  surcharge: none on salaried income")
    lines += [f"  source: {src}" for src in t.sources]
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="pktax", description="Pakistani salaried income tax, with sources.")
    ap.add_argument("amount", nargs="?", type=float, help="taxable income (annual by default)")
    ap.add_argument("--monthly", action="store_true", help="amount is a monthly salary")
    ap.add_argument("--year", type=int, default=LATEST, help=f"tax year (default {LATEST}; 2027 = Jul 2026 - Jun 2027)")
    ap.add_argument("--net", action="store_true", help="amount is a target monthly take-home: print the gross needed")
    ap.add_argument("--table", action="store_true", help="print the rate table and its sources")
    ap.add_argument("--compare", action="store_true", help="compare all known tax years")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--version", action="version", version=f"pktax {__version__}")
    a = ap.parse_args(argv)

    if a.table or a.amount is None:
        print("\n\n".join(_table_text(y) for y in (sorted(TAX_YEARS) if a.amount is None and not a.table else [a.year])))
        return 0
    if a.net:
        g = gross_for_take_home(a.amount, a.year)
        res = {"target_take_home": round(a.amount), **take_home(g, a.year)}
        print(json.dumps(res) if a.json else
              f"Gross Rs {g:,}/month -> tax Rs {res['income_tax']:,} -> take-home Rs {res['take_home']:,} (TY{a.year})")
        return 0
    annual = a.amount * 12 if a.monthly else a.amount
    if a.compare:
        res = compare_years(annual, sorted(TAX_YEARS))
        if a.json:
            print(json.dumps(res))
        else:
            for y, v in res.items():
                print(f"TY{y}: Rs {v:,}/year  (Rs {_round(Fraction(v, 12)):,}/month)")
        return 0
    r = annual_tax(annual, a.year)
    if a.json:
        print(json.dumps(asdict(r)))
    else:
        print(f"Tax year {r.tax_year}  taxable income Rs {r.taxable_income:,}")
        print(f"  slab        {r.slab}")
        print(f"  tax         Rs {r.tax:,}" + (f"  + surcharge Rs {r.surcharge:,}" if r.surcharge else ""))
        print(f"  total       Rs {r.total:,}/year = Rs {_round(Fraction(r.total, 12)):,}/month")
        print(f"  effective   {r.effective_rate:.2%}   marginal {r.marginal_rate:.2%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
