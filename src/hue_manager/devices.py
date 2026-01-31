"""Unified device listing and limits for Philips Hue."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .bridge import BridgeConnection


# Hue Bridge limits (varies by model)
BRIDGE_LIMITS = {
    "BSB001": {  # Bridge v1 (round)
        "lights": 50,
        "groups": 16,
        "scenes": 100,
        "sensors": 50,
        "rules": 100,
        "schedules": 100,
    },
    "BSB002": {  # Bridge v2 (square)
        "lights": 50,
        "groups": 63,
        "scenes": 200,
        "sensors": 250,
        "rules": 250,
        "schedules": 100,
    },
    "default": {  # Conservative defaults
        "lights": 50,
        "groups": 63,
        "scenes": 200,
        "sensors": 250,
        "rules": 250,
        "schedules": 100,
    },
}


@dataclass
class DeviceSummary:
    """Summary of all devices on the bridge."""

    lights: int
    rooms: int
    zones: int
    sensors: int
    physical_sensors: int
    scenes: int
    rules: int
    schedules: int
    bridge_model: str

    @property
    def limits(self) -> Dict[str, int]:
        """Get limits for this bridge model."""
        return BRIDGE_LIMITS.get(self.bridge_model, BRIDGE_LIMITS["default"])

    @property
    def groups(self) -> int:
        """Total groups (rooms + zones)."""
        return self.rooms + self.zones


async def get_device_summary(conn: BridgeConnection) -> DeviceSummary:
    """Get a summary of all devices on the bridge."""
    from .sensors import is_physical_device, Sensor

    # Fetch all data
    config = await conn.get_config()
    lights = await conn.get_all_lights()
    groups = await conn.get_all_groups()
    sensors_data = await conn.get_all_sensors()

    # Get scenes, rules, schedules from full state
    full_state = await conn.get_full_state()
    scenes = full_state.get("scenes", {})
    rules = full_state.get("rules", {})
    schedules = full_state.get("schedules", {})

    # Count rooms vs zones
    rooms = sum(1 for g in groups.values() if g.get("type") == "Room")
    zones = sum(1 for g in groups.values() if g.get("type") == "Zone")

    # Count physical sensors
    physical = 0
    for sensor_id, sensor_data in sensors_data.items():
        sensor = Sensor.from_api(sensor_id, sensor_data)
        if is_physical_device(sensor):
            physical += 1

    return DeviceSummary(
        lights=len(lights),
        rooms=rooms,
        zones=zones,
        sensors=len(sensors_data),
        physical_sensors=physical,
        scenes=len(scenes),
        rules=len(rules),
        schedules=len(schedules),
        bridge_model=config.get("modelid", "unknown"),
    )


def display_device_summary(summary: DeviceSummary, console: Optional[Console] = None) -> None:
    """Display device summary with limits."""
    if console is None:
        console = Console()

    limits = summary.limits

    table = Table(title="Device Summary", show_header=True, header_style="bold")
    table.add_column("Resource", style="cyan")
    table.add_column("Count", justify="right", style="green")
    table.add_column("Limit", justify="right", style="dim")
    table.add_column("Usage", justify="right")

    def usage_bar(count: int, limit: int) -> str:
        pct = (count / limit) * 100 if limit > 0 else 0
        if pct >= 90:
            color = "red"
        elif pct >= 70:
            color = "yellow"
        else:
            color = "green"
        return f"[{color}]{pct:.0f}%[/{color}]"

    # Lights
    table.add_row(
        "Lights",
        str(summary.lights),
        str(limits["lights"]),
        usage_bar(summary.lights, limits["lights"]),
    )

    # Groups (rooms + zones)
    table.add_row(
        "Groups (Rooms + Zones)",
        f"{summary.groups} ({summary.rooms}+{summary.zones})",
        str(limits["groups"]),
        usage_bar(summary.groups, limits["groups"]),
    )

    # Sensors
    table.add_row(
        "Sensors",
        f"{summary.sensors} ({summary.physical_sensors} physical)",
        str(limits["sensors"]),
        usage_bar(summary.sensors, limits["sensors"]),
    )

    # Scenes
    table.add_row(
        "Scenes",
        str(summary.scenes),
        str(limits["scenes"]),
        usage_bar(summary.scenes, limits["scenes"]),
    )

    # Rules
    table.add_row(
        "Rules",
        str(summary.rules),
        str(limits["rules"]),
        usage_bar(summary.rules, limits["rules"]),
    )

    # Schedules
    table.add_row(
        "Schedules",
        str(summary.schedules),
        str(limits["schedules"]),
        usage_bar(summary.schedules, limits["schedules"]),
    )

    console.print(table)
    console.print(f"\n[dim]Bridge Model: {summary.bridge_model}[/dim]")

    # Warnings for near-limit resources
    warnings = []
    if summary.lights >= limits["lights"] * 0.9:
        warnings.append(f"Lights at {summary.lights}/{limits['lights']} - near limit!")
    if summary.groups >= limits["groups"] * 0.9:
        warnings.append(f"Groups at {summary.groups}/{limits['groups']} - near limit!")
    if summary.sensors >= limits["sensors"] * 0.9:
        warnings.append(f"Sensors at {summary.sensors}/{limits['sensors']} - near limit!")

    if warnings:
        console.print()
        for warning in warnings:
            console.print(f"[yellow]Warning: {warning}[/yellow]")
