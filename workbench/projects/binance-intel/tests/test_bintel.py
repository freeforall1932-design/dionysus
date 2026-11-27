"""Offline tests: python -m unittest discover -s tests   (run from the project folder)."""

from __future__ import annotations

import io
import json
import math
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bintel import analytics as an  # noqa: E402
from bintel import cli, collectors as col, endpoints as ep, indicators as ind, llm, reports, signals  # noqa: E402
from bintel.alerts import AlertEngine, evaluate  # noqa: E402
from bintel.http import ApiError, BintelError, Client, HttpError, RawStore  # noqa: E402
import fakes  # noqa: E402


def client(**kw):
    return Client(fakes.FakeTransport(**kw), min_interval=0, sleep=lambda s: None)


class IndicatorTests(unittest.TestCase):
    def test_sma_ema(self):
        self.assertEqual(ind.sma([1, 2, 3, 4], 2), [None, 1.5, 2.5, 3.5])
        e = ind.ema([1, 2, 3, 4, 5], 3)
        self.assertEqual(e[:2], [None, None])
        self.assertAlmostEqual(e[2], 2.0)
        self.assertAlmostEqual(e[4], 4.0)

    def test_rsi_extremes(self):
        up = list(range(1, 40))
        self.assertEqual(ind.last(ind.rsi(up)), 100.0)
        down = list(range(40, 1, -1))
        self.assertAlmostEqual(ind.last(ind.rsi(down)), 0.0)
        flat = [5.0] * 30
        self.assertEqual(ind.last(ind.rsi(flat)), 50.0)

    def test_macd_bollinger_atr(self):
        closes = [100 + math.sin(i / 3) * 5 + i * 0.1 for i in range(120)]
        line, sig, hist = ind.macd(closes)
        self.assertIsNotNone(ind.last(hist))
        self.assertAlmostEqual(ind.last(hist), ind.last(line) - ind.last(sig))
        mid, up, lo = ind.bollinger(closes)
        self.assertTrue(ind.last(lo) < ind.last(mid) < ind.last(up))
        a = ind.atr([c + 1 for c in closes], [c - 1 for c in closes], closes)
        self.assertGreater(ind.last(a), 0)

    def test_drawdown_and_vol(self):
        self.assertAlmostEqual(ind.max_drawdown([100, 120, 60, 130]), -0.5)
        self.assertIsNone(ind.realized_vol([1.0], "1h"))
        self.assertGreater(ind.realized_vol([100, 101, 99, 102, 98], "1d"), 0)


class HttpTests(unittest.TestCase):
    def test_get_query_and_list_param(self):
        c = client()
        _, url, *_ = c.build("spot.ticker_24hr", {"symbols": ["BTCUSDT", "ETHUSDT"]})
        self.assertIn("symbols=%5B%22BTCUSDT%22%2C%22ETHUSDT%22%5D", url)

    def test_defaults_and_required(self):
        c = client()
        _, url, *_ = c.build("fut.open_interest_hist", {"symbol": "BTCUSDT"})
        self.assertIn("period=1h", url)
        with self.assertRaises(BintelError):
            c.build("spot.depth", {})

    def test_bapi_envelope_unwrapped(self):
        data = client().call("tstock.list", type=1)
        self.assertEqual(data[0]["ticker"], "AAPL")

    def test_bapi_error_code_raises(self):
        def t(m, u, h, b):
            return 200, b'{"code":"100002","message":"bad param","success":false}', {}
        with self.assertRaises(ApiError):
            Client(t, min_interval=0, sleep=lambda s: None).call("tstock.market_status")

    def test_retry_on_429_then_success(self):
        c = client(fail_first=2)
        self.assertEqual(c.call("spot.ping"), {})
        with self.assertRaises(HttpError):
            client(fail_first=5).call("spot.ping")

    def test_unreachable_host_fails_fast(self):
        calls = []

        def down(m, u, h, b):
            calls.append(u)
            raise OSError("TLS/SSL connection has been closed")
        c = Client(down, min_interval=0, sleep=lambda s: None, retries=1)
        with self.assertRaises(BintelError):
            c.call("spot.ping")
        self.assertEqual(len(calls), 2)  # first try + 1 retry
        with self.assertRaisesRegex(BintelError, "unreachable earlier"):
            c.call("spot.time")
        self.assertEqual(len(calls), 2)  # no new network attempt
        # other hosts are unaffected:
        with self.assertRaises(BintelError):
            c.call("fut.ticker_price")
        self.assertEqual(len(calls), 4)

    def test_apikey_endpoint_requires_key(self):
        os.environ.pop("BINANCE_API_KEY", None)
        with self.assertRaises(BintelError):
            Client(fakes.FakeTransport(), api_key="").call("equity.quote", symbol="AAPL")
        tr = fakes.FakeTransport()
        Client(tr, api_key="k", min_interval=0).call("equity.quote", symbol="AAPL")
        self.assertEqual(tr.requests[0]["headers"]["X-MBX-APIKEY"], "k")

    def test_kline_and_audit_translation(self):
        tr = fakes.FakeTransport()
        c = Client(tr, min_interval=0, sleep=lambda s: None)
        c.call("token.kline", chainId="56", contractAddress="0xcake", interval="1h")
        c.call("token.audit", chainId="56", contractAddress="0xcake")
        self.assertEqual(tr.requests[0]["query"]["platform"], "bsc")
        self.assertEqual(tr.requests[1]["method"], "POST")
        self.assertEqual(tr.requests[1]["headers"]["source"], "agent")

    def test_raw_store_writes(self):
        with tempfile.TemporaryDirectory() as d:
            c = Client(fakes.FakeTransport(), store=RawStore(d), min_interval=0)
            c.call("spot.ticker_24hr", symbol="BTCUSDT")
            files = list(Path(d).rglob("*.json"))
            self.assertEqual(len(files), 1)
            doc = json.loads(files[0].read_text())
            self.assertEqual(doc["endpoint"], "spot.ticker_24hr")
            self.assertEqual(doc["payload"]["symbol"], "BTCUSDT")

    def test_registry_sane(self):
        for name, e in ep.ENDPOINTS.items():
            self.assertEqual(name, e.name)
            self.assertIn(e.host, ep.DEFAULT_HOSTS)
            self.assertTrue(e.path.startswith("/"))
            self.assertIn(e.method, ("GET", "POST"))
        with self.assertRaises(KeyError):
            ep.get("nope.nothing")


class AnalyticsTests(unittest.TestCase):
    def test_orderbook(self):
        s = an.orderbook_stats(fakes.depth())
        self.assertGreater(s["spread_bps"], 0)
        self.assertGreater(s["imbalance_1.0pct"], 0)  # fake book is bid-heavy

    def test_tokenized_premium(self):
        s = an.tokenized_stock_stats(fakes.TSTOCK_DYNAMIC)
        self.assertAlmostEqual(s["reference_price_per_share"], 232.30 / 1.01)
        self.assertAlmostEqual(s["premium_vs_stock_pct"], (232.30 / 1.01 / 228 - 1) * 100)
        self.assertEqual(s["market_status"], "regular")

    def test_audit_summary(self):
        a = an.audit_summary(fakes.AUDIT)
        self.assertEqual(a["risk"], "MEDIUM")
        self.assertEqual([h["title"] for h in a["hits"]], ["High sell tax"])
        self.assertFalse(an.audit_summary({"hasResult": False})["available"])

    def test_top_movers_filters(self):
        m = an.top_movers(fakes.TICKERS, n=2, min_quote_volume=1_000_000)
        self.assertEqual(m["universe"], 3)  # TINY too illiquid, ETHBTC wrong quote
        self.assertEqual(m["gainers"][0]["symbol"], "DOGEUSDT")
        self.assertEqual(m["losers"][0]["symbol"], "ETHUSDT")

    def test_tradfi_perps(self):
        p = an.tradfi_perps(fakes.FUT_INFO)
        self.assertEqual([x["symbol"] for x in p], ["TSLAUSDT", "XAUUSDT"])

    def test_signal_reasons(self):
        s = signals.score({"trend": "uptrend", "rsi14": 60, "macd_hist": 1}, {"funding_rate_pct": 0.1})
        self.assertEqual(s["score"], 3)
        self.assertEqual(s["label"], "bullish")
        self.assertEqual(len(s["reasons"]), 4)


class CollectorTests(unittest.TestCase):
    def test_crypto_snapshot(self):
        r = col.crypto_snapshot(client(), "btcusdt")
        m = r["metrics"]
        self.assertEqual(r["errors"], {})
        self.assertEqual(m["symbol"], "BTCUSDT")
        self.assertEqual(m["technicals"]["trend"], "uptrend")
        self.assertAlmostEqual(m["derivatives"]["funding_rate_pct"], 0.06)
        self.assertAlmostEqual(m["derivatives"]["top_trader_long_short_pos"], 2.8)
        self.assertGreater(m["derivatives"]["oi_change_pct_window"], 5)
        self.assertIn("label", m["signal"])

    def test_stock_perp_snapshot(self):
        m = col.stock_perp_snapshot(client(), "tsla")["metrics"]
        self.assertEqual(m["symbol"], "TSLAUSDT")
        self.assertEqual(m["price"], 410.5)

    def test_crypto_falls_back_to_futures(self):
        r = col.crypto_snapshot(client(), "TSLAUSDT")
        self.assertEqual(r["metrics"]["market"], "futures")
        self.assertIn("spot.klines", r["errors"])

    def test_tokenized_snapshot_prefers_bsc(self):
        r = col.tokenized_stock_snapshot(client(), "aapl")
        m = r["metrics"]
        self.assertEqual(m["chain"], "BSC")
        self.assertEqual(m["company"]["ceo"], "Tim Cook")
        self.assertTrue(m["market_open"])
        self.assertEqual(m["technicals"]["candles"], 120)

    def test_tokenized_unknown(self):
        r = col.tokenized_stock_snapshot(client(), "ZZZZ")
        self.assertIn("lookup", r["errors"])

    def test_token_research(self):
        m = col.token_research(client(), "CAKE")["metrics"]
        self.assertEqual(m["contract"], "0xcake")  # picked by volume, not the fake
        self.assertAlmostEqual(m["net_buy_24h"], 900000)
        self.assertEqual(m["audit"]["risk"], "MEDIUM")
        self.assertEqual(m["technicals"]["candles"], 100)

    def test_overview_and_stocks(self):
        o = col.market_overview(client())["metrics"]
        self.assertEqual(o["tradfi_perps_count"], 2)
        self.assertEqual(o["crypto_funding"]["most_positive"][0]["symbol"], "BTCUSDT")  # TSLA excluded from crypto
        s = col.list_stocks(client())["metrics"]
        self.assertEqual(len(s["tradfi_perps"]), 2)
        self.assertEqual(len(s["tokenized"]), 2)

    def test_onchain_overview(self):
        r = col.onchain_overview(client(), "56")
        self.assertEqual(r["metrics"]["social_hype"][0]["sentiment"], "Positive")
        self.assertEqual(r["metrics"]["smart_money_inflow"][0]["tokenName"], "AAA")


class AlertAndReportTests(unittest.TestCase):
    def test_alert_fires_once_on_transition(self):
        got = []
        eng = AlertEngine([{"symbol": "BTCUSDT", "metric": "derivatives.funding_rate_pct", "op": ">", "value": 0.05}],
                          notifiers=[got.append])
        hot = {"BTCUSDT": {"derivatives": {"funding_rate_pct": 0.06}}}
        cold = {"BTCUSDT": {"derivatives": {"funding_rate_pct": 0.01}}}
        self.assertEqual(len(eng.check(hot)), 1)
        self.assertEqual(len(eng.check(hot)), 0)
        eng.check(cold)
        self.assertEqual(len(eng.check(hot)), 1)
        self.assertEqual(len(got), 2)

    def test_evaluate_missing_metric(self):
        self.assertEqual(evaluate({"metric": "a.b", "op": ">", "value": 1}, {}), (False, None))

    def test_render(self):
        m = col.crypto_snapshot(client(), "BTCUSDT")["metrics"]
        md = reports.render_snapshot(m)
        self.assertIn("BTCUSDT", md)
        self.assertIn("funding", md)
        o = col.market_overview(client())["metrics"]
        self.assertIn("Top gainers", reports.render_report(o, [m], {"x": "y"}, "2026-11-27"))

    def test_llm_prompt_is_compact(self):
        m = col.crypto_snapshot(client(), "BTCUSDT")["metrics"]
        msgs = llm.build_messages("Is BTC overheated?", [m])
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("funding_rate_pct", msgs[1]["content"])
        self.assertLess(len(msgs[1]["content"]), 6000)


class CliTests(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        orig = cli.make_client
        cli.make_client = lambda args: Client(fakes.FakeTransport(),
                                              store=None if args.no_save else RawStore(cli.data_dir(args)),
                                              min_interval=0, sleep=lambda s: None)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = cli.main(list(argv))
        finally:
            cli.make_client = orig
        return code, out.getvalue(), err.getvalue()

    def test_endpoints_lists_everything(self):
        code, out, _ = self.run_cli("endpoints")
        self.assertEqual(code, 0)
        for name in ep.ENDPOINTS:
            self.assertIn(name, out)

    def test_raw_with_json_param(self):
        code, out, _ = self.run_cli("--no-save", "raw", "spot.klines", "symbol=BTCUSDT", "interval=1h", "limit:=5")
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)), 5)

    def test_crypto_saves_raw_processed_history(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = self.run_cli("--data-dir", d, "crypto", "BTCUSDT")
            self.assertEqual(code, 0)
            self.assertIn("Signal", out)
            self.assertTrue(list(Path(d, "raw").rglob("*.json")))
            hist = Path(d, "processed", "history_crypto_BTCUSDT.csv").read_text().splitlines()
            self.assertEqual(len(hist), 2)

    def test_report_and_watch_once(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d, "cfg.json")
            cfg.write_text(json.dumps({
                "watchlist": [{"kind": "crypto", "symbol": "BTCUSDT"}, {"kind": "stock_perp", "symbol": "TSLA"},
                              {"kind": "tokenized_stock", "symbol": "AAPL"}],
                "alerts": [{"symbol": "TSLA", "metric": "price", "op": ">", "value": 400},
                           {"symbol": "AAPL", "metric": "stock.premium_vs_stock_pct", "op": ">", "value": 0}]}))
            code, out, _ = self.run_cli("--data-dir", d, "report", "--config", str(cfg))
            self.assertEqual(code, 0)
            self.assertIn("# Binance daily report", out)
            self.assertTrue(list(Path(d, "reports").glob("*.md")))
            code, out, _ = self.run_cli("--no-save", "watch", "--config", str(cfg), "--once")
            self.assertEqual(code, 0)
            self.assertIn("2 alerts", out)

    def test_ask_prints_prompt_without_llm(self):
        os.environ.pop("BINTEL_LLM_BASE_URL", None)
        code, out, _ = self.run_cli("--no-save", "ask", "summarize", "BTCUSDT", "stock_perp:TSLA")
        self.assertEqual(code, 0)
        self.assertIn("QUESTION: summarize", out)

    def test_endpoints_md_in_sync(self):
        md = Path(__file__).resolve().parent.parent / "ENDPOINTS.md"
        self.assertEqual(md.read_text(encoding="utf-8"), cli.endpoints_markdown(),
                         "regenerate: python -m bintel endpoints --markdown > ENDPOINTS.md")

    def test_no_data_exit_code(self):
        def down(m, u, h, b):
            raise OSError("blocked")
        orig = cli.make_client
        cli.make_client = lambda args: Client(down, min_interval=0, sleep=lambda s: None, retries=0)
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
                code = cli.main(["--no-save", "crypto", "BTCUSDT"])
        finally:
            cli.make_client = orig
        self.assertEqual(code, 1)
        self.assertIn("no data could be fetched", err.getvalue())

    def test_bad_endpoint_is_clean_error(self):
        code, _, err = self.run_cli("--no-save", "raw", "spot.nope")
        self.assertEqual(code, 2)
        self.assertIn("unknown endpoint", err)


if __name__ == "__main__":
    unittest.main()
