import httpx2


async def test_health(client: httpx2.AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_docs_are_served_under_api(client: httpx2.AsyncClient) -> None:
    for path in ("/api/docs", "/api/redoc"):
        resp = await client.get(path)
        assert resp.status_code == 200, path
