import pytest


@pytest.fixture
def fake_keyring(monkeypatch):
    store = {}
    import keyring
    monkeypatch.setattr(keyring, "get_password", lambda s, k: store.get((s, k)))
    monkeypatch.setattr(keyring, "set_password", lambda s, k, v: store.__setitem__((s, k), v))
    return store


@pytest.fixture(autouse=True)
def no_real_keyword_files(tmp_path, monkeypatch):
    """Guard: tests must never write the repo's keyword files."""
    from intel import keywords
    monkeypatch.setattr(keywords, "DISCOVERED_FILE", tmp_path / "guard.discovered.txt")


@pytest.fixture(autouse=True)
def no_real_sleep(monkeypatch):
    """Guard: an unmatched mock must fail fast, never sit in real backoff sleeps."""
    import etsy.client
    monkeypatch.setattr(etsy.client.time, "sleep", lambda s: None)
