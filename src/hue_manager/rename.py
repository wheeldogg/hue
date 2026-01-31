"""Bulk rename operations for Philips Hue devices."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from rich.console import Console
from rich.prompt import Confirm, Prompt
from rich.table import Table

from .bridge import BridgeConnection
from .lights import Light, get_all_lights, get_light_type_short


@dataclass
class RenameOperation:
    """Represents a planned rename operation."""

    device_type: str  # "light", "room", "sensor"
    device_id: str
    old_name: str
    new_name: str

    @property
    def changed(self) -> bool:
        return self.old_name != self.new_name


def parse_pattern(pattern: str, room: str, device_type: str, number: int) -> str:
    """
    Parse a naming pattern and substitute variables.

    Supported variables:
    - {room} - Room name
    - {type} - Device type (e.g., "Color", "Strip", "Ambiance")
    - {n} or {num} - Sequential number
    - {N} or {NUM} - Zero-padded number (01, 02, etc.)
    """
    result = pattern
    result = result.replace("{room}", room)
    result = result.replace("{Room}", room.title())
    result = result.replace("{ROOM}", room.upper())
    result = result.replace("{type}", device_type)
    result = result.replace("{Type}", device_type.title())
    result = result.replace("{TYPE}", device_type.upper())
    result = result.replace("{n}", str(number))
    result = result.replace("{num}", str(number))
    result = result.replace("{N}", f"{number:02d}")
    result = result.replace("{NUM}", f"{number:02d}")
    return result


def generate_pattern_renames(
    lights: List[Light], pattern: str = "{room} - {type} {n}"
) -> List[RenameOperation]:
    """
    Generate rename operations based on a naming pattern.

    Groups lights by room and type, then applies the pattern with sequential numbers.
    """
    operations = []

    # Group lights by room
    by_room: Dict[str, List[Light]] = defaultdict(list)
    for light in lights:
        room_name = light.room_name or "Unassigned"
        by_room[room_name].append(light)

    for room_name, room_lights in by_room.items():
        # Within each room, group by type
        by_type: Dict[str, List[Light]] = defaultdict(list)
        for light in room_lights:
            light_type = get_light_type_short(light)
            by_type[light_type].append(light)

        for light_type, type_lights in by_type.items():
            # Sort by current name for consistent numbering
            type_lights.sort(key=lambda x: x.name)

            for i, light in enumerate(type_lights, 1):
                new_name = parse_pattern(pattern, room_name, light_type, i)
                # Truncate to max 32 characters (Hue limit)
                new_name = new_name[:32]
                operations.append(
                    RenameOperation(
                        device_type="light",
                        device_id=light.id,
                        old_name=light.name,
                        new_name=new_name,
                    )
                )

    return operations


def display_rename_preview(
    operations: List[RenameOperation], console: Optional[Console] = None
) -> None:
    """Display a preview of rename operations."""
    if console is None:
        console = Console()

    # Filter to only changed names
    changed = [op for op in operations if op.changed]
    unchanged = [op for op in operations if not op.changed]

    if not changed:
        console.print("[yellow]No changes to make - all names already match the pattern.[/yellow]")
        return

    table = Table(title="Rename Preview", show_lines=False)
    table.add_column("ID", style="dim", width=4)
    table.add_column("Current Name", style="red", min_width=25)
    table.add_column("->", justify="center", width=3)
    table.add_column("New Name", style="green", min_width=25)

    for op in sorted(changed, key=lambda x: x.new_name):
        table.add_row(op.device_id, op.old_name, "->", op.new_name)

    console.print(table)
    console.print(f"\n[dim]{len(changed)} lights will be renamed, {len(unchanged)} unchanged[/dim]")


async def apply_renames(
    conn: BridgeConnection,
    operations: List[RenameOperation],
    console: Optional[Console] = None,
) -> Tuple[int, int]:
    """
    Apply rename operations to the bridge.

    Returns (success_count, error_count).
    """
    if console is None:
        console = Console()

    changed = [op for op in operations if op.changed]
    success = 0
    errors = 0

    with console.status("[bold green]Applying renames...") as status:
        for i, op in enumerate(changed):
            status.update(f"[bold green]Renaming {i + 1}/{len(changed)}: {op.new_name}")
            try:
                if op.device_type == "light":
                    await conn.rename_light(op.device_id, op.new_name)
                elif op.device_type == "room":
                    await conn.rename_group(op.device_id, op.new_name)
                elif op.device_type == "sensor":
                    await conn.rename_sensor(op.device_id, op.new_name)
                success += 1
            except Exception as e:
                console.print(f"[red]Error renaming {op.old_name}: {e}[/red]")
                errors += 1

    return success, errors


async def interactive_rename(
    conn: BridgeConnection, console: Optional[Console] = None
) -> List[RenameOperation]:
    """
    Interactive rename mode - let user select and rename devices one by one.
    """
    if console is None:
        console = Console()

    lights = await get_all_lights(conn)
    operations = []

    console.print("\n[bold]Interactive Rename Mode[/bold]")
    console.print("Enter new names for each light, or press Enter to skip.")
    console.print("Type 'q' to finish.\n")

    # Group by room for easier navigation
    by_room: Dict[str, List[Light]] = defaultdict(list)
    for light in lights:
        room_name = light.room_name or "Unassigned"
        by_room[room_name].append(light)

    for room_name in sorted(by_room.keys()):
        console.print(f"\n[bold blue]-- {room_name} --[/bold blue]")
        room_lights = sorted(by_room[room_name], key=lambda x: x.name)

        for light in room_lights:
            light_type = get_light_type_short(light)
            prompt_text = f"  [{light.id}] {light.name} ({light_type})"

            new_name = Prompt.ask(prompt_text, default=light.name, console=console)

            if new_name.lower() == "q":
                console.print("\n[dim]Finishing interactive rename...[/dim]")
                return operations

            if new_name and new_name != light.name:
                operations.append(
                    RenameOperation(
                        device_type="light",
                        device_id=light.id,
                        old_name=light.name,
                        new_name=new_name[:32],  # Hue limit
                    )
                )

    return operations


async def rename_single(
    conn: BridgeConnection,
    device_type: str,
    device_id: str,
    new_name: str,
    console: Optional[Console] = None,
) -> bool:
    """Rename a single device."""
    if console is None:
        console = Console()

    try:
        if device_type == "light":
            result = await conn.rename_light(device_id, new_name[:32])
        elif device_type == "room":
            result = await conn.rename_group(device_id, new_name[:32])
        elif device_type == "sensor":
            result = await conn.rename_sensor(device_id, new_name[:32])
        else:
            console.print(f"[red]Unknown device type: {device_type}[/red]")
            return False

        # Check for errors in response
        if isinstance(result, list):
            for item in result:
                if "error" in item:
                    console.print(f"[red]Error: {item['error'].get('description')}[/red]")
                    return False

        console.print(f"[green]Renamed {device_type} {device_id} to '{new_name}'[/green]")
        return True
    except Exception as e:
        console.print(f"[red]Error renaming {device_type} {device_id}: {e}[/red]")
        return False


def suggest_pattern_from_lights(lights: List[Light]) -> str:
    """Analyze current light names and suggest a pattern."""
    # Look for common patterns in existing names
    patterns_found = []

    for light in lights:
        if light.room_name and light.room_name in light.name:
            patterns_found.append("room_prefix")

        # Check for numbered suffixes
        if re.search(r"\d+$", light.name):
            patterns_found.append("numbered")

        # Check for type in name
        light_type = get_light_type_short(light)
        if light_type.lower() in light.name.lower():
            patterns_found.append("type_in_name")

    # Default pattern
    return "{room} - {type} {n}"
