import httpx
import pytest
from fastapi import APIRouter, FastAPI
from pydantic import BaseModel

from app.api.bounded import bounded_route


class _Body(BaseModel):
    name: str


@pytest.mark.unit
async def test_the_limit_and_the_message_are_the_routers_own() -> None:
    router = APIRouter(route_class=bounded_route(20, "Expected {name}"))

    @router.put("/x")
    async def put(body: _Body) -> str:
        return body.name

    app = FastAPI()
    app.include_router(router)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        json_type = {"Content-Type": "application/json"}
        fits = await c.put("/x", content=b'{"name": "abcdefgh"}', headers=json_type)
        too_big = await c.put("/x", content=b'{"name": "abcdefghi"}', headers=json_type)
        bad = await c.put("/x", json={"name": 1})

    assert (fits.status_code, too_big.status_code) == (200, 413)
    assert (bad.status_code, bad.json()) == (422, {"detail": "Expected {name}"})
