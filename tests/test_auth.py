import pytest
import responses

from etsy import auth


@pytest.fixture(autouse=True)
def clear_cache():
    auth._cache.clear()


@responses.activate
def test_refresh_saves_new_token_before_returning(fake_keyring):
    fake_keyring[(auth.SERVICE, "etsy_refresh_token")] = "R1"
    responses.post(auth.TOKEN_URL, json={"access_token": "A1", "refresh_token": "R2", "expires_in": 3600})
    assert auth.access_token("KEY") == "A1"
    assert fake_keyring[(auth.SERVICE, "etsy_refresh_token")] == "R2"
    assert "refresh_token=R1" in responses.calls[0].request.body


@responses.activate
def test_access_token_cached_until_near_expiry(fake_keyring):
    fake_keyring[(auth.SERVICE, "etsy_refresh_token")] = "R1"
    responses.post(auth.TOKEN_URL, json={"access_token": "A1", "refresh_token": "R2", "expires_in": 3600})
    auth.access_token("KEY")
    auth.access_token("KEY")
    assert len(responses.calls) == 1


@responses.activate
def test_expired_refresh_raises_AuthExpired(fake_keyring):
    fake_keyring[(auth.SERVICE, "etsy_refresh_token")] = "R1"
    responses.post(auth.TOKEN_URL, status=400, json={"error": "invalid_grant"})
    with pytest.raises(auth.AuthExpired):
        auth.access_token("KEY")


def test_missing_refresh_token_raises_AuthExpired(fake_keyring):
    with pytest.raises(auth.AuthExpired):
        auth.access_token("KEY")


def test_pkce_challenge_is_s256_of_verifier():
    import base64, hashlib
    v, c = auth.pkce_pair()
    assert c == base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    assert 43 <= len(v) <= 128
