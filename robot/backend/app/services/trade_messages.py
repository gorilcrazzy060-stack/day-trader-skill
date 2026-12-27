"""Telefona giden işlem ve özet mesajlarının metni. Yalnız kayıttaki gerçek (sanal hesap) değerler yazılır."""
from __future__ import annotations

import time

SIGN = "Goril sinyali"
FOOT = SIGN + " · Sanal hesap"


def n(v: float, d: int = 2) -> str:
    return f"{v:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def price(v: float) -> str:
    a = abs(v)
    s = n(v, 2 if a >= 10 else 4 if a >= .1 else 8)
    return s.rstrip("0").rstrip(",") if a < 10 and "," in s else s


def sg(v: float) -> str:
    return ("+" if v > 0 else "") + n(v)


def pct(v: float) -> str:
    return ("+" if v > 0 else "-" if v < 0 else "") + "%" + n(abs(v))


def who(p: dict) -> str:
    from app.markets.registry import MARKETS
    src = str(p.get("source") or "")
    if src.startswith("co:"):
        from app.services.company_ai import COMPANIES
        name = (COMPANIES.get(src[3:]) or {}).get("name", src[3:])
        return f"{name} robotu" if p.get("auto") else f"{name} ekibi, senin onayınla"
    if src == "crypto_bot":
        return "Kripto Robotu"
    if p.get("robot"):
        return f"{MARKETS[p['market']].name if p['market'] in MARKETS else p['market']} robotu, {p['robot'].get('horizon', '')} vade".rstrip(", ")
    return "Çalışma Masası" if str(p.get("decision_id") or "").startswith("masa-") else "Senin işlemin"


def _title(p: dict) -> str:
    return f"{p['name']} ({p['symbol']})" if p.get("name") and p["name"] != p["symbol"] else p["symbol"]


def _held(s: float) -> str:
    m = int(max(0, s) // 60)
    return f"{m} dk" if m < 60 else f"{m // 60} sa {m % 60} dk" if m < 1440 else f"{m // 1440} gün {m % 1440 // 60} sa"


def opened(p: dict) -> str:
    cur, risk = p.get("currency", ""), abs(p["entry"] - p["stop"]) * p["qty"]
    return (f"🟢 İşlem açıldı: {_title(p)}\n{'ALIŞ' if p['side'] == 'long' else 'AÇIĞA SATIŞ'}, {who(p)}\n\n"
            f"Giriş: {price(p['entry'])}\nStop: {price(p['stop'])}\nHedef: {price(p['target'])}\n"
            f"Tutar: {n(p['entry'] * p['qty'])} {cur}\nStop olursa kayıp: yaklaşık {n(risk)} {cur}\n\n{FOOT}")


def closed(p: dict, balance: float | None = None) -> str:
    base, cur = p["entry"] * p["qty"], p.get("currency", "")
    head = "✅ Kârla kapandı" if p["pnl"] > 0 else "🔻 Zararla kapandı" if p["pnl"] < 0 else "⚪ Başa baş kapandı"
    why = {"stop-loss": "stop seviyesine geldi", "hedef": "hedefe ulaştı"}.get(p.get("reason"), p.get("reason") or "").split(" (onay")[0]
    if why.startswith("manuel"):
        why = "elle kapatıldı"          # kullanıcı adı kanala yazılmaz
    return (f"{head}: {_title(p)}\n{who(p)}\n\nSonuç: {sg(p['pnl'])} {cur}" + (f" ({pct(p['pnl'] / base * 100)})" if base else "") +
            f"\nGiriş: {price(p['entry'])}\nÇıkış: {price(p['exit'])}\nNeden: {why}\nSüre: {_held(p['closed_ts'] - p['opened_ts'])}" +
            (f"\nSanal bakiye: {n(balance)}" if balance is not None else "") + f"\n\n{FOOT}")


def _lot(p: dict) -> str:
    return f"{'BUY' if p['side'] == 'long' else 'SELL'} {n(p['lot'])} lot {p['name']} ({p['symbol']})"


def _usd(v: float) -> str:
    return f"{'+' if v > 0 else '-' if v < 0 else ''}{n(abs(v))} $"


def lot_opened(p: dict) -> str:
    k = p["qty"]
    return (f"{'🟢' if p['side'] == 'long' else '🔴'} {_lot(p)}\n\nGiriş: {price(p['entry'])}\nTP: {price(p['target'])} ({_usd(abs(p['target'] - p['entry']) * k)})\n"
            f"SL: {price(p['stop'])} ({_usd(-abs(p['entry'] - p['stop']) * k)})\n\n{FOOT}")


def lot_step(p: dict) -> str:
    return (f"📈 Kârda: {_lot(p)}\n\nŞu an: {_usd(p['step_pnl'])}\nHedefe giden yol: %{p['step']}\n"
            f"Giriş: {price(p['entry'])}\nFiyat: {price(p['step_px'])}\nTP: {price(p['target'])}\n\n{FOOT}")


def lot_closed(p: dict) -> str:
    head = {"hedef": "🎯 TP geldi", "stop": "🛑 SL geldi", "teminat": "⚠️ Teminat bitti, işlem kapandı"}.get(p["reason"], "✅ Kârla kapatıldı" if p["pnl"] > 0 else "🔻 Zararla kapatıldı" if p["pnl"] < 0 else "⚪ Başa baş kapatıldı")
    return (f"{head}: {_lot(p)}\n\nSonuç: {_usd(p['pnl'])}\nGiriş: {price(p['entry'])}\nÇıkış: {price(p['exit'])}\n"
            f"Süre: {_held(p['closed_ts'] - p['opened_ts'])}\nSanal bakiye: {n(p['balance'])} $\n\n{FOOT}")


def _hm(ts: float) -> str:
    import os
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.fromtimestamp(ts, ZoneInfo(os.environ.get("REPORT_TZ", "").strip() or "Europe/Istanbul")).strftime("%H:%M")


def _mum(p: dict) -> str:
    return f"{'BUY' if p['side'] > 0 else 'SELL'} {_title(p)}"


def _sim(p: dict) -> str:
    return "SİMÜLASYON: fiyatlar gerçek değil\n" if p.get("sim") or p.get("simulated") else ""


def candle_plan(p: dict) -> str:
    h = p.get("past") or {}
    old = f"Geçmiş mumlarda aynı kural: {h['n']} işlemin {h['win']} tanesi kârlı" + (", toplamda zararda" if h["r"] < 0 else ", toplamda kârda") + ".\n" if h.get("n") else "Geçmiş mumlarda benzer örnek yok.\n"
    return (f"{'🟢' if p['side'] > 0 else '🔴'} {_mum(p)}\n⏳ 15 dakika sonra açılacak, Türkiye saatiyle {_hm(p['due'])}\n\nGiriş: yaklaşık {price(p['plan'])}\nTP: {price(p['target'])}\nSL: {price(p['stop'])}\n\n"
            "Mumlar ne diyor:\n" + "\n".join("• " + w for w in p["why"]) + f"\n\n{old}Saati gelince mumlara yeniden bakılır; yön bozulursa işlem açılmaz.\n\n{_sim(p)}{FOOT}")


def candle_hold(r: dict, why: list[str]) -> str:
    return f"⚪ BEKLE: {_title(r)}\n{r['why']}. İşlem planlanmadı.\n\nFiyat: {price(r['price'])}\n" + "\n".join("• " + w for w in why) + f"\n\n{_sim(r)}{FOOT}"


def candle_opened(p: dict) -> str:
    return (f"{'🟢' if p['side'] > 0 else '🔴'} İşlem açıldı: {_mum(p)}\nMumlar 15 dakika sonra da aynı yönü gösterdi.\n\nGiriş: {price(p['entry'])}\nTP: {price(p['target'])}\nSL: {price(p['stop'])}\n"
            f"SL olursa kayıp: yaklaşık {n(p['risk_amt'])} $\n\n{_sim(p)}{FOOT}")


def candle_cancelled(p: dict) -> str:
    return f"⚪ İşlem açılmadı: {_mum(p)}\nNeden: {p['reason'][0].lower() + p['reason'][1:]}.\n\n{_sim(p)}{FOOT}"


def candle_closed(p: dict) -> str:
    head = {"hedef": "🎯 TP geldi", "stop": "🛑 SL geldi"}.get(p["reason"], "✅ Kârla kapandı" if p["pnl"] > 0 else "🔻 Zararla kapandı")
    why = {"süre": "Süre doldu.\n", "elle": "Elle kapatıldı.\n"}.get(p["reason"], "")
    return (f"{head}: {_mum(p)}\n{why}\nSonuç: {_usd(p['pnl'])}\nGiriş: {price(p['entry'])}\nÇıkış: {price(p['exit'])}\nSüre: {_held(p['ended'] - p['opened'])}\nSanal bakiye: {n(p['balance'])} $\n\n{_sim(p)}{FOOT}")


def agent_opened(p: dict) -> str:
    buy = p["side"] > 0
    return (f"{'🟢 BUY' if buy else '🔴 SELL'} {_title(p)}\nAjan Masası {'alış' if buy else 'satış'} işlemi açtı: 5 ajanın 5'i hemfikir.\n\n"
            f"Giriş: {price(p['entry'])}\nTP: {price(p['target'])}\nSL: {price(p['stop'])}\nSL olursa kayıp: yaklaşık {n(p['risk_amt'])} $\n\n" + ("SİMÜLASYON: fiyatlar gerçek değil\n" if p.get("sim") else "") + FOOT)


def agent_closed(p: dict) -> str:
    head = {"Hedefe ulaştı": "🎯 TP geldi", "Stop çalıştı": "🛑 SL geldi"}.get(p["reason"], "✅ Kârla kapandı" if p["pnl"] > 0 else "🔻 Zararla kapandı")
    why = {"Zaman stopu": "süre doldu", "Aroon yön değiştirdi": "yön değişti"}.get(p["reason"])
    return (f"{head}: {'BUY' if p['side'] > 0 else 'SELL'} {_title(p)}\nAjan Masası işlemi kapattı{f', {why}' if why else ''}.\n\nSonuç: {_usd(p['pnl'])}\n"
            f"Giriş: {price(p['entry'])}\nÇıkış: {price(p['exit'])}\nSüre: {_held(p['closed'] - p['opened'])}\n\n" + ("SİMÜLASYON: fiyatlar gerçek değil\n" if p.get("sim") else "") + FOOT)


def summary(acc: dict, closed_rows: list[dict], label: str, robots_on: int) -> str:
    day = [p for p in closed_rows if p.get("closed_ts", 0) > time.time() - 86400]
    win = sum(p["pnl"] > 0 for p in day)
    out = [f"📊 {label}", "", f"Sanal hesap: {n(acc['equity'])}", f"Bugün: {sg(acc['day_pnl'])}", f"Başından beri: {sg(acc['equity'] - acc['initial'])}",
           f"Son 24 saat: {len(day)} işlem kapandı" + (f", {win} kârlı, {len(day) - win} zararlı ya da başa baş" if day else ""), f"Çalışan robot: {robots_on}", ""]
    ops = sorted(acc["open_positions"], key=lambda p: -abs(p["unrealized"]))
    out.append(f"Açık işlemler ({len(ops)}):" if ops else "Açık işlem yok.")
    out += [f"• {p.get('name') or p['symbol']}: {sg(p['unrealized'])} ({pct(p['unrealized_pct'])})" for p in ops[:8]]
    if len(ops) > 8:
        out.append(f"• ve {len(ops) - 8} işlem daha")
    return "\n".join([*out, "", FOOT])
