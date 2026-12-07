"""Temperaturen je Raum: Komfort, Eco, Frostschutz (schreiben in die Preset-Zahlen des Thermostats)."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN, MODES
from .room import HeizplanRoom


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    room: HeizplanRoom = hass.data[DOMAIN][entry.entry_id]
    # nur für Presets, für die das Thermostat eine Zahl hat
    async_add_entities([HeizplanPresetNumber(room, mode) for mode in MODES if room.preset_number(mode)])


class HeizplanPresetNumber(NumberEntity):
    """Spiegel der Preset-Temperatur des Thermostats, ändert direkt dessen Zahl."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:thermometer-lines"

    def __init__(self, room: HeizplanRoom, mode: str) -> None:
        self._room = room
        self._mode = mode
        self._source = room.preset_number(mode)
        self._attr_translation_key = f"temp_{mode}"
        self._attr_unique_id = f"{room.entry.entry_id}_temp_{mode}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, room.entry.entry_id)},
            name=f"Heizplan {room.name}",
            manufacturer="Heizplan",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        if self._source:
            self.async_on_remove(
                async_track_state_change_event(self.hass, [self._source], self._source_changed)
            )
        self.async_on_remove(self._room.add_listener(self._updated))

    @callback
    def _source_changed(self, event: Event) -> None:
        self.async_write_ha_state()

    @callback
    def _updated(self) -> None:
        self.async_write_ha_state()

    def _attr_from_source(self, name: str, default: float) -> float:
        state = self.hass.states.get(self._source) if self._source else None
        try:
            return float(state.attributes[name]) if state else default
        except (KeyError, TypeError, ValueError):
            return default

    @property
    def available(self) -> bool:
        return self._room.preset_temperature(self._mode) is not None

    @property
    def native_value(self) -> float | None:
        return self._room.preset_temperature(self._mode)

    @property
    def native_min_value(self) -> float:
        return self._attr_from_source("min", 5.0)

    @property
    def native_max_value(self) -> float:
        return self._attr_from_source("max", 35.0)

    @property
    def native_step(self) -> float:
        return self._attr_from_source("step", 0.5)

    async def async_set_native_value(self, value: float) -> None:
        if not self._source:
            raise HomeAssistantError("Das Thermostat hat keine Zahl für dieses Preset")
        await self.hass.services.async_call(
            "number", "set_value", {"entity_id": self._source, "value": value}, blocking=True
        )
