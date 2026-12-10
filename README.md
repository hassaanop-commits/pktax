# pktax

**Pakistani salaried income tax as code, with the source for every rate.** It computes annual tax, the monthly Section 149 deduction (including mid-year raises, bonuses and mid-year joiners), take-home pay, and the gross salary needed for a target take-home. Exact arithmetic, zero dependencies.

Pakistan's salaried tax slabs change almost every June with the Finance Act. Payroll systems, HR tools and offer-letter calculators then quietly fall behind. Web calculators also mix up tax years: tax year 2027 is **1 July 2026 – 30 June 2027**, named after the June it ends in. `pktax` keeps each year's table as data, with the law and the sources it was taken from, so every number can be checked.

```text
$ pktax 450000 --monthly
Tax year 2027  taxable income Rs 5,400,000
  slab        4,100,001 - 5,600,000: 541,000 + 29% of the amount above 4,100,000
  tax         Rs 918,000
  total       Rs 918,000/year = Rs 76,500/month
  effective   17.00%   marginal 29.00%

$ pktax 450000 --monthly --compare
TY2026: Rs 1,071,000/year  (Rs 89,250/month)
TY2027: Rs 918,000/year  (Rs 76,500/month)

$ pktax 300000 --net
Gross Rs 346,479/month -> tax Rs 46,479 -> take-home Rs 300,000 (TY2027)
```

## Rate tables

**Tax year 2027** (1 July 2026 – 30 June 2027), Finance Act 2026:

| Taxable income (Rs) | Tax |
|---|---|
| up to 600,000 | 0% |
| 600,001 – 1,200,000 | 1% of the amount above 600,000 |
| 1,200,001 – 2,200,000 | 6,000 + 11% of the amount above 1,200,000 |
| 2,200,001 – 3,200,000 | 116,000 + 20% of the amount above 2,200,000 |
| 3,200,001 – 4,100,000 | 316,000 + 25% of the amount above 3,200,000 |
| 4,100,001 – 5,600,000 | 541,000 + 29% of the amount above 4,100,000 |
| 5,600,001 – 7,000,000 | 976,000 + 32% of the amount above 5,600,000 |
| above 7,000,000 | 1,424,000 + 35% of the amount above 7,000,000 |

There is no surcharge on salaried income from tax year 2027.

**Tax year 2026** (1 July 2025 – 30 June 2026), Finance Act 2025: six slabs at 0 / 1 / 11 / 23 / 30 / 35%, plus a **9% surcharge on the tax** where taxable income exceeds Rs 10 million. The surcharge applies to the whole tax once income crosses Rs 10m, so there is a jump at that point. `pktax` reproduces this rather than smoothing it.

Sources:
- [KPMG, *A Brief of Finance Act 2026*](https://assets.kpmg.com/content/dam/kpmgsites/pk/pdf/2026/07/A%20Brief%20of%20Finance%20Act%202026.pdf.coredownload.inline.pdf) (tax year 2027 rate card; salaried income exempted from the surcharge)
- [KPMG, *Withholding Tax Rate Card TY 2026*](https://assets.kpmg.com/content/dam/kpmg/pk/pdf/2025/07/Withholding%20Tax-Collection-Deduction%20Rate-Card-TY-2026.pdf) (Section 149 table and the 9% surcharge)
- [PwC Worldwide Tax Summaries, sample calculation 2026/27](https://taxsummaries.pwc.com/pakistan/individual/sample-personal-income-tax-calculation) (taxable income 5,350,000 → tax 903,500, used as an independent test)

The tests also check that every table is internally consistent: each slab's fixed amount equals the tax at the top of the slab below, so there are no jumps, and rates never fall. Run `pktax --table` to print a table with its sources.

### What the Finance Act 2026 changed (monthly salary, all of it taxable)

| Monthly salary | Tax TY2026 | Tax TY2027 | Saving / month |
|---:|---:|---:|---:|
| 100,000 | 500 | 500 | 0 |
| 200,000 | 13,500 | 13,000 | 500 |
| 300,000 | 38,833 | 34,667 | 4,167 |
| 500,000 | 106,750 | 92,000 | 14,750 |
| 800,000 | 211,750 | 194,500 | 17,250 |
| 1,000,000 | 307,108 | 264,500 | 42,608 |

The Rs 1,000,000 row includes the end of the 9% surcharge, which applied above Rs 10m a year in TY2026.

## Install

```bash
pip install git+https://github.com/hassaanop-commits/pktax.git
```

It needs no dependencies (Python ≥ 3.10). You can also copy `pktax.py`.

## Usage

```python
from pktax import annual_tax, monthly_tax, take_home, gross_for_take_home, withholding_schedule, tax_year_for

annual_tax(5_350_000, tax_year=2027)
# TaxResult(tax_year=2027, taxable_income=5350000, tax=903500, surcharge=0, total=903500,
#           effective_rate=0.1689, marginal_rate=0.29, slab='4,100,001 - 5,600,000: 541,000 + 29% ...', law='Finance Act 2026 ...')

monthly_tax(300_000)                 # 34667
take_home(300_000)                   # {'gross': 300000, 'taxable': 300000, 'income_tax': 34667, 'take_home': 265333}
gross_for_take_home(250_000)         # smallest gross whose take-home is at least 250,000
tax_year_for(2026, 7)                # 2027

# Raise in January: deductions re-spread over the remaining months, and the year adds up exactly
for m in withholding_schedule([200_000] * 6 + [250_000] * 6, tax_year=2027):
    print(m.month, m.deduction)      # Jul..Dec 13,000; Jan..Jun 23,000; total 216,000 = tax on 2,700,000

# Joined in January with a bonus in June
withholding_schedule([400_000] * 5 + [900_000], tax_year=2027, start_month=7)
```

`withholding_schedule` uses the projection method payroll systems use for Section 149. Each month it projects the year's taxable income (paid so far, plus the current salary for each remaining month), computes the tax on that, and spreads the part not yet deducted over the remaining months. The last month absorbs rounding, so the deductions always add up to the tax on the income actually paid.

All arithmetic uses exact fractions, and amounts are rounded half-up to whole rupees only at the end.

## Scope and limits

- **Salaried individuals only.** This means salary is more than 75% of taxable income. Business individuals and AOPs have a different table (not included).
- **Takes taxable income.** Exemptions and deductible allowances (for example Zakat paid to approved institutions, or an exempt medical allowance) are your input: subtract them first, or pass `monthly_exempt` to `take_home`. Tax credits and minimum-tax rules are not modelled.
- **Tax years 2026 and 2027 are included.** Adding a year is one entry in `TAX_YEARS`, with its sources. Pull requests should cite the Finance Act or a reputable rate card.
- **Not tax advice.** Check the FBR's official rate card for your case.

## License

MIT
