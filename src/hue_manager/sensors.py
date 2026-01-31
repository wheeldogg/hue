"""Sensor and switch operations for Philips Hue."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from rich.console import Console
from rich.table import Table


@dataclass
class Sensor:
    """Represents a Hue sensor or switch."""

    id: str
    name: str
    type: str
    model_id: str
    manufacturer: str
    product_name: str
    battery: Optional[int]
    reachable: bool
    last_updated: Optional[str]

    @classmethod
    def from_api(cls, sensor_id: str, data: dict) -> Sensor:
        """Create a Sensor from API response data."""
        config = data.get("config", {})
        state = data.get("state", {})

        return cls(
            id=sensor_id,
            name=data.get("name", "Unknown"),
            type=data.get("type", "Unknown"),
            model_id=data.get("modelid", ""),
            manufacturer=data.get("manufacturername", ""),
            product_name=data.get("productname", ""),
            battery=config.get("battery"),
            reachable=config.get("reachable", True),
            last_updated=state.get("lastupdated"),
        )


def is_physical_device(sensor: Sensor) -> bool:
    """Check if the sensor is a physical device (not a software sensor)."""
    # Filter out software/virtual sensors
    virtual_types = [
        "Daylight",
        "CLIPGenericStatus",
        "CLIPGenericFlag",
        "CLIPSwitch",
        "CLIPOpenClose",
        "CLIPPresence",
        "CLIPTemperature",
        "CLIPHumidity",
        "CLIPLightlevel",
        "Geofence",
    ]
    return sensor.type not in virtual_types


def get_sensor_category(sensor: Sensor) -> str:
    """Categorize the sensor type."""
    type_lower = sensor.type.lower()
    model_lower = sensor.model_id.lower() if sensor.model_id else ""

    if "switch" in type_lower or "button" in type_lower:
        return "Switch"
    if "motion" in type_lower or "presence" in type_lower:
        return "Motion"
    if "temperature" in type_lower:
        return "Temperature"
    if "light" in type_lower and "level" in type_lower:
        return "Light Level"
    if "rotary" in type_lower or "dial" in model_lower:
        return "Dial"
    if "tap" in model_lower:
        return "Tap"
    if "dimmer" in model_lower:
        return "Dimmer"
    return "Other"


async def get_all_sensors(conn) -> List[Sensor]:
    """Get all sensors from the bridge."""
    sensors_data = await conn.get_all_sensors()

    sensors = []
    for sensor_id, sensor_data in sensors_data.items():
        sensor = Sensor.from_api(sensor_id, sensor_data)
        sensors.append(sensor)

    return sorted(sensors, key=lambda x: (not is_physical_device(x), x.name))


async def get_physical_sensors(conn) -> List[Sensor]:
    """Get only physical sensors/switches (not virtual/software sensors)."""
    all_sensors = await get_all_sensors(conn)
    return [s for s in all_sensors if is_physical_device(s)]


def display_sensors_table(
    sensors: List[Sensor], show_virtual: bool = False, console: Optional[Console] = None
) -> None:
    """Display sensors in a rich table."""
    if console is None:
        console = Console()

    if not show_virtual:
        sensors = [s for s in sensors if is_physical_device(s)]

    table = Table(title="Hue Switches & Sensors", show_lines=False)
    table.add_column("ID", style="dim", width=4)
    table.add_column("Name", style="cyan", min_width=20)
    table.add_column("Category", style="blue")
    table.add_column("Type", style="green")
    table.add_column("Battery", justify="right")
    table.add_column("Reachable", justify="center")

    for sensor in sensors:
        category = get_sensor_category(sensor)
        battery = f"{sensor.battery}%" if sensor.battery is not None else "-"

        # Color battery based on level
        if sensor.battery is not None:
            if sensor.battery > 50:
                battery = f"[green]{battery}[/green]"
            elif sensor.battery > 20:
                battery = f"[yellow]{battery}[/yellow]"
            else:
                battery = f"[red]{battery}[/red]"

        reachable_icon = "[green]✓[/green]" if sensor.reachable else "[red]✗[/red]"

        table.add_row(
            sensor.id,
            sensor.name,
            category,
            sensor.product_name or sensor.type,
            battery,
            reachable_icon,
        )

    console.print(table)
    physical = sum(1 for s in sensors if is_physical_device(s))
    console.print(f"\n[dim]Total: {len(sensors)} sensors ({physical} physical devices)[/dim]")
