"""Sensores: menús, preparación para mañana, compra pendiente y tareas de hoy."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, SLOT_DINNER, SLOT_LUNCH
from .coordinator import HomePlannerCoordinator


def _meal(day: str, slot: str) -> Callable[[dict[str, Any]], dict[str, Any] | None]:
    return lambda s: (s.get(day) or {}).get(slot)


@dataclass(frozen=True, kw_only=True)
class HomePlannerSensorDescription(SensorEntityDescription):
    meal: Callable[[dict[str, Any]], dict[str, Any] | None] | None = None


MEAL_SENSORS = (
    HomePlannerSensorDescription(key="today_lunch", translation_key="today_lunch", icon="mdi:food", meal=_meal("today", SLOT_LUNCH)),
    HomePlannerSensorDescription(key="today_dinner", translation_key="today_dinner", icon="mdi:food-variant", meal=_meal("today", SLOT_DINNER)),
    HomePlannerSensorDescription(key="tomorrow_lunch", translation_key="tomorrow_lunch", icon="mdi:food", meal=_meal("tomorrow", SLOT_LUNCH)),
    HomePlannerSensorDescription(key="tomorrow_dinner", translation_key="tomorrow_dinner", icon="mdi:food-variant", meal=_meal("tomorrow", SLOT_DINNER)),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: HomePlannerCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = [HomePlannerMealSensor(coordinator, entry, d) for d in MEAL_SENSORS]
    entities.append(HomePlannerPrepSensor(coordinator, entry))
    entities.append(HomePlannerShoppingSensor(coordinator, entry))
    entities.append(HomePlannerTasksSensor(coordinator, entry, "tasks_pending", "pending", "mdi:broom"))
    entities.append(HomePlannerTasksSensor(coordinator, entry, "tasks_done", "done", "mdi:check-all"))
    async_add_entities(entities)


class _Base(CoordinatorEntity[HomePlannerCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="HomePlanner", entry_type=DeviceEntryType.SERVICE
        )

    @property
    def _summary(self) -> dict[str, Any]:
        return self.coordinator.data["summary"]


class HomePlannerMealSensor(_Base):
    entity_description: HomePlannerSensorDescription

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry, description: HomePlannerSensorDescription) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def _current(self) -> dict[str, Any] | None:
        return self.entity_description.meal(self._summary)

    @property
    def native_value(self) -> str | None:
        return self._current["title"] if self._current else "Sin planificar"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        m = self._current or {}
        return {
            "resumen": m.get("summary", ""),
            "preparar_antes": m.get("prepAhead", ""),
            "etiquetas": m.get("tags", []),
            "puntuacion": m.get("rating"),
            "fecha": self._summary.get("date"),
        }


class HomePlannerPrepSensor(_Base):
    _attr_translation_key = "prep_tomorrow"
    _attr_icon = "mdi:clock-check-outline"

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "prep_tomorrow")

    @property
    def native_value(self) -> int:
        return len(self._summary.get("prep_for_tomorrow", []))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        items = self._summary.get("prep_for_tomorrow", [])
        return {
            "tareas": items,
            "texto": "\n".join(f"{i['title']}: {i['prepAhead']}" for i in items),
        }


class HomePlannerShoppingSensor(_Base):
    _attr_translation_key = "shopping_pending"
    _attr_icon = "mdi:cart"
    _attr_native_unit_of_measurement = "artículos"

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "shopping_pending")

    @property
    def native_value(self) -> int:
        return sum(1 for i in self.coordinator.data["items"] if not i["checked"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"total": len(self.coordinator.data["items"])}


def _task_line(task: dict[str, Any]) -> str:
    extra = [x for x in (task.get("time"), task.get("assignee"), "atrasada" if task.get("overdue") else "") if x]
    return f"{task['title']} ({', '.join(extra)})" if extra else task["title"]


class HomePlannerTasksSensor(_Base):
    """Número de tareas de casa de hoy (pendientes o hechas)."""

    _attr_native_unit_of_measurement = "tareas"

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry, key: str, group: str, icon: str) -> None:
        super().__init__(coordinator, entry, key)
        self._attr_translation_key = key
        self._attr_icon = icon
        self._group = group

    @property
    def _tasks(self) -> list[dict[str, Any]]:
        return self.coordinator.data["tasks"][self._group]

    @property
    def native_value(self) -> int:
        return len(self._tasks)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "tareas": self._tasks,
            "atrasadas": sum(1 for t in self._tasks if t.get("overdue")),
            "texto": "\n".join(_task_line(t) for t in self._tasks),
        }
