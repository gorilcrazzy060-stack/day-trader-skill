import os
os.environ.update(DATA_MODE="simulated", STUDIO_AUTO="0", NEWSROOM="0", FLOOR="0")
def test_hub():
    from app.services import hub_agents
    d = hub_agents.build()
    o = d["options"]
    assert len(o) >= 30
    for r, a in o.items():
        assert r.startswith("#/") and a["agent"] and a["role"] and a["status"]
        assert isinstance(a["ideas"], list) and a["level"] in ("ok", "warn", "bad", "info", "")
