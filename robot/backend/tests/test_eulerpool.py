import io, json, os, pytest
from app.services import eulerpool as e


def test_validation_and_no_key(monkeypatch):
    monkeypatch.delenv("EULERPOOL_API_KEY", raising=False)
    with pytest.raises(ValueError): e.profile("abc")
    with pytest.raises(PermissionError): e.profile("US0378331005")


def test_profile_ok_and_no_key_leak(monkeypatch):
    monkeypatch.setenv("EULERPOOL_API_KEY", "SECRET123"); e._CACHE.clear()
    seen = {}
    def fake(req, timeout=0):
        seen["u"] = req.full_url; return io.BytesIO(json.dumps({"name": "Apple"}).encode())
    monkeypatch.setattr(e.urllib.request, "urlopen", fake)
    r = e.profile("us0378331005")
    assert r["profile"]["name"] == "Apple" and "SECRET123" not in json.dumps(r) and "token=SECRET123" in seen["u"]
