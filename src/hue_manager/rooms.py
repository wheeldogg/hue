"""Room and zone operations for Philips Hue."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from rich.console import Console
from rich.table import Table
from rich.tree import Tree


@dataclass
class Room:
    """Represents a Hue room or zone."""

    id: str
    name: str
    type: str  # "Room" or "Zone"
    light_ids: List[str]
    is_on: bool
    brightness: Optional[int]

    @classmethod
    def from_api(cls, group_id: str, data: dict) -> Room:
        """Create a Room from API response data."""
        state = data.get("state", {})
        action = data.get("action", {})
        return cls(
            id=group_id,
            name=data.get("name", "Unknown"),
            type=data.get("type", "Room"),
            light_ids=data.get("lights", []),
            is_on=state.get("any_on", False),
            brightness=action.get("bri"),
        )


async def get_all_rooms(conn) -> List[Room]:
    """Get all rooms from the bridge."""
    groups_data = await conn.get_all_groups()

    rooms = []
    for group_id, group_data in groups_data.items():
        group_type = group_data.get("type", "")
        if group_type in ("Room", "Zone"):
            rooms.append(Room.from_api(group_id, group_data))

    return sorted(rooms, key=lambda x: (x.type, x.name))


async def get_room_with_lights(conn, room_id: str) -> Tuple[Room, list]:
    """Get a room with its full light details."""
    from .lights import Light

    groups_data = await conn.get_all_groups()
    lights_data = await conn.get_all_lights()

    if room_id not in groups_data:
        raise ValueError(f"Room {room_id} not found")

    room = Room.from_api(room_id, groups_data[room_id])
    lights = []
    for light_id in room.light_ids:
        if light_id in lights_data:
            light = Light.from_api(light_id, lights_data[light_id])
            light.room_id = room.id
            light.room_name = room.name
            lights.append(light)

    return room, lights


def display_rooms_table(rooms: List[Room], console: Optional[Console] = None) -> None:
    """Display rooms in a rich table."""
    if console is None:
        console = Console()

    table = Table(title="Hue Rooms & Zones", show_lines=False)
    table.add_column("ID", style="dim", width=4)
    table.add_column("Name", style="cyan", min_width=20)
    table.add_column("Type", style="blue")
    table.add_column("Lights", justify="right", style="green")
    table.add_column("State", justify="center")
    table.add_column("Brightness", justify="right")

    for room in rooms:
        state_icon = "[green]●[/green]" if room.is_on else "[dim]○[/dim]"
        brightness = f"{room.brightness}" if room.brightness is not None else "-"
        type_style = "[blue]Room[/blue]" if room.type == "Room" else "[magenta]Zone[/magenta]"

        table.add_row(
            room.id,
            room.name,
            type_style,
            str(len(room.light_ids)),
            state_icon,
            brightness,
        )

    console.print(table)
    room_count = sum(1 for r in rooms if r.type == "Room")
    zone_count = sum(1 for r in rooms if r.type == "Zone")
    console.print(f"\n[dim]Total: {room_count} rooms, {zone_count} zones[/dim]")


def display_rooms_tree(
    rooms: List[Room], lights_by_id: Dict, console: Optional[Console] = None
) -> None:
    """Display rooms as a tree with their lights."""
    if console is None:
        console = Console()

    tree = Tree("[bold]Hue Rooms & Zones[/bold]")

    # Group by type
    room_groups = [r for r in rooms if r.type == "Room"]
    zone_groups = [r for r in rooms if r.type == "Zone"]

    if room_groups:
        rooms_branch = tree.add("[blue]Rooms[/blue]")
        for room in sorted(room_groups, key=lambda x: x.name):
            state = "[green]●[/green]" if room.is_on else "[dim]○[/dim]"
            room_branch = rooms_branch.add(f"{state} [cyan]{room.name}[/cyan]")
            for light_id in room.light_ids:
                if light_id in lights_by_id:
                    light = lights_by_id[light_id]
                    light_state = (
                        "[green]●[/green]"
                        if light.get("state", {}).get("on")
                        else "[dim]○[/dim]"
                    )
                    room_branch.add(f"{light_state} {light.get('name', 'Unknown')}")

    if zone_groups:
        zones_branch = tree.add("[magenta]Zones[/magenta]")
        for zone in sorted(zone_groups, key=lambda x: x.name):
            state = "[green]●[/green]" if zone.is_on else "[dim]○[/dim]"
            zone_branch = zones_branch.add(f"{state} [cyan]{zone.name}[/cyan]")
            for light_id in zone.light_ids:
                if light_id in lights_by_id:
                    light = lights_by_id[light_id]
                    light_state = (
                        "[green]●[/green]"
                        if light.get("state", {}).get("on")
                        else "[dim]○[/dim]"
                    )
                    zone_branch.add(f"{light_state} {light.get('name', 'Unknown')}")

    console.print(tree)
