"""Light listing and operations for Philips Hue."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from rich.console import Console
from rich.table import Table

from .bridge import BridgeConnection


@dataclass
class Light:
    """Represents a Hue light."""

    id: str
    name: str
    type: str
    model_id: str
    manufacturer: str
    product_name: str
    is_on: bool
    reachable: bool
    brightness: Optional[int]
    room_id: Optional[str] = None
    room_name: Optional[str] = None

    @classmethod
    def from_api(cls, light_id: str, data: dict) -> "Light":
        """Create a Light from API response data."""
        state = data.get("state", {})
        return cls(
            id=light_id,
            name=data.get("name", "Unknown"),
            type=data.get("type", "Unknown"),
            model_id=data.get("modelid", ""),
            manufacturer=data.get("manufacturername", "Philips"),
            product_name=data.get("productname", data.get("type", "Light")),
            is_on=state.get("on", False),
            reachable=state.get("reachable", False),
            brightness=state.get("bri"),
        )


async def get_all_lights(conn: BridgeConnection) -> List[Light]:
    """Get all lights from the bridge."""
    lights_data = await conn.get_all_lights()
    groups_data = await conn.get_all_groups()

    # Build room mapping (light_id -> room_name)
    light_to_room: Dict[str, Tuple[str, str]] = {}
    for group_id, group in groups_data.items():
        if group.get("type") == "Room":
            room_name = group.get("name", "Unknown")
            for light_id in group.get("lights", []):
                light_to_room[light_id] = (group_id, room_name)

    lights = []
    for light_id, light_data in lights_data.items():
        light = Light.from_api(light_id, light_data)
        if light_id in light_to_room:
            light.room_id, light.room_name = light_to_room[light_id]
        lights.append(light)

    return sorted(lights, key=lambda x: (x.room_name or "", x.name))


def display_lights_table(lights: List[Light], console: Optional[Console] = None) -> None:
    """Display lights in a rich table."""
    if console is None:
        console = Console()

    table = Table(title="Hue Lights", show_lines=False)
    table.add_column("ID", style="dim", width=4)
    table.add_column("Name", style="cyan", min_width=20)
    table.add_column("Room", style="blue")
    table.add_column("Type", style="green")
    table.add_column("State", justify="center")
    table.add_column("Reachable", justify="center")
    table.add_column("Brightness", justify="right")

    for light in lights:
        state_icon = "[green]●[/green]" if light.is_on else "[dim]○[/dim]"
        reachable_icon = "[green]✓[/green]" if light.reachable else "[red]✗[/red]"
        brightness = f"{light.brightness}" if light.brightness is not None else "-"

        table.add_row(
            light.id,
            light.name,
            light.room_name or "[dim]None[/dim]",
            light.product_name or light.type,
            state_icon,
            reachable_icon,
            brightness,
        )

    console.print(table)
    console.print(f"\n[dim]Total: {len(lights)} lights[/dim]")


def get_light_type_short(light: Light) -> str:
    """Get a short, friendly name for the light type."""
    product = (light.product_name or light.type or "").lower()

    # Map common product names to short types
    type_map = {
        "hue color lamp": "Color",
        "hue white lamp": "White",
        "hue ambiance lamp": "Ambiance",
        "hue white and color ambiance": "Color",
        "hue go": "Go",
        "hue lightstrip": "Strip",
        "hue lightstrip plus": "Strip",
        "hue play": "Play",
        "hue bloom": "Bloom",
        "hue iris": "Iris",
        "hue signe": "Signe",
        "hue gradient lightstrip": "Gradient",
        "hue white ambiance": "Ambiance",
        "extended color light": "Color",
        "color temperature light": "Ambiance",
        "dimmable light": "Dimmable",
        "on/off plug-in unit": "Plug",
        "smart plug": "Plug",
    }

    for key, value in type_map.items():
        if key in product:
            return value

    # Try to extract from model or type
    if "strip" in product:
        return "Strip"
    if "play" in product:
        return "Play"
    if "signe" in product:
        return "Signe"
    if "go" in product:
        return "Go"
    if "color" in product:
        return "Color"
    if "ambiance" in product:
        return "Ambiance"
    if "white" in product:
        return "White"

    return "Light"
