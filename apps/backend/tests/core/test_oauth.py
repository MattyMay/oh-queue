from urllib.parse import parse_qs, urlsplit

import httpx2
from starlette.requests import Request

from app.core.oauth import register_provider
from tests.conftest import TEST_SETTINGS

DISCOVERY_URL = "https://provider.example/.well-known/openid-configuration"
AUTHORIZATION_ENDPOINT = "https://provider.example/oauth2/authorize"
CALLBACK = "http://backend.example/api/v1/auth/callback"


async def test_the_client_signs_in_at_the_discovered_endpoint_with_pkce() -> (
    None
):
    config = TEST_SETTINGS.model_copy(
        update={
            "OIDC_DISCOVERY_URL": DISCOVERY_URL,
            "OIDC_CLIENT_ID": "the-client",
        }
    )
    client = register_provider(config, httpx2.MockTransport(discovery))

    resp = await client.authorize_redirect(blank_request(), CALLBACK)

    url = urlsplit(resp.headers["location"])
    query = parse_qs(url.query)
    assert f"{url.scheme}://{url.netloc}{url.path}" == AUTHORIZATION_ENDPOINT
    assert query["client_id"] == ["the-client"]
    assert query["response_type"] == ["code"]
    assert query["redirect_uri"] == [CALLBACK]
    assert set(query["scope"][0].split()) == {"openid", "email", "profile"}
    assert query["code_challenge_method"] == ["S256"]
    assert query["code_challenge"]


def discovery(request: httpx2.Request) -> httpx2.Response:
    """Answer for the provider: its discovery document, and nothing else."""
    if str(request.url) != DISCOVERY_URL:
        return httpx2.Response(404)
    return httpx2.Response(
        200,
        json={
            "issuer": "https://provider.example",
            "authorization_endpoint": AUTHORIZATION_ENDPOINT,
            "token_endpoint": "https://provider.example/oauth2/token",
        },
    )


def blank_request() -> Request:
    """A request with an empty session, where the client keeps its state."""
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [],
            "query_string": b"",
            "session": {},
        }
    )
