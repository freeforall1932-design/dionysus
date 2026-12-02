"""Company financials from SEC EDGAR XBRL "companyfacts" (free, official, no API key).

Turns the raw facts into:
  * annual table (last N fiscal years) and quarterly table (last N quarters;
    Q4 is derived as FY - Q1 - Q2 - Q3 because 10-Ks only report the year)
  * TTM (sum of the last 4 quarters) for income/cash-flow items
  * ratios: margins, FCF, growth, ROE/ROA, leverage, liquidity, dilution, R&D/SBC intensity
  * valuation when a price is supplied (P/E, P/S, P/B, P/FCF, EV/Sales, EV/EBIT, yields)

Pure functions only - the network part lives in collectors.fundamentals_snapshot.
Coverage: every company that files with the SEC (US listings + foreign filers
using 20-F/40-F). Non-SEC companies (e.g. Samsung, SK Hynix) are not covered.
"""

from __future__ import annotations

from datetime import date, timedelta

TAXONOMIES = ("us-gaap", "ifrs-full", "dei")
FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A", "20-F", "20-F/A", "40-F", "40-F/A", "10-KT", "10-QT"}

# metric -> (kind, unit kind, XBRL tags in priority order; US-GAAP first, IFRS fallbacks after)
FLOW, INSTANT = "flow", "instant"
CONCEPTS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "revenue": (FLOW, "money", (
        "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet", "SalesRevenueGoodsNet",
        "RevenuesNetOfInterestExpense", "Revenue", "RevenueFromContractsWithCustomers")),
    "cost_of_revenue": (FLOW, "money", (
        "CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfSales")),
    "gross_profit": (FLOW, "money", ("GrossProfit",)),
    "research_development": (FLOW, "money", (
        "ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",
        "ResearchAndDevelopmentExpenseIncludingAcquiredInProcessCost")),
    "sga": (FLOW, "money", ("SellingGeneralAndAdministrativeExpense",)),
    "operating_income": (FLOW, "money", ("OperatingIncomeLoss", "ProfitLossFromOperatingActivities")),
    "interest_expense": (FLOW, "money", ("InterestExpense", "InterestExpenseNonoperating", "FinanceCosts")),
    "income_tax": (FLOW, "money", ("IncomeTaxExpenseBenefit", "IncomeTaxExpenseContinuingOperations")),
    "net_income": (FLOW, "money", (
        "NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss",
        "ProfitLossAttributableToOwnersOfParent")),
    "eps_basic": (FLOW, "per_share", ("EarningsPerShareBasic", "BasicEarningsLossPerShare")),
    "eps_diluted": (FLOW, "per_share", ("EarningsPerShareDiluted", "DilutedEarningsLossPerShare",
                                        "EarningsPerShareBasicAndDiluted")),
    "diluted_shares": (FLOW, "shares", ("WeightedAverageNumberOfDilutedSharesOutstanding",
                                        "WeightedAverageNumberOfShareOutstandingBasicAndDiluted")),
    "depreciation_amortization": (FLOW, "money", (
        "DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "DepreciationAmortizationAndAccretionNet",
        "DepreciationAndAmortisationExpense")),
    "stock_based_comp": (FLOW, "money", ("ShareBasedCompensation", "AllocatedShareBasedCompensationExpense")),
    "operating_cash_flow": (FLOW, "money", (
        "NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        "CashFlowsFromUsedInOperatingActivities")),
    "capex": (FLOW, "money", (
        "PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
        "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities")),
    "dividends_paid": (FLOW, "money", ("PaymentsOfDividends", "PaymentsOfDividendsCommonStock",
                                       "DividendsPaidClassifiedAsFinancingActivities")),
    "buybacks": (FLOW, "money", ("PaymentsForRepurchaseOfCommonStock",)),
    "cash": (INSTANT, "money", (
        "CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
        "Cash", "CashAndCashEquivalents")),
    "short_term_investments": (INSTANT, "money", (
        "ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
        "CurrentInvestments")),
    "inventory": (INSTANT, "money", ("InventoryNet", "Inventories")),
    "current_assets": (INSTANT, "money", ("AssetsCurrent", "CurrentAssets")),
    "total_assets": (INSTANT, "money", ("Assets",)),
    "current_liabilities": (INSTANT, "money", ("LiabilitiesCurrent", "CurrentLiabilities")),
    "total_liabilities": (INSTANT, "money", ("Liabilities",)),
    "long_term_debt": (INSTANT, "money", (
        "LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations",
        "NoncurrentPortionOfNoncurrentBorrowings")),
    "short_term_debt": (INSTANT, "money", (
        "LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings", "CurrentPortionOfNoncurrentBorrowings")),
    "equity": (INSTANT, "money", (
        "StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        "EquityAttributableToOwnersOfParent", "Equity")),
    "shares_outstanding": (INSTANT, "shares", ("EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding")),
}
FLOW_METRICS = [k for k, v in CONCEPTS.items() if v[0] == FLOW]
INSTANT_METRICS = [k for k, v in CONCEPTS.items() if v[0] == INSTANT]
# EPS for a derived Q4 / TTM is FY-minus-quarters / sum-of-quarters: a close approximation, not reported.


def _d(s: str) -> date:
    return date.fromisoformat(s[:10])


def _unit_ok(unit: str, kind: str) -> bool:
    if kind == "money":
        return len(unit) == 3 and unit.isalpha() and unit.isupper()
    if kind == "per_share":
        return unit.endswith("/shares")
    return unit == "shares"


def _tag_facts(root: dict, tag: str, unit_kind: str):
    """Yield (unit, fact) for a tag from whichever taxonomy has it."""
    for tax in TAXONOMIES:
        node = (root.get(tax) or {}).get(tag)
        if not node:
            continue
        units = node.get("units") or {}
        names = sorted((u for u in units if _unit_ok(u, unit_kind)), key=lambda u: (u not in ("USD", "USD/shares"), u))
        if names:
            for fact in units[names[0]]:
                yield names[0], fact
            return


def extract(facts_root: dict, metric: str) -> dict:
    """-> {"annual": {end: rec}, "quarter": {end: rec}, "instant": {end: rec}, "unit": str|None}.

    rec = {"val", "start", "end", "filed", "form", "tag"}. Within one tag the latest
    filing wins (restatements); across tags the higher-priority tag wins per period.
    """
    kind, unit_kind, tags = CONCEPTS[metric]
    out = {"annual": {}, "quarter": {}, "instant": {}, "unit": None}
    for tag in tags:
        per_tag: dict[tuple, dict] = {}
        for unit, fact in _tag_facts(facts_root, tag, unit_kind):
            if fact.get("form") not in FORMS and not (tag == "EntityCommonStockSharesOutstanding"):
                continue
            if fact.get("val") is None or not fact.get("end"):
                continue
            rec = {"val": float(fact["val"]), "start": fact.get("start"), "end": fact["end"],
                   "filed": fact.get("filed", ""), "form": fact.get("form"), "tag": tag, "unit": unit}
            if kind == FLOW:
                if not rec["start"]:
                    continue
                days = (_d(rec["end"]) - _d(rec["start"])).days + 1
                bucket = "annual" if 340 <= days <= 380 else "quarter" if 75 <= days <= 105 else None
                if bucket is None:
                    continue  # 6- and 9-month YTD figures
            else:
                bucket = "instant"
            key = (bucket, rec["end"])
            if key not in per_tag or rec["filed"] >= per_tag[key]["filed"]:
                per_tag[key] = rec
        for (bucket, end), rec in per_tag.items():
            if out["unit"] is None:
                out["unit"] = rec["unit"]
            if rec["unit"] != out["unit"]:
                continue
            out[bucket].setdefault(end, rec)
    if kind == FLOW and metric != "diluted_shares":  # a weighted-average share count is not additive
        _derive_q4(out)
    return out


def _derive_q4(series: dict) -> None:
    """10-Ks report the full year only; Q4 = FY - (Q1+Q2+Q3) when those three are known."""
    for end, yr in series["annual"].items():
        if end in series["quarter"]:
            continue
        y0, y1 = _d(yr["start"]), _d(end)
        qs = [q for q in series["quarter"].values()
              if q["start"] and _d(q["start"]) >= y0 - timedelta(days=7) and _d(q["end"]) < y1]
        if len(qs) != 3:
            continue
        last_end = max(_d(q["end"]) for q in qs)
        series["quarter"][end] = {"val": yr["val"] - sum(q["val"] for q in qs),
                                  "start": (last_end + timedelta(days=1)).isoformat(), "end": end,
                                  "filed": yr["filed"], "form": "derived", "tag": yr["tag"], "unit": yr["unit"],
                                  "derived": True}


def _instant_at(series: dict, end: str, tolerance_days: int = 10):
    inst = series["instant"]
    if end in inst:
        return inst[end]["val"]
    target = _d(end)
    near = [r for e, r in inst.items() if abs((_d(e) - target).days) <= tolerance_days]
    return near[0]["val"] if near else None


def _div(a, b):
    if a is None or b in (None, 0):
        return None
    return a / b


def _growth(new, old):
    if new is None or old in (None, 0):
        return None
    return (new / old - 1) * 100 if old > 0 else None  # growth from a negative base is meaningless


def _contiguous(ends: list[str], step_days=(80, 105)) -> bool:
    ds = [_d(e) for e in ends]
    return all(step_days[0] <= (b - a).days <= step_days[1] for a, b in zip(ds, ds[1:]))


def derived(row: dict) -> dict:
    """Ratios that only need one period row (margins, FCF, leverage...)."""
    rev = row.get("revenue")
    gp = row.get("gross_profit")
    if gp is None and rev is not None and row.get("cost_of_revenue") is not None:
        gp = rev - row["cost_of_revenue"]
    ocf, capex = row.get("operating_cash_flow"), row.get("capex")
    fcf = ocf - (capex or 0) if ocf is not None else None
    debt = None
    if row.get("long_term_debt") is not None or row.get("short_term_debt") is not None:
        debt = (row.get("long_term_debt") or 0) + (row.get("short_term_debt") or 0)
    liquid = None
    if row.get("cash") is not None:
        liquid = row["cash"] + (row.get("short_term_investments") or 0)
    return {
        "gross_profit": gp, "free_cash_flow": fcf, "total_debt": debt,
        "net_cash": liquid - (debt or 0) if liquid is not None else None,
        "gross_margin_pct": _pct(_div(gp, rev)), "operating_margin_pct": _pct(_div(row.get("operating_income"), rev)),
        "net_margin_pct": _pct(_div(row.get("net_income"), rev)), "fcf_margin_pct": _pct(_div(fcf, rev)),
        "rnd_pct_revenue": _pct(_div(row.get("research_development"), rev)),
        "sbc_pct_revenue": _pct(_div(row.get("stock_based_comp"), rev)),
        "current_ratio": _div(row.get("current_assets"), row.get("current_liabilities")),
        "debt_to_equity": _div(debt, row.get("equity")) if (row.get("equity") or 0) > 0 else None,
        "liabilities_to_assets": _div(row.get("total_liabilities"), row.get("total_assets")),
    }


def _pct(x):
    return x * 100 if x is not None else None


def analyze(companyfacts: dict, years: int = 5, quarters: int = 8) -> dict:
    root = (companyfacts or {}).get("facts") or {}
    series = {m: extract(root, m) for m in CONCEPTS}
    currency = next((series[m]["unit"] for m in ("revenue", "net_income", "total_assets") if series[m]["unit"]), None)

    anchor = next((m for m in ("revenue", "net_income", "operating_cash_flow") if series[m]["annual"]), None)
    annual_ends = sorted(series[anchor]["annual"])[-(years + 1):] if anchor else []
    q_anchor = next((m for m in ("revenue", "net_income", "operating_cash_flow") if series[m]["quarter"]), None)
    quarter_ends = sorted(series[q_anchor]["quarter"])[-max(quarters + 4, 8):] if q_anchor else []

    def row_for(end: str, bucket: str) -> dict:
        r = {"period_end": end}
        for m in FLOW_METRICS:
            rec = series[m][bucket].get(end)
            r[m] = rec["val"] if rec else None
            if rec and rec.get("derived"):
                r.setdefault("derived_q4", True)
        for m in INSTANT_METRICS:
            r[m] = _instant_at(series[m], end)
        r.update(derived(r))
        return r

    annual = [row_for(e, "annual") for e in annual_ends]
    for r in annual:
        r["fiscal_year"] = f"FY{r['period_end'][:4]}"
    for prev, cur in zip(annual, annual[1:]):
        cur["revenue_growth_pct"] = _growth(cur["revenue"], prev["revenue"])
        cur["net_income_growth_pct"] = _growth(cur["net_income"], prev["net_income"])
        cur["eps_growth_pct"] = _growth(cur["eps_diluted"], prev["eps_diluted"])
        cur["fcf_growth_pct"] = _growth(cur["free_cash_flow"], prev["free_cash_flow"])
        cur["share_count_change_pct"] = _growth(cur["diluted_shares"], prev["diluted_shares"])
        avg_eq = _avg(cur.get("equity"), prev.get("equity"))
        avg_as = _avg(cur.get("total_assets"), prev.get("total_assets"))
        cur["roe_pct"] = _pct(_div(cur["net_income"], avg_eq)) if (avg_eq or 0) > 0 else None
        cur["roa_pct"] = _pct(_div(cur["net_income"], avg_as))
    shown_annual = annual[-years:]

    qrows = [row_for(e, "quarter") for e in quarter_ends]
    for i, r in enumerate(qrows):
        yoy = next((p for p in qrows[:i] if 350 <= (_d(r["period_end"]) - _d(p["period_end"])).days <= 380), None)
        r["revenue_growth_yoy_pct"] = _growth(r["revenue"], yoy["revenue"]) if yoy else None
        r["eps_growth_yoy_pct"] = _growth(r["eps_diluted"], yoy["eps_diluted"]) if yoy else None

    ttm = _ttm(qrows)
    prior = _ttm(qrows[:-4]) if len(qrows) >= 8 else None
    if ttm and prior:
        ttm["revenue_growth_pct"] = _growth(ttm.get("revenue"), prior.get("revenue"))
        ttm["net_income_growth_pct"] = _growth(ttm.get("net_income"), prior.get("net_income"))
        ttm["eps_growth_pct"] = _growth(ttm.get("eps_diluted"), prior.get("eps_diluted"))
    if ttm:
        avg_eq = _avg(ttm.get("equity"), prior.get("equity") if prior else None) or ttm.get("equity")
        ttm["roe_pct"] = _pct(_div(ttm.get("net_income"), avg_eq)) if (avg_eq or 0) > 0 else None
        ttm["roa_pct"] = _pct(_div(ttm.get("net_income"), ttm.get("total_assets")))

    so = series["shares_outstanding"]["instant"]
    latest_shares = so[max(so)]["val"] if so else None
    cagr = None
    if len(shown_annual) >= 4 and shown_annual[0]["revenue"] and shown_annual[-1]["revenue"] and shown_annual[0]["revenue"] > 0:
        n = len(shown_annual) - 1
        cagr = ((shown_annual[-1]["revenue"] / shown_annual[0]["revenue"]) ** (1 / n) - 1) * 100
    return {
        "entity": companyfacts.get("entityName"), "cik": companyfacts.get("cik"), "currency": currency,
        "annual": shown_annual, "quarterly": qrows[-quarters:], "ttm": ttm,
        "shares_outstanding": latest_shares, "shares_outstanding_date": max(so) if so else None,
        "revenue_cagr_pct": cagr, "revenue_cagr_years": len(shown_annual) - 1 if cagr is not None else None,
        "latest_period_end": quarter_ends[-1] if quarter_ends else (annual_ends[-1] if annual_ends else None),
        "concepts_missing": [m for m in ("revenue", "net_income", "operating_cash_flow", "equity", "eps_diluted")
                             if not (series[m]["annual"] or series[m]["quarter"] or series[m]["instant"])],
    }


def _avg(a, b):
    if a is None:
        return None
    return (a + b) / 2 if b is not None else a


def _ttm(qrows: list[dict]) -> dict | None:
    last4 = qrows[-4:]
    if len(last4) < 4 or not _contiguous([r["period_end"] for r in last4]):
        return None
    out = {"period_end": last4[-1]["period_end"], "quarters": [r["period_end"] for r in last4]}
    for m in FLOW_METRICS:
        vals = [r.get(m) for r in last4]
        if m == "diluted_shares":
            out[m] = next((v for v in reversed(vals) if v is not None), None)
        else:
            out[m] = sum(vals) if all(v is not None for v in vals) else None
    for m in INSTANT_METRICS:
        out[m] = last4[-1].get(m)
    out.update(derived(out))
    return out


def valuation(fa: dict, price: float | None, price_currency: str = "USD") -> dict:
    """Price-based multiples. Needs statements in the same currency as the price."""
    if not price or not fa:
        return {}
    if fa.get("currency") and fa["currency"] != price_currency:
        return {"note": f"statements are in {fa['currency']}, price in {price_currency} - multiples skipped"}
    base = fa.get("ttm") or (fa.get("annual") or [{}])[-1]
    shares = fa.get("shares_outstanding") or base.get("diluted_shares")
    if not shares:
        return {"price": price, "note": "no share count reported"}
    mcap = price * shares
    debt, cash = base.get("total_debt") or 0, (base.get("cash") or 0) + (base.get("short_term_investments") or 0)
    ev = mcap + debt - cash
    eps = base.get("eps_diluted")
    ni, rev, fcf, ebit = base.get("net_income"), base.get("revenue"), base.get("free_cash_flow"), base.get("operating_income")
    pos = lambda x: x if x is not None and x > 0 else None  # noqa: E731 - multiples on losses are meaningless
    return {
        "price": price, "basis": "TTM" if fa.get("ttm") else "last fiscal year",
        "market_cap": mcap, "enterprise_value": ev,
        "pe": _div(price, pos(eps)) if eps else _div(mcap, pos(ni)),
        "ps": _div(mcap, pos(rev)), "pb": _div(mcap, pos(base.get("equity"))),
        "p_fcf": _div(mcap, pos(fcf)), "ev_sales": _div(ev, pos(rev)), "ev_ebit": _div(ev, pos(ebit)),
        "earnings_yield_pct": _pct(_div(ni, mcap)), "fcf_yield_pct": _pct(_div(fcf, mcap)),
        "dividend_yield_pct": _pct(_div(base.get("dividends_paid"), mcap)),
        "buyback_yield_pct": _pct(_div(base.get("buybacks"), mcap)),
        "note": "ADRs: share count may differ from ADS count (check the ADR ratio).",
    }


def filings(submissions: dict, limit: int = 12) -> dict:
    """Recent 10-K/10-Q/8-K/20-F/6-K plus earnings releases (8-K item 2.02)."""
    s = submissions or {}
    rec = (s.get("filings") or {}).get("recent") or {}
    cik = str(s.get("cik") or "").lstrip("0")
    n = len(rec.get("form") or [])
    keep = {"10-K", "10-Q", "8-K", "20-F", "6-K", "40-F", "10-K/A", "10-Q/A"}
    rows, earnings = [], []
    for i in range(n):
        form = rec["form"][i]
        if form not in keep:
            continue
        accn = rec["accessionNumber"][i]
        doc = (rec.get("primaryDocument") or [""] * n)[i]
        row = {"form": form, "filed": rec["filingDate"][i], "period": (rec.get("reportDate") or [""] * n)[i],
               "items": (rec.get("items") or [""] * n)[i],
               "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/{doc}"}
        if form == "8-K" and "2.02" in (row["items"] or ""):
            earnings.append(row)
        rows.append(row)
    return {
        "company": {k: s.get(k) for k in ("name", "tickers", "exchanges", "sicDescription", "fiscalYearEnd",
                                          "stateOfIncorporation", "category")},
        "recent": rows[:limit], "earnings_releases": earnings[:4],
        "last_10k": next((r for r in rows if r["form"] in ("10-K", "20-F", "40-F")), None),
        "last_10q": next((r for r in rows if r["form"] == "10-Q"), None),
    }


def summary(fa: dict, val: dict) -> dict:
    """Compact block for snapshots / alerts / LLM prompts."""
    t = fa.get("ttm") or {}
    last = (fa.get("annual") or [{}])[-1]
    pick = lambda d, keys: {k: d.get(k) for k in keys if d.get(k) is not None}  # noqa: E731
    keys = ("revenue", "net_income", "eps_diluted", "free_cash_flow", "gross_margin_pct", "operating_margin_pct",
            "net_margin_pct", "fcf_margin_pct", "revenue_growth_pct", "eps_growth_pct", "roe_pct", "net_cash",
            "debt_to_equity", "current_ratio")
    return {"currency": fa.get("currency"), "latest_period_end": fa.get("latest_period_end"),
            "ttm": pick(t, keys), "last_fiscal_year": {"fiscal_year": last.get("fiscal_year"), **pick(last, keys)},
            "revenue_cagr_pct": fa.get("revenue_cagr_pct"),
            "valuation": pick(val, ("market_cap", "pe", "ps", "pb", "p_fcf", "ev_ebit", "fcf_yield_pct"))}
