import pytest
import responses

from etsy.client import BASE, Etsy, EtsyError


@pytest.fixture
def api(fake_keyring):
    fake_keyring[("etsy-automation", "etsy_shared_secret")] = "SEC"
    e = Etsy("KEY", min_interval=0)
    e.sleeps = []
    e.sleep = e.sleeps.append
    return e


@responses.activate
def test_api_key_header_pair_format(api):
    responses.get(BASE + "/shops/1", json={"shop_id": 1})
    api.get("/shops/1")
    assert responses.calls[0].request.headers["x-api-key"] == "KEY:SEC"


@responses.activate
def test_paginate_collects_236_listings(api):
    url = BASE + "/shops/1/listings/active"
    for off, n in [(0, 100), (100, 100), (200, 36)]:
        responses.get(url, match=[responses.matchers.query_param_matcher({"limit": "100", "offset": str(off)})],
                      json={"count": 236, "results": [{"listing_id": off + i} for i in range(n)]})
    got = list(api.paginate("/shops/1/listings/active"))
    assert len(got) == 236 and got[-1]["listing_id"] == 235


@responses.activate
def test_backoff_on_429_then_success(api):
    url = BASE + "/shops/1"
    responses.get(url, status=429)
    responses.get(url, status=503)
    responses.get(url, json={"ok": True})
    assert api.get("/shops/1") == {"ok": True}
    assert api.sleeps == [1, 2]


@responses.activate
def test_raises_after_5_retries(api):
    responses.get(BASE + "/shops/1", status=429)
    with pytest.raises(EtsyError):
        api.get("/shops/1")
    assert api.sleeps == [1, 2, 4, 8, 16]
    assert len(responses.calls) == 6


@responses.activate
def test_4xx_raises_without_retry(api):
    responses.get(BASE + "/shops/1", status=404, json={"error": "nope"})
    with pytest.raises(EtsyError):
        api.get("/shops/1")
    assert api.sleeps == []


@responses.activate
def test_error_after_retries_says_what_etsy_said(api):
    url = BASE + "/shops/1/listings/9/videos"
    responses.post(url, status=429, json={"error": "The listing already has the maximum number of videos allowed."})
    with pytest.raises(EtsyError, match="maximum number of videos"):
        api.post("/shops/1/listings/9/videos", data={})
