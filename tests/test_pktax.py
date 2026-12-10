import json
import os
import sys
from fractions import Fraction

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pktax  # noqa: E402


def test_doctest_in_module():
    import doctest
    assert doctest.testmod(pktax).failed == 0


def test_pwc_worked_example_tax_year_2027():
    # PwC Worldwide Tax Summaries, Pakistan, sample calculation 2026/27: taxable 5,350,000 -> 541,000 + 362,500
    r = pktax.annual_tax(5_350_000, 2027)
    assert (r.tax, r.surcharge, r.total) == (903_500, 0, 903_500)


@pytest.mark.parametrize("year,income,expected", [
    (2027, 600_000, 0), (2027, 1_200_000, 6_000), (2027, 2_200_000, 116_000), (2027, 3_200_000, 316_000),
    (2027, 4_100_000, 541_000), (2027, 5_600_000, 976_000), (2027, 7_000_000, 1_424_000),
    (2026, 600_000, 0), (2026, 1_200_000, 6_000), (2026, 2_200_000, 116_000), (2026, 3_200_000, 346_000),
    (2026, 4_100_000, 616_000),
])
def test_each_fixed_amount_is_the_tax_at_the_slab_boundary(year, income, expected):
    assert pktax.annual_tax(income, year).total == expected


@pytest.mark.parametrize("year", sorted(pktax.TAX_YEARS))
def test_tables_are_continuous_and_ordered(year):
    t = pktax.TAX_YEARS[year]
    for a, b in zip(t.slabs, t.slabs[1:]):
        assert a.upper == b.lower
        assert a.fixed + a.rate * (a.upper - a.lower) == b.fixed     # no jump at any boundary
        assert b.rate >= a.rate


def test_surcharge_tax_year_2026_only_above_10_million():
    assert pktax.annual_tax(10_000_000, 2026).surcharge == 0
    r = pktax.annual_tax(12_000_000, 2026)
    assert r.tax == 3_381_000 and r.surcharge == 304_290
    assert pktax.annual_tax(12_000_000, 2027).surcharge == 0       # abolished for salaried by Finance Act 2026


def test_relief_in_tax_year_2027():
    assert pktax.compare_years(2_000_000) == {2026: 94_000, 2027: 94_000}   # unchanged up to 2.2m
    c = pktax.compare_years(6_000_000)
    assert c[2027] < c[2026]


def test_monthly_and_take_home():
    assert pktax.monthly_tax(300_000, 2027) == 34_667
    assert pktax.take_home(300_000, 2027)["take_home"] == 265_333


def test_gross_up_is_minimal():
    g = pktax.gross_for_take_home(250_000, 2027)
    assert pktax.take_home(g, 2027)["take_home"] >= 250_000
    assert pktax.take_home(g - 1, 2027)["take_home"] < 250_000


def test_withholding_schedule_with_mid_year_raise_adds_up():
    s = pktax.withholding_schedule([200_000] * 6 + [250_000] * 6, 2027)
    assert [m.month for m in s][:2] == ["Jul", "Aug"]
    assert [m.deduction for m in s] == [13_000] * 6 + [23_000] * 6
    assert sum(m.deduction for m in s) == pktax.annual_tax(2_700_000, 2027).total


def test_withholding_schedule_joining_in_january_with_bonus():
    s = pktax.withholding_schedule([400_000, 400_000, 400_000, 400_000, 400_000, 900_000], 2027, start_month=7)
    assert s[0].month == "Jan"
    assert sum(m.deduction for m in s) == pktax.annual_tax(2_900_000, 2027).total


def test_tax_year_for_dates():
    assert pktax.tax_year_for(2026, 7) == 2027
    assert pktax.tax_year_for(2026, 6) == 2026


def test_unknown_year_and_negative_income():
    with pytest.raises(ValueError):
        pktax.annual_tax(1_000_000, 2019)
    with pytest.raises(ValueError):
        pktax.annual_tax(-1, 2027)


def test_every_year_cites_a_source():
    for t in pktax.TAX_YEARS.values():
        assert t.law and t.sources


def test_cli(capsys):
    assert pktax.main(["5350000", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["total"] == 903_500
    assert pktax.main(["250000", "--net", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["take_home"] >= 250_000
