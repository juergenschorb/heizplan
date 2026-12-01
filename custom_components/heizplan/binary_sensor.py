"""Warnung je Raum: Plan will heizen, Thermostat steht aber auf Aus."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN, MODES
from .room import HeizplanRoom

# Aus aus diesen Gründen ist gewollt (Versatile Thermostat: Attribut hvac_off_reason)
INTENDED_OFF = ("window_detection", "auto_start_stop", "power", "safety")


def _window_open(attrs: dict[str, Any]) -> bool:
    """Fenster offen laut Thermostat (Versatile Thermostat, flache oder verschachtelte Attribute)."""
    groups = [attrs, *(v for v in attrs.values() if isinstance(v, dict))]
    return any(
        str(g.get(key)).lower() in ("on", "true")
        for g in groups
        for key in ("window_state", "window_auto_state")
    )


def thermostat_off_unintended(state: State | None) -> bool:
    """Thermostat steht auf Aus, ohne dass Fenster oder Abschaltautomatik der Grund sind."""
    if state is None or state.state != "off":
        return False
    reason = state.attributes.get("hvac_off_reason")
    if reason in INTENDED_OFF:
        return False
    return not _window_open(dict(state.attributes))


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([ThermostatOffSensor(hass.data[DOMAIN][entry.entry_id])])


class ThermostatOffSensor(BinarySensorEntity):
    """An, wenn der Plan Komfort/Eco/Frostschutz vorgibt, das Thermostat aber aus ist."""

    _attr_has_entity_name = True
    _attr_translation_key = "thermostat_off"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_should_poll = False

    def __init__(self, room: HeizplanRoom) -> None:
        self._room = room
        self._attr_unique_id = f"{room.entry.entry_id}_thermostat_off"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, room.entry.entry_id)},
            name=f"Heizplan {room.name}",
            manufacturer="Heizplan",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._room.add_listener(self._updated))
        if self._room.climate:
            self.async_on_remove(
                async_track_state_change_event(self.hass, [self._room.climate], self._climate_changed)
            )

    @callback
    def _climate_changed(self, event: Event) -> None:
        self.async_write_ha_state()

    @callback
    def _updated(self) -> None:
        self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        if self._room.state() not in MODES:
            return False
        return thermostat_off_unintended(self.hass.states.get(self._room.climate))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"climate": self._room.climate, "plan_mode": self._room.state()}
