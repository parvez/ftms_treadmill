"""Sensors for the treadmill."""
from __future__ import annotations

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfEnergy,
    UnitOfLength,
    UnitOfSpeed,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import codec
from .const import DOMAIN
from .entity import TreadmillEntity

# Readings of this moment. They mean nothing once the treadmill is disconnected;
# the totals for the session stay visible until the next one.
LIVE = {"speed", "incline", "heart_rate"}

# Home Assistant converts km and km/h to miles and mph where those are used.
SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="speed",
        name="Speed",
        device_class=SensorDeviceClass.SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    SensorEntityDescription(
        key="incline",
        name="Incline",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        icon="mdi:slope-uphill",
    ),
    SensorEntityDescription(
        key="distance",
        name="Distance this session",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        icon="mdi:map-marker-distance",
    ),
    SensorEntityDescription(
        key="elapsed",
        name="Elapsed time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
    SensorEntityDescription(
        key="calories",
        name="Calories",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_CALORIE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        icon="mdi:fire",
    ),
    SensorEntityDescription(
        key="heart_rate",
        name="Heart rate",
        native_unit_of_measurement="bpm",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:heart-pulse",
    ),
    SensorEntityDescription(
        key="average_speed",
        name="Average speed",
        device_class=SensorDeviceClass.SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="elevation_gain",
        name="Elevation gain",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        icon="mdi:elevation-rise",
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            *(TreadmillSensor(coordinator, entry, d) for d in SENSORS),
            TreadmillOdometer(coordinator, entry, "total_distance"),
            TreadmillSignal(coordinator, entry, "rssi"),
            TreadmillRouteSensor(coordinator, entry, "route"),
        ]
    )


class TreadmillSensor(TreadmillEntity, SensorEntity):
    """One reading. Unknown when the treadmill doesn't send it."""

    def __init__(self, coordinator, entry: ConfigEntry, description) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def native_value(self):
        key = self.entity_description.key
        if key == "speed":
            return self.coordinator.data.get("speed") or 0.0
        if key in LIVE and not self.coordinator.connected:
            return None
        return self.coordinator.data.get(key)


class TreadmillOdometer(TreadmillEntity, RestoreSensor):
    """Lifetime distance seen by Home Assistant, kept over restarts."""

    _attr_name = "Total distance"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:counter"
    _total = 0.0
    _last: float | None = None

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_sensor_data()
        if last and last.native_value is not None:
            try:
                self._total = float(last.native_value)
            except (TypeError, ValueError):
                self._total = 0.0
        self._last = self.coordinator.data.get("distance")
        await super().async_added_to_hass()

    @property
    def native_value(self) -> float:
        return round(self._total, 3)

    def _handle_update(self) -> None:
        distance = self.coordinator.data.get("distance")
        if distance is None or distance == self._last:
            return
        self._total += codec.odometer_step(self._last, distance)
        self._last = distance
        self.async_write_ha_state()


class TreadmillSignal(TreadmillEntity, SensorEntity):
    """Signal strength when the connection was made."""

    _attr_name = "Signal strength"
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    @property
    def native_value(self) -> int | None:
        return self.coordinator.rssi


class TreadmillRouteSensor(TreadmillEntity, SensorEntity):
    """Holds the route line for the card's map."""

    _attr_name = "Route"
    _attr_icon = "mdi:map-marker-path"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _unrecorded_attributes = frozenset({"points"})
    _shown = None

    @property
    def native_value(self) -> str:
        return self.coordinator.route["source"]

    @property
    def extra_state_attributes(self) -> dict:
        route = self.coordinator.route
        points = route["points"]
        step = max(1, len(points) // 250)  # keep the attribute small
        thinned = [[round(lat, 6), round(lon, 6)] for lat, lon in points[::step]]
        finish = [round(points[-1][0], 6), round(points[-1][1], 6)]
        if thinned[-1] != finish:
            thinned.append(finish)  # thinning can skip the end of the route
        return {
            "points": thinned,
            # 4 decimals: the card divides by this to count laps.
            "total_miles": round(route["cumulative"][-1], 4),
            "out_and_back": route["out_and_back"],
            "route_name": route["name"],
        }

    def _handle_update(self) -> None:
        # The route rarely changes, so don't rebuild it on every packet.
        if self._shown is not self.coordinator.route:
            self._shown = self.coordinator.route
            self.async_write_ha_state()
