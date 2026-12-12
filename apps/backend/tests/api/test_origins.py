import httpx2
import pytest

from app.core.config import Settings

LOGOUT_URL = "/api/v1/auth/logout"
HEALTH_URL = "/api/v1/health"


@pytest.mark.parametrize("fetch_site", ["same-site", "cross-site"])
async def test_a_write_from_another_origin_is_refused(
    client: httpx2.AsyncClient, fetch_site: str
) -> None:
    resp = await client.post(LOGOUT_URL, headers={"Sec-Fetch-Site": fetch_site})

    assert resp.status_code == 403
    assert "set-cookie" not in resp.headers


@pytest.mark.parametrize("fetch_site", ["same-origin", "none"])
async def test_a_write_from_the_app_or_the_user_is_allowed(
    client: httpx2.AsyncClient, fetch_site: str
) -> None:
    resp = await client.post(LOGOUT_URL, headers={"Sec-Fetch-Site": fetch_site})

    assert resp.status_code == 204


async def test_without_fetch_site_a_write_from_another_origin_is_refused(
    client: httpx2.AsyncClient,
) -> None:
    resp = await client.post(
        LOGOUT_URL, headers={"Origin": "http://elsewhere.example"}
    )

    assert resp.status_code == 403


async def test_without_fetch_site_a_write_from_the_frontend_is_allowed(
    client: httpx2.AsyncClient, config: Settings
) -> None:
    resp = await client.post(
        LOGOUT_URL, headers={"Origin": config.FRONTEND_URL}
    )

    assert resp.status_code == 204


async def test_a_write_from_a_client_that_is_not_a_browser_is_allowed(
    client: httpx2.AsyncClient,
) -> None:
    resp = await client.post(LOGOUT_URL)

    assert resp.status_code == 204


async def test_a_read_from_another_origin_is_allowed(
    client: httpx2.AsyncClient,
) -> None:
    resp = await client.get(
        HEALTH_URL,
        headers={
            "Sec-Fetch-Site": "cross-site",
            "Origin": "http://elsewhere.example",
        },
    )

    assert resp.status_code == 200
