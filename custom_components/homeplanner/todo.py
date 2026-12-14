"""Listas de Home Assistant: compra, stock de casa y tareas de hoy (se sincronizan con la web)."""
from __future__ import annotations

from datetime import date

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import HomePlannerError
from .const import DOMAIN
from .coordinator import HomePlannerCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [HomePlannerShoppingList(coordinator, entry), HomePlannerStockList(coordinator, entry), HomePlannerTasksList(coordinator, entry)]
    )


class _BaseList(CoordinatorEntity[HomePlannerCoordinator], TodoListEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="HomePlanner", entry_type=DeviceEntryType.SERVICE
        )

    async def _run(self, coro) -> None:
        try:
            await coro
        except HomePlannerError as err:
            raise HomeAssistantError(f"HomePlanner: {err}") from err
        await self.coordinator.async_request_refresh()


class HomePlannerShoppingList(_BaseList):
    _attr_translation_key = "shopping"
    _attr_icon = "mdi:cart"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
    )

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "shopping")

    @property
    def todo_items(self) -> list[TodoItem]:
        return [
            TodoItem(
                uid=i["id"],
                summary=f"{i['name']} ({i['qty']})" if i.get("qty") else i["name"],
                status=TodoItemStatus.COMPLETED if i["checked"] else TodoItemStatus.NEEDS_ACTION,
                description=i.get("section") or None,
            )
            for i in self.coordinator.data["items"]
        ]

    async def async_create_todo_item(self, item: TodoItem) -> None:
        await self._run(self.coordinator.api.add_item((item.summary or "").strip()))

    async def async_update_todo_item(self, item: TodoItem) -> None:
        if item.status is not None:
            await self._run(self.coordinator.api.set_checked(item.uid, item.status == TodoItemStatus.COMPLETED))

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        for uid in uids:
            try:
                await self.coordinator.api.remove_item(uid)
            except HomePlannerError as err:
                raise HomeAssistantError(f"HomePlanner: {err}") from err
        await self.coordinator.async_request_refresh()


class HomePlannerStockList(_BaseList):
    """Lo que hay en casa. Marcar un artículo como completado significa que se ha acabado."""

    _attr_translation_key = "stock"
    _attr_icon = "mdi:fridge-outline"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
    )

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "stock")

    @property
    def todo_items(self) -> list[TodoItem]:
        return [
            TodoItem(
                uid=i["id"],
                summary=f"{i['name']} ({i['qty']})" if i.get("qty") else i["name"],
                status=TodoItemStatus.NEEDS_ACTION,
                description=f"Caduca el {i['expires_on']}" if i.get("expires_on") else None,
            )
            for i in self.coordinator.data["stock"]
        ]

    async def async_create_todo_item(self, item: TodoItem) -> None:
        name = (item.summary or "").strip()
        # Si ya está apuntado no se toca, para no borrar su cantidad.
        if any(i["name"].casefold() == name.casefold() for i in self.coordinator.data["stock"]):
            return
        await self._run(self.coordinator.api.add_stock(name))

    async def async_update_todo_item(self, item: TodoItem) -> None:
        if item.status == TodoItemStatus.COMPLETED:
            await self._run(self.coordinator.api.remove_stock(item.uid))

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        for uid in uids:
            await self._run(self.coordinator.api.remove_stock(uid))


class HomePlannerTasksList(_BaseList):
    """Tareas de casa de hoy. No se pueden borrar desde aquí: borrar una periódica eliminaría toda la serie."""

    _attr_translation_key = "tasks"
    _attr_icon = "mdi:broom"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM
    )

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "tasks")

    @property
    def todo_items(self) -> list[TodoItem]:
        tasks = self.coordinator.data["tasks"]
        items = []
        for t in [*tasks["pending"], *tasks["done"]]:
            extra = [x for x in (t.get("time"), t.get("assignee"), "Atrasada" if t.get("overdue") else "") if x]
            items.append(
                TodoItem(
                    uid=t["id"],
                    summary=t["title"],
                    status=TodoItemStatus.COMPLETED if t["done"] else TodoItemStatus.NEEDS_ACTION,
                    due=date.fromisoformat(t["date"]),
                    description=" · ".join(extra) or None,
                )
            )
        return items

    async def async_create_todo_item(self, item: TodoItem) -> None:
        due = item.due.isoformat()[:10] if item.due else None
        await self._run(self.coordinator.api.add_task((item.summary or "").strip(), due))

    async def async_update_todo_item(self, item: TodoItem) -> None:
        current = next((t for t in self.todo_items if t.uid == item.uid), None)
        if current is None:
            return
        api = self.coordinator.api
        if item.status is not None and item.status != current.status:
            done = item.status == TodoItemStatus.COMPLETED
            await self._run(api.complete_task(item.uid) if done else api.reopen_task(item.uid))
        elif item.due and current.status == TodoItemStatus.NEEDS_ACTION and item.due.isoformat()[:10] != current.due.isoformat():
            await self._run(api.move_task(item.uid, item.due.isoformat()[:10]))
