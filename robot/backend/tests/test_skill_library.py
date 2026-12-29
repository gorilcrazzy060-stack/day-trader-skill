import os
os.environ.setdefault("DATA_MODE", "simulated")
from pathlib import Path

import pytest

from app.services import llm_analyst as L, skill_library as S
from app.services.terminal import get_terminal


def test_index_matches_files():
    d = S.index(); ids = [s["id"] for s in d["skills"]]
    assert len(ids) == len(set(ids)) == 94
    assert {s["cat"] for s in d["skills"]} == {c["id"] for c in d["cats"]}
    assert {p.stem for p in Path(S.DIR).glob("*/*.md")} == set(ids)
    for p in d["packs"]:
        assert "MIT License" in (S.DIR / p / "LICENSE").read_text()
    for s in d["skills"]:
        t = S.text(s["id"]); assert 500 < len(t) <= S.MAX_TEXT and not t.startswith("---") and s["name"] and s["desc"]


@pytest.mark.parametrize("sid", ["yok", "../index", "", "../../main"])
def test_unknown_skill(sid):
    with pytest.raises(LookupError):
        S.detail(sid)


def test_run_needs_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(L.AIError) as e:
        S.run(get_terminal(), "u", "position-sizer", "crypto", "BTC/USDT")
    assert e.value.code == 503


def test_run_uses_live_context_and_budget(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test"); L._HOURLY.clear(); L._DAY.update(d="", n=0); seen = {}
    def fake(system, messages, mt=1000):
        seen.update(s=system, m=messages[-1]["content"]); return "Sonuç: bekle"
    monkeypatch.setattr(L, "_call", fake)
    r = S.run(get_terminal(), "sk", "position-sizer", "crypto", "BTC/USDT", "Kaç adet?")
    assert r["answer"] == "Sonuç: bekle" and L._DAY["n"] == 1
    assert "<beceri" in seen["s"] and "UYDURMA" in seen["s"] and "<veri>" in seen["m"] and "Kaç adet?" in seen["m"]
    monkeypatch.setattr(L, "_call", lambda *a, **k: "")
    with pytest.raises(L.AIError):
        S.run(get_terminal(), "sk", "position-sizer", "crypto", "BTC/USDT")
