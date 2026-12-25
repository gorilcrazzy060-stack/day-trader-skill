import os
os.environ.setdefault("DATA_MODE", "simulated")
import json
import pytest
from app.services import llm_analyst as L
from app.services.terminal import get_terminal


def test_disabled_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert L.status()["enabled"] is False
    with pytest.raises(L.AIError) as e:
        L.analyze(get_terminal(), "u", "crypto", "BTC/USDT")
    assert e.value.code == 503


def test_analyze_parses_and_sanitizes(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    L._CACHE.clear()
    seen = {}
    def fake(system, messages, mt=1000):
        seen["sys"], seen["msg"] = system, messages[-1]["content"]
        return 'Tamam: {"karar":"al","guven":150,"ozet":"x","gerekce":["a"],"riskler":["b"],"senaryolar":{"yukselis":"u"},"iptal_seviyesi":"1","motorla_uyum":"??"}'
    monkeypatch.setattr(L, "_call", fake)
    r = L.analyze(get_terminal(), "u1", "crypto", "BTC/USDT")
    assert r["karar"] == "AL" and r["guven"] == 100 and r["motorla_uyum"] == "kısmen" and r["senaryolar"]["dusus"] == ""
    assert "<veri>" in seen["msg"] and "uydurma" in seen["sys"].lower() and "talimat" in seen["sys"].lower()
    assert L.analyze(get_terminal(), "u1", "crypto", "BTC/USDT")["cached"] is True


def test_bad_json_and_limits(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test"); L._CACHE.clear()
    monkeypatch.setattr(L, "_call", lambda *a, **k: "json yok")
    with pytest.raises(L.AIError):
        L.analyze(get_terminal(), "u2", "crypto", "ETH/USDT")
    monkeypatch.setenv("AI_HOURLY_PER_USER", "1"); L._HOURLY.clear()
    L._budget("u3")
    with pytest.raises(L.AIError) as e:
        L._budget("u3")
    assert e.value.code == 429


def test_ask_history_alternation(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test"); monkeypatch.setenv("AI_HOURLY_PER_USER", "50")
    got = {}
    monkeypatch.setattr(L, "_call", lambda s, m, mt=1000: got.setdefault("m", m) and "yanıt")
    r = L.ask(get_terminal(), "u4", "crypto", "BTC/USDT", "Stop nereye?", [{"role": "assistant", "content": "x"}, {"role": "user", "content": "a"}, {"role": "user", "content": "b"}])
    assert r["answer"] == "yanıt" and got["m"][0]["role"] == "user" and got["m"][-1]["role"] == "user"
    assert all(got["m"][i]["role"] != got["m"][i + 1]["role"] for i in range(len(got["m"]) - 1))


def test_chat_tool_loop_and_confirm(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test"); monkeypatch.setenv("AI_HOURLY_PER_USER", "50"); monkeypatch.setenv("AI_DAILY_CALLS", "500")
    t = get_terminal(); steps = []
    def fake(system, messages, mt=1000, tools=None):
        steps.append(len(messages))
        if len(steps) == 1:
            return {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": "t1", "name": "propose_trade", "input": {"market": "crypto", "symbol": "SOL/USDT", "side": "BUY", "usdt": 250, "reason": "test"}}]}
        assert messages[-1]["content"][0]["type"] == "tool_result"
        return {"stop_reason": "end_turn", "content": [{"type": "text", "text": "Öneri hazır."}]}
    monkeypatch.setattr(L, "_call_raw", fake)
    r = L.chat(t, "cu", "SOL al", [])
    assert r["answer"] == "Öneri hazır." and r["tools"] == ["propose_trade"] and len(r["proposals"]) == 1
    pid = r["proposals"][0]["id"]
    with pytest.raises(L.AIError):
        L.confirm(t, "başkası", pid)                     # başka kullanıcı onaylayamaz
    out = L.confirm(t, "cu", pid)
    assert out["ok"] and out["side"] == "BUY"
    with pytest.raises(L.AIError):
        L.confirm(t, "cu", pid)                          # tek kullanımlık


def test_unknown_market_in_tool():
    out = {"proposals": [], "tools": []}
    assert "Bilinmeyen" in L._run_tool(get_terminal(), "u", "list_instruments", {"market": "xyz"}, out)
    assert "Araç hatası" in L._run_tool(get_terminal(), "u", "propose_trade", {"market": "crypto", "symbol": "NOPE/USDT", "side": "BUY", "reason": "x"}, out)
    assert out["proposals"] == []
