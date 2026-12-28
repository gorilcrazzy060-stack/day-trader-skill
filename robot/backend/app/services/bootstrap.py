"""Start-up / shut-down glue used by the FastAPI lifespan (and by tests)."""
from __future__ import annotations

import logging
import os
import sys
import threading

from app.api import terminal_api
from app.core import runtime
from app.services.monitor import Monitor
from app.services.terminal import Terminal, get_terminal, set_terminal
from app.storage.docstore import get_store
from app.storage.sources import BaseSources, SqlSources, purge_demo

log = logging.getLogger("terminal")
_monitor: Monitor | None = None


def _clean(store) -> None:
    try:
        n = purge_demo(store)
        if n:
            log.info("örnek veri silindi: %s kayıt", n)
    except Exception as exc:  # noqa: BLE001 - silinemese de okunmaz; sonraki açılışta yeniden denenir
        log.warning("örnek veri silinemedi: %s", exc)


def startup(sql_session_factory=None, start_monitor: bool | None = None) -> Terminal:
    global _monitor
    if runtime.light():
        sys.setswitchinterval(.001)                          # hesap sürerken sunucu yine hızlı cevap versin
    store = get_store()
    sources = SqlSources(sql_session_factory, store) if sql_session_factory else BaseSources(store)
    t = Terminal(store, sources)
    set_terminal(t)
    from app.services import telegram_link
    telegram_link.load(store)
    threading.Thread(target=_clean, args=(store,), name="ornek-temizlik", daemon=True).start()
    _monitor = Monitor(t)
    terminal_api.set_monitor(_monitor)
    if (runtime.CFG.monitor_enabled if start_monitor is None else start_monitor):
        _monitor.start()
        from app.services import keep_awake
        keep_awake.start()
        from app.services import notifier, sade_kanal, whatsapp
        if notifier.channels() or sade_kanal.linked() or whatsapp.linked():
            notifier.get_notifier().start()
        if os.environ.get("TICKER_ENABLED", "1") != "0":
            from app.services import ticker
            ticker.get_ticker().start()
            from app.services import live_quotes
            live_quotes.get_quotes().start()
            heavy = not runtime.light()   # hafif kipte bu üçü yalnız kendi sayfası açılınca başlar
            if heavy:
                from app.services import desk_engine
                desk_engine.maybe_start()
            from app.services import newsroom
            newsroom.maybe_start()
            if heavy:
                from app.services import floor
                floor.maybe_start()
            from app.services import agent_trader
            agent_trader.maybe_start()
            from app.services import candle_desk
            candle_desk.start()
            from app.services import econ_bulletin
            econ_bulletin.maybe_start()
            if heavy:
                from app.services import dip_crew
                dip_crew.maybe_start()
            from app.services import studio_crew        # goril bültenleri bu döngüde yapılır: STUDIO_AUTO=0 yalnız diğer otomatik videoları kapatır
            studio_crew.get_crew().start()
        if os.environ.get("NEWS_ENABLED", "1") != "0":
            from app.services import news_feed
            news_feed.get_feed().start()
        if os.environ.get("HORIZON_ENABLED", "1") != "0":
            from app.services import horizon
            horizon.get_scanner().start()
        if os.environ.get("COMMENTARY_ENABLED", "1") != "0":
            from app.services import commentary
            commentary.get(t).start()
        if os.environ.get("BRIEF_ENABLED", "1") != "0":
            from app.services import daily_brief
            daily_brief.Daily(t).start()
        if os.environ.get("CO_ENABLED", "1") != "0":
            from app.services import company_ai
            company_ai.get_hub(t).start()
        if os.environ.get("CRYPTO_BOT_ENABLED", "1") != "0":
            from app.services import crypto_ai
            crypto_ai.get_bot(t).start()
    return t


def shutdown() -> None:
    if _monitor:
        _monitor.stop()
