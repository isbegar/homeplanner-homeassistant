"""Calendarios: menú, tareas de casa y los calendarios importados en HomePlanner."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SLOT_NAMES, SLOT_TIMES
from .coordinator import HomePlannerCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [HomePlannerCalendar(coordinator, entry), HomePlannerTasksCalendar(coordinator, entry), HomePlannerAgendaCalendar(coordinator, entry)]
    )


def _to_event(meal: dict) -> CalendarEvent:
    day = date.fromisoformat(meal["date"])
    (sh, sm), (eh, em) = SLOT_TIMES[meal["slot"]]
    tz = dt_util.DEFAULT_TIME_ZONE
    description = meal.get("summary") or ""
    if meal.get("prepAhead"):
        description += f"\nPreparar antes: {meal['prepAhead']}"
    return CalendarEvent(
        start=datetime.combine(day, time(sh, sm), tzinfo=tz),
        end=datetime.combine(day, time(eh, em), tzinfo=tz),
        summary=f"{SLOT_NAMES.get(meal['slot'], '')}: {meal['title']}",
        description=description.strip() or None,
    )


class HomePlannerCalendar(CalendarEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "meals"
    _attr_icon = "mdi:silverware-fork-knife"

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_calendar"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="HomePlanner", entry_type=DeviceEntryType.SERVICE
        )
        self._event: CalendarEvent | None = None

    @property
    def event(self) -> CalendarEvent | None:
        return self._event

    async def async_update(self) -> None:
        """Próxima comida (o la que está en curso)."""
        now = dt_util.now()
        today = now.date()
        meals = await self._coordinator.api.meals(today.isoformat(), (today + timedelta(days=7)).isoformat())
        upcoming = [e for e in map(_to_event, meals) if e.end > now]
        self._event = min(upcoming, key=lambda e: e.start) if upcoming else None

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        start = dt_util.as_local(start_date).date()
        end = dt_util.as_local(end_date).date()
        meals = await self._coordinator.api.meals(start.isoformat(), end.isoformat())
        return [e for e in map(_to_event, meals) if e.end > start_date and e.start < end_date]


def _timed_or_all_day(day: date, start: str | None, end: str | None, summary: str, description: str | None) -> CalendarEvent:
    if not start:
        return CalendarEvent(start=day, end=day + timedelta(days=1), summary=summary, description=description)
    tz = dt_util.DEFAULT_TIME_ZONE
    begin = datetime.combine(day, time.fromisoformat(start), tzinfo=tz)
    finish = datetime.combine(day, time.fromisoformat(end), tzinfo=tz) if end else begin + timedelta(minutes=30)
    if finish <= begin:
        finish = begin + timedelta(minutes=30)
    return CalendarEvent(start=begin, end=finish, summary=summary, description=description)


def _task_event(task: dict) -> CalendarEvent:
    extra = [x for x in (task.get("assignee"), "Atrasada" if task.get("overdue") else "") if x]
    title = f"✅ {task['title']}" if task.get("done") else task["title"]
    return _timed_or_all_day(date.fromisoformat(task["date"]), task.get("time"), None, title, " · ".join(extra) or None)


def _agenda_event(event: dict) -> CalendarEvent:
    start = None if event.get("all_day") else event.get("time")
    return _timed_or_all_day(date.fromisoformat(event["date"]), start, event.get("end_time"), event["title"], event.get("calendar"))


def _begins(event: CalendarEvent) -> datetime:
    return event.start if isinstance(event.start, datetime) else dt_util.start_of_local_day(event.start)


def _ends(event: CalendarEvent) -> datetime:
    return event.end if isinstance(event.end, datetime) else dt_util.start_of_local_day(event.end)


class _RangeCalendar(HomePlannerCalendar):
    """Base de los calendarios que piden sus eventos por rango de fechas (máx. 92 días)."""

    key = ""

    def __init__(self, coordinator: HomePlannerCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_{self.key}"

    async def _fetch(self, start: date, end: date) -> list[CalendarEvent]:
        raise NotImplementedError

    async def async_update(self) -> None:
        now = dt_util.now()
        events = await self._fetch(now.date(), now.date() + timedelta(days=7))
        upcoming = [e for e in events if _ends(e) > now]
        self._event = min(upcoming, key=_begins) if upcoming else None

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        start = dt_util.as_local(start_date).date()
        end = min(dt_util.as_local(end_date).date(), start + timedelta(days=92))
        events = await self._fetch(start, end)
        return [e for e in events if _ends(e) > start_date and _begins(e) < end_date]


class HomePlannerTasksCalendar(_RangeCalendar):
    _attr_translation_key = "tasks"
    _attr_icon = "mdi:broom"
    key = "tasks_calendar"

    async def _fetch(self, start: date, end: date) -> list[CalendarEvent]:
        items = await self._coordinator.api.task_calendar(start.isoformat(), end.isoformat())
        return [_task_event(t) for t in items]


class HomePlannerAgendaCalendar(_RangeCalendar):
    _attr_translation_key = "agenda"
    _attr_icon = "mdi:calendar-account"
    key = "agenda"

    async def _fetch(self, start: date, end: date) -> list[CalendarEvent]:
        return [_agenda_event(e) for e in await self._coordinator.api.events(start.isoformat(), end.isoformat())]
