"""Offline fake of the Binance endpoints, shaped like the documented responses."""

from __future__ import annotations

import json
import math
import urllib.parse


def klines(n=300, start=100.0, drift=0.002, t0=1_760_000_000_000, step=3_600_000):
    rows, p = [], start
    for i in range(n):
        o = p
        p = p * (1 + drift + 0.01 * math.sin(i / 5))
        h, l = max(o, p) * 1.004, min(o, p) * 0.996
        v = 1000 + 10 * i
        rows.append([t0 + i * step, f"{o:.4f}", f"{h:.4f}", f"{l:.4f}", f"{p:.4f}", f"{v}", t0 + (i + 1) * step - 1,
                     f"{v * p:.2f}", 500, f"{v * 0.55}", f"{v * 0.55 * p:.2f}", "0"])
    return rows


def depth(mid=200.0, levels=50):
    return {"lastUpdateId": 1,
            "bids": [[f"{mid * (1 - 0.0005 * (i + 1)):.4f}", "3.0" if i < 10 else "1.0"] for i in range(levels)],
            "asks": [[f"{mid * (1 + 0.0005 * (i + 1)):.4f}", "1.0"] for i in range(levels)]}


def ratio_rows(key, start, end, n=48, extra=None):
    return [{"symbol": "BTCUSDT", key: f"{start + (end - start) * i / (n - 1):.4f}", "timestamp": i, **(extra or {})}
            for i in range(n)]


TICKERS = [
    {"symbol": "BTCUSDT", "lastPrice": "200.0", "priceChangePercent": "3.5", "quoteVolume": "900000000", "count": 10},
    {"symbol": "ETHUSDT", "lastPrice": "50.0", "priceChangePercent": "-6.1", "quoteVolume": "400000000", "count": 9},
    {"symbol": "DOGEUSDT", "lastPrice": "0.2", "priceChangePercent": "12.0", "quoteVolume": "90000000", "count": 8},
    {"symbol": "TINYUSDT", "lastPrice": "1", "priceChangePercent": "80.0", "quoteVolume": "1000", "count": 1},
    {"symbol": "ETHBTC", "lastPrice": "0.05", "priceChangePercent": "1.0", "quoteVolume": "900000000", "count": 1},
]

FUT_INFO = {"symbols": [
    {"symbol": "BTCUSDT", "contractType": "PERPETUAL", "baseAsset": "BTC", "status": "TRADING"},
    {"symbol": "TSLAUSDT", "contractType": "TRADIFI_PERPETUAL", "baseAsset": "TSLA", "status": "TRADING",
     "underlyingType": "EQUITY", "underlyingSubType": ["US Stock"]},
    {"symbol": "XAUUSDT", "contractType": "TRADIFI_PERPETUAL", "baseAsset": "XAU", "status": "TRADING",
     "underlyingType": "COMMODITY"},
]}

TSTOCK_LIST = [
    {"chainId": "1", "contractAddress": "0xeth", "symbol": "AAPLon", "ticker": "AAPL", "type": 1, "multiplier": "1.01"},
    {"chainId": "56", "contractAddress": "0xbsc", "symbol": "AAPLon", "ticker": "AAPL", "type": 1, "multiplier": "1.01"},
]

TSTOCK_DYNAMIC = {
    "symbol": "AAPLon", "ticker": "AAPL",
    "tokenInfo": {"price": "232.30", "priceChangePct24h": "0.35", "totalHolders": "1023", "sharesMultiplier": "1.01",
                  "marketCap": "7116321.02", "volume24h": "11400000000", "fdv": "7116321.02",
                  "circulatingSupply": "30634"},
    "stockInfo": {"price": "228.00", "priceHigh52w": "260", "priceLow52w": "160", "priceToEarnings": "29.9",
                  "dividendYield": "0.44", "marketCap": "3400000000000", "volume": "50000000",
                  "averageVolume": "40000000", "sharesOutstanding": "14900000000", "turnoverRate": "0.34",
                  "amplitude": "1.8", "priceToBook": "52.1", "lastCashAmount": "0.26"},
    "statusInfo": {"openState": True, "marketStatus": "regular", "reasonCode": None, "reasonMsg": None},
    "limitInfo": {"maxAttestationCount": "100", "maxActiveNotionalValue": "250000"},
}

AUDIT = {"requestId": "x", "hasResult": True, "isSupported": True, "riskLevelEnum": "MEDIUM", "riskLevel": 2,
         "extraInfo": {"buyTax": "0", "sellTax": "6", "isVerified": True},
         "riskItems": [{"id": "TRADE_RISK", "details": [
             {"title": "High sell tax", "isHit": True, "riskType": "CAUTION"},
             {"title": "Honeypot Risk Not Found", "isHit": False, "riskType": "RISK"}]}]}


# ------------------------------------------------------------------ SEC EDGAR
SEC_TICKERS = {"0": {"cik_str": 1318605, "ticker": "TSLA", "title": "Tesla, Inc."},
               "1": {"cik_str": 1067983, "ticker": "BRK-B", "title": "BERKSHIRE HATHAWAY INC"},
               "2": {"cik_str": 1046179, "ticker": "TSM", "title": "TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD"}}

# fiscal year (calendar) -> annual revenue; quarters are 22/24/25% of the year, Q4 (10-K only) the remaining 29%
SEC_REVENUE = {2019: 24.6e9, 2020: 31.5e9, 2021: 53.8e9, 2022: 81.5e9, 2023: 96.8e9, 2024: 97.7e9, 2025: 100.0e9}
Q_SHARE = (0.22, 0.24, 0.25)
Q_DATES = (("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"))


def _fact(val, end, form, filed, start=None, fy=None, fp=None):
    f = {"end": end, "val": val, "accn": "0001-x", "fy": fy, "fp": fp, "form": form, "filed": filed}
    if start:
        f["start"] = start
    return f


def _flow(by_year: dict, ratio=1.0, ytd=True):
    """10-K annual + 10-Q quarterly (+ 6/9-month YTD noise) facts for a flow concept."""
    out = []
    for y, total in by_year.items():
        v = total * ratio
        out.append(_fact(v, f"{y}-12-31", "10-K", f"{y + 1}-01-29", f"{y}-01-01", y, "FY"))
        for (a, b), share in zip(Q_DATES, Q_SHARE):
            out.append(_fact(v * share, f"{y}-{b}", "10-Q", f"{y}-{b[:2]}-28", f"{y}-{a}", y, "Q"))
        if ytd:
            out.append(_fact(v * (Q_SHARE[0] + Q_SHARE[1]), f"{y}-06-30", "10-Q", f"{y}-07-28", f"{y}-01-01", y, "Q2"))
            out.append(_fact(v * sum(Q_SHARE), f"{y}-09-30", "10-Q", f"{y}-10-28", f"{y}-01-01", y, "Q3"))
    return out


def _instant(by_year: dict, ratio):
    out = []
    for y, total in by_year.items():
        out.append(_fact(total * ratio, f"{y}-12-31", "10-K", f"{y + 1}-01-29", None, y, "FY"))
        for _, b in Q_DATES:
            out.append(_fact(total * ratio, f"{y}-{b}", "10-Q", f"{y}-{b[:2]}-28", None, y, "Q"))
    return out


def sec_companyfacts():
    rev = SEC_REVENUE
    old = {y: v for y, v in rev.items() if y <= 2020}
    new = {y: v for y, v in rev.items() if y >= 2021}
    usd = lambda facts: {"units": {"USD": facts}}  # noqa: E731
    gaap = {
        # tag switch: SalesRevenueNet up to FY2020, RevenueFromContract... from FY2021
        "SalesRevenueNet": usd(_flow(old)),
        "RevenueFromContractWithCustomerExcludingAssessedTax": usd(_flow({**new})),
        "CostOfRevenue": usd(_flow(rev, 0.80)),
        "OperatingIncomeLoss": usd(_flow(rev, 0.10)),
        "ResearchAndDevelopmentExpense": usd(_flow(rev, 0.05)),
        "NetIncomeLoss": usd(_flow(rev, 0.08)),
        "NetCashProvidedByUsedInOperatingActivities": usd(_flow(rev, 0.15)),
        "PaymentsToAcquirePropertyPlantAndEquipment": usd(_flow(rev, 0.09)),
        "ShareBasedCompensation": usd(_flow(rev, 0.02)),
        "EarningsPerShareDiluted": {"units": {"USD/shares": _flow({y: v / 3.5e9 for y, v in rev.items()}, 0.08)}},
        "WeightedAverageNumberOfDilutedSharesOutstanding": {"units": {"shares": [
            f for f in _flow({y: 3.5e9 for y in rev}, ytd=False)]}},
        "CashAndCashEquivalentsAtCarryingValue": usd(_instant(rev, 0.20)),
        "LongTermDebtNoncurrent": usd(_instant(rev, 0.05)),
        "AssetsCurrent": usd(_instant(rev, 0.50)),
        "LiabilitiesCurrent": usd(_instant(rev, 0.30)),
        "Assets": usd(_instant(rev, 1.20)),
        "Liabilities": usd(_instant(rev, 0.50)),
        "StockholdersEquity": usd(_instant(rev, 0.70)),
    }
    # weighted-average shares: quarterly values must equal ~3.5B (not 22% of it)
    for f in gaap["WeightedAverageNumberOfDilutedSharesOutstanding"]["units"]["shares"]:
        f["val"] = 3.5e9
    # restatement: the FY2023 10-K originally said 96.0B; the FY2024 10-K restated it to 96.8B
    gaap["RevenueFromContractWithCustomerExcludingAssessedTax"]["units"]["USD"].append(
        _fact(96.0e9, "2023-12-31", "10-K", "2024-01-20", "2023-01-01", 2023, "FY"))
    return {"cik": 1318605, "entityName": "Tesla, Inc.", "facts": {
        "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
            _fact(3.40e9, "2025-01-20", "10-K", "2025-01-29"), _fact(3.45e9, "2025-10-15", "10-Q", "2025-10-23")]}}},
        "us-gaap": gaap}}


def sec_submissions():
    forms = ["10-Q", "8-K", "4", "10-K", "8-K"]
    return {"cik": "0001318605", "name": "Tesla, Inc.", "tickers": ["TSLA"], "exchanges": ["Nasdaq"],
            "sicDescription": "Motor Vehicles & Passenger Car Bodies", "fiscalYearEnd": "1231",
            "filings": {"recent": {
                "form": forms, "accessionNumber": [f"0001628280-25-00000{i}" for i in range(5)],
                "filingDate": ["2025-10-23", "2025-10-22", "2025-10-01", "2025-01-29", "2025-01-29"],
                "reportDate": ["2025-09-30", "2025-10-22", "", "2024-12-31", "2025-01-29"],
                "items": ["", "2.02,9.01", "", "", "2.02"],
                "primaryDocument": ["tsla-20250930.htm", "ex99.htm", "f4.xml", "tsla-20241231.htm", "ex99.htm"]}}}


def bapi(data):
    return {"code": "000000", "data": data, "success": True}


def route(path: str, q: dict, body):
    if path == "/api/v3/ticker/24hr":
        if "symbol" in q:
            return next((t for t in TICKERS if t["symbol"] == q["symbol"]), None) or (400, {"code": -1121, "msg": "Invalid symbol."})
        return TICKERS
    if path in ("/api/v3/klines", "/fapi/v1/klines"):
        if q.get("symbol") == "TSLAUSDT" and path == "/api/v3/klines":
            return 400, {"code": -1121, "msg": "Invalid symbol."}
        return klines(int(q.get("limit", 300)))
    if path in ("/api/v3/depth", "/fapi/v1/depth"):
        return depth()
    if path == "/fapi/v1/ticker/24hr":
        if "symbol" in q:
            return {"symbol": q["symbol"], "lastPrice": "410.5", "priceChangePercent": "2.0", "quoteVolume": "50000000"}
        return [{"symbol": "TSLAUSDT", "lastPrice": "410.5", "priceChangePercent": "2.0", "quoteVolume": "50000000"},
                {"symbol": "XAUUSDT", "lastPrice": "4000", "priceChangePercent": "-1.0", "quoteVolume": "20000000"},
                {"symbol": "BTCUSDT", "lastPrice": "200", "priceChangePercent": "3.0", "quoteVolume": "900000000"}]
    if path == "/fapi/v1/premiumIndex":
        one = {"symbol": q.get("symbol", "BTCUSDT"), "markPrice": "200.2", "indexPrice": "200.0",
               "lastFundingRate": "0.0006", "nextFundingTime": 1}
        if "symbol" in q:
            return one
        return [one, {"symbol": "ETHUSDT", "markPrice": "50", "indexPrice": "50", "lastFundingRate": "-0.0004"},
                {"symbol": "TSLAUSDT", "markPrice": "410", "indexPrice": "410", "lastFundingRate": "0.002"}]
    if path == "/fapi/v1/openInterest":
        return {"symbol": q["symbol"], "openInterest": "12345.6"}
    if path == "/futures/data/openInterestHist":
        return [{"sumOpenInterest": "1", "sumOpenInterestValue": str(1_000_000 + 2_000 * i)} for i in range(48)]
    if path == "/futures/data/globalLongShortAccountRatio":
        return ratio_rows("longShortRatio", 1.2, 1.5)
    if path == "/futures/data/topLongShortPositionRatio":
        return ratio_rows("longShortRatio", 1.0, 2.8)
    if path == "/futures/data/takerlongshortRatio":
        return ratio_rows("buySellRatio", 0.9, 1.1)
    if path == "/fapi/v1/fundingRate":
        return [{"symbol": "BTCUSDT", "fundingRate": "0.0001" if i % 3 else "-0.0001", "fundingTime": i} for i in range(30)]
    if path == "/fapi/v1/exchangeInfo":
        return FUT_INFO
    if path.endswith("/rwa/stock/detail/list/ai"):
        return bapi(TSTOCK_LIST)
    if path.endswith("/rwa/dynamic/ai"):
        return bapi(TSTOCK_DYNAMIC)
    if path.endswith("/rwa/meta/ai"):
        return bapi({"name": "Apple (Ondo Tokenized)", "dailyAttestationReports": "/static/att/daily.pdf",
                     "companyInfo": {"companyName": "Apple Inc.", "industry": "Consumer Electronics", "ceo": "Tim Cook",
                                     "conceptsEn": ["Smartphones"], "homepageUrl": "https://www.apple.com",
                                     "description": "Designs iPhone, Mac and services."}})
    if path.endswith("/rwa/market/status/ai"):
        return bapi({"openState": True, "nextOpen": "2026-11-28T09:00:00Z", "nextClose": "2026-11-27T21:00:00Z"})
    if path.endswith("/dex/market/token/kline/ai"):
        return bapi({"klineInfos": [[r[0], r[1], r[2], r[3], r[4], "0", r[6]] for r in klines(120, start=150)],
                     "decimals": 5})
    if path.endswith("/market/token/search/ai"):
        return bapi([{"chainId": "56", "contractAddress": "0xcake", "symbol": "CAKE", "name": "PancakeSwap",
                      "price": "2.5", "percentChange24h": "4.2", "volume24h": "9000000", "marketCap": "700000000",
                      "liquidity": "30000000"},
                     {"chainId": "56", "contractAddress": "0xfake", "symbol": "CAKE", "name": "Fake Cake",
                      "price": "0.0001", "volume24h": "10"}])
    if path.endswith("/token/meta/info/ai"):
        return bapi({"name": "PancakeSwap", "links": [{"label": "website", "link": "https://pancakeswap.finance"}]})
    if path.endswith("/token/dynamic/info/ai"):
        return bapi({"price": "2.51", "liquidity": "30100000", "holders": "1500000", "volume24h": "9100000",
                     "volume24hBuy": "5000000", "volume24hSell": "4100000"})
    if path.endswith("/security/token/audit"):
        assert body and body.get("binanceChainId") == "56" and body.get("requestId"), body
        return bapi(AUDIT)
    if path == "/u-kline/v1/k-line/candles":
        assert q.get("platform") == "bsc" and q.get("address") == "0xcake", q
        return {"data": [[r[1], r[2], r[3], r[4], r[5], r[0], 10] for r in klines(100, start=2.0)],
                "status": {"error_code": "0"}}
    if path.endswith("/rank/list/ai") or path.endswith("/leaderboard/ai") or path.endswith("/inflow/rank/query/ai") \
            or path.endswith("/signal/smart-money/ai"):
        return bapi({"tokens": [{"symbol": "AAA", "price": "1", "percentChange24h": "10"}],
                     "leaderBoardList": [{"metaInfo": {"symbol": "AAA"},
                                          "socialHypeInfo": {"sentiment": "Positive", "socialHype": 99,
                                                             "socialSummaryBrief": "buzz"}}]}
                    if "inflow" not in path and "signal" not in path else
                    [{"tokenName": "AAA", "inflow": 12345.0, "traders": 7, "ticker": "AAA", "direction": "buy"}])
    if path.startswith("/sapi/v1/equity/"):
        return {"symbols": [{"symbol": "AAPL"}]}
    if path == "/api/v3/ping":
        return {}
    if path == "/files/company_tickers.json":
        return SEC_TICKERS
    if path == "/api/xbrl/companyfacts/CIK0001318605.json":
        return sec_companyfacts()
    if path == "/submissions/CIK0001318605.json":
        return sec_submissions()
    if path.startswith("/api/xbrl/companyfacts/") or path.startswith("/submissions/"):
        return 404, {"message": "NoSuchKey"}
    return 404, {"msg": f"fake has no route for {path}"}


class FakeTransport:
    def __init__(self, fail_first: int = 0):
        self.requests = []
        self.fail_first = fail_first

    def __call__(self, method, url, headers, body):
        parsed = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(parsed.query))
        b = json.loads(body) if body else None
        self.requests.append({"method": method, "url": url, "path": parsed.path, "query": q, "body": b,
                              "headers": headers})
        if self.fail_first:
            self.fail_first -= 1
            return 429, b'{"code":-1003,"msg":"Too many requests"}', {"Retry-After": "0"}
        res = route(parsed.path, q, b)
        status = 200
        if isinstance(res, tuple):
            status, res = res
        return status, json.dumps(res).encode(), {}
