import os
os.environ.setdefault("DATA_MODE", "simulated")
from app.services import dip_hunter as dh

ROW = {"name": "X", "price": 10.0, "chg": -1.0, "chg5": -4.0, "rsi": 31.0, "below_hi52": -32.0, "simulated": False}
GOOD = {"symbol": "AAA", "sector": "Telekom", "fk": 5, "pddd": 1.1, "fd_favok": 4, "sector_fk": 9, "sector_pddd": 2.0, "sector_fd_favok": 6,
        "satis": 120, "satis_prev": 100, "favok": 50, "favok_prev": 40, "net_kar": 20, "net_kar_prev": 10, "isletme_nakit": 70, "net_kar_donem": 30}


def test_num_parses_turkish_and_english_numbers():
    assert dh.num("1.234,5") == 1234.5 and dh.num("1,234.5") == 1234.5 and dh.num("12,5") == 12.5 and dh.num("-3") == -3.0
    assert dh.num("") is None and dh.num("abc") is None and dh.num(None) is None and dh.num("%4,5") == 4.5


def test_all_four_pass():
    r = dh.evaluate("AAA", ROW, GOOD, dh.ORDER, 15)
    assert r["verdict"] == "gecti" and r["pass"] == 4 and r["nodata"] == 0


def test_not_a_dip_is_eliminated():
    r = dh.evaluate("AAA", {**ROW, "below_hi52": -5.0}, GOOD, dh.ORDER, 15)
    assert r["verdict"] == "elendi" and r["criteria"][0]["state"] == "fail"


def test_missing_fundamentals_is_never_invented():
    r = dh.evaluate("BBB", ROW, None, dh.ORDER, 15)
    assert r["verdict"] == "veri_eksik" and r["pass"] == 1 and r["nodata"] == 3 and not r["has_fundamentals"]
    assert all(c["state"] == "nodata" for c in r["criteria"][1:])


def test_price_only_option_works_without_fundamentals():
    r = dh.evaluate("BBB", ROW, None, ["price"], 15)
    assert r["verdict"] == "gecti" and r["total"] == 1


def test_multiples_loss_making_and_majority_rule():
    f = {**GOOD, "fk": -3}                                   # zarar: F/K ucuz sayılmaz, 2/3 kuralı yine de geçer
    assert dh._multiples(f)["state"] == "pass"
    f = {**GOOD, "fk": -3, "pddd": 3.0}                      # yalnız 1/3 → kalır
    assert dh._multiples(f)["state"] == "fail"
    assert dh._multiples({"fk": 5})["state"] == "nodata"


def test_cash_must_exceed_profit_and_be_positive():
    assert dh._cash({"isletme_nakit": 10, "net_kar_donem": 30})["state"] == "fail"
    assert dh._cash({"isletme_nakit": -5, "net_kar": -9})["state"] == "fail"
    assert dh._cash({"isletme_nakit": 5})["state"] == "nodata"


def test_growth_majority():
    assert dh._growth({"satis": 1, "satis_prev": 2, "favok": 3, "favok_prev": 2, "net_kar": 5, "net_kar_prev": 4})["state"] == "pass"
    assert dh._growth({"satis": 1, "satis_prev": 2, "favok": 1, "favok_prev": 2, "net_kar": 5, "net_kar_prev": 4})["state"] == "fail"


def test_csv_roundtrip_and_warnings(tmp_path):
    dh.FUND_PATH = tmp_path / "f.csv"
    txt = "symbol;fk;pddd;net_kar\nttkom.is;5,5;1.2;abc\n;1;1;1\nAGHOL;7;;100\n"
    out = dh.save_csv(txt)
    assert out["saved"] == 2 and any("sayı değil" in w for w in out["warnings"]) and any("sembol boş" in w for w in out["warnings"])
    rows = dh.load_fundamentals()
    assert rows["TTKOM"]["fk"] == 5.5 and rows["TTKOM"]["net_kar"] is None and rows["AGHOL"]["net_kar"] == 100.0


def test_csv_rejects_bad_input():
    for bad in ("", "a;b\n1;2\n"):
        try:
            dh.parse_csv(bad)
        except ValueError:
            continue
        raise AssertionError("hata beklenirdi")


def test_template_has_video_symbols_and_no_numbers():
    t = dh.template_csv().splitlines()
    assert t[0].split(";") == dh.COLS and [x.split(";")[0] for x in t[1:]] == list(dh.SAMPLE)
    assert all(set(x.split(";")[1:]) == {""} for x in t[1:])


def test_run_orders_and_filters():
    rows = {"AAA": ROW, "BBB": {**ROW, "below_hi52": -40.0}, "CCC": {**ROW, "below_hi52": -2.0}}
    fund = {"AAA": GOOD}
    out = dh.run(rows=rows, fund=fund, scan={"scanned": 3})
    syms = [r["symbol"] for r in out["rows"]]
    assert syms == ["AAA", "BBB"] and out["counts"] == {"gecti": 1, "veri_eksik": 1, "elendi": 1}   # CCC dip değil → elendi
    assert [r["symbol"] for r in dh.run(rows=rows, fund=fund, show="gecen")["rows"]] == ["AAA"]
    assert len(dh.run(rows=rows, fund=fund, show="hepsi")["rows"]) == 3
    assert dh.run(rows={"CCC": ROW}, fund={}, show="gecen")["rows"] == []                              # boş 'geçen' listesi başka listeye düşmez


def test_parse_opts():
    assert dh.parse_opts({}) == (dh.ORDER, 15.0, "aday")
    assert dh.parse_opts({"c": "price,cash", "drop": "20", "show": "gecen"}) == (["price", "cash"], 20.0, "gecen")
    for q in ({"c": "xx"}, {"drop": "abc"}, {"drop": "99"}, {"show": "x"}):
        try:
            dh.parse_opts(q)
        except ValueError:
            continue
        raise AssertionError(q)
