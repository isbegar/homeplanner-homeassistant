"""Cliente de la API de HomePlanner (/ha-api/v1)."""
from __future__ import annotations

from typing import Any

import aiohttp


class HomePlannerError(Exception):
    """Error genérico de la API."""


class HomePlannerAuthError(HomePlannerError):
    """Token rechazado."""


class HomePlannerConnectionError(HomePlannerError):
    """No se pudo conectar."""


class HomePlannerApi:
    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self._session = session
        self._base = url.rstrip("/") + "/ha-api/v1"
        self._headers = {"Authorization": f"Bearer {token}"}

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            async with self._session.request(
                method,
                self._base + path,
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=15),
                **kwargs,
            ) as resp:
                if resp.status in (401, 403):
                    raise HomePlannerAuthError("Token no válido")
                if resp.status >= 400:
                    try:
                        data = await resp.json()
                        msg = data.get("error", resp.reason)
                    except Exception:  # noqa: BLE001
                        msg = resp.reason
                    raise HomePlannerError(f"{resp.status}: {msg}")
                return await resp.json()
        except aiohttp.ClientError as err:
            raise HomePlannerConnectionError(str(err)) from err
        except TimeoutError as err:
            raise HomePlannerConnectionError("Tiempo de espera agotado") from err

    async def summary(self) -> dict[str, Any]:
        return await self._request("GET", "/summary")

    async def meals(self, start: str, end: str) -> list[dict[str, Any]]:
        data = await self._request("GET", "/meals", params={"from": start, "to": end})
        return data["meals"]

    async def shopping(self) -> list[dict[str, Any]]:
        return (await self._request("GET", "/shopping"))["items"]

    async def tasks(self) -> dict[str, Any]:
        return await self._request("GET", "/tasks")

    async def task_calendar(self, start: str, end: str) -> list[dict[str, Any]]:
        data = await self._request("GET", "/tasks/calendar", params={"from": start, "to": end})
        return data["items"]

    async def events(self, start: str, end: str) -> list[dict[str, Any]]:
        data = await self._request("GET", "/events", params={"from": start, "to": end})
        return data["events"]

    async def add_task(self, title: str, due_on: str | None = None) -> dict[str, Any]:
        body = {"title": title}
        if due_on:
            body["due_on"] = due_on
        return await self._request("POST", "/tasks", json=body)

    async def move_task(self, task_id: str, due_on: str) -> None:
        await self._request("PATCH", f"/tasks/{task_id}", json={"due_on": due_on})

    async def complete_task(self, task_id: str) -> None:
        await self._request("POST", f"/tasks/{task_id}/done", json={})

    async def reopen_task(self, task_id: str) -> None:
        await self._request("POST", f"/tasks/{task_id}/undo", json={})

    async def stock(self) -> list[dict[str, Any]]:
        return (await self._request("GET", "/stock"))["items"]

    async def add_stock(self, name: str) -> dict[str, Any]:
        return await self._request("POST", "/stock", json={"name": name})

    async def remove_stock(self, item_id: str) -> None:
        await self._request("DELETE", f"/stock/{item_id}")

    async def add_item(self, name: str, qty: str = "") -> dict[str, Any]:
        return await self._request("POST", "/shopping", json={"name": name, "qty": qty})

    async def set_checked(self, item_id: str, checked: bool) -> dict[str, Any]:
        return await self._request("PATCH", f"/shopping/{item_id}", json={"checked": checked})

    async def remove_item(self, item_id: str) -> None:
        await self._request("DELETE", f"/shopping/{item_id}")
