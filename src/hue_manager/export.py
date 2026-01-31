"""Export bridge configuration to JSON."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

from rich.console import Console

from .bridge import BridgeConnection


async def get_full_config(conn: BridgeConnection) -> dict:
    """Get the full bridge configuration."""
    state = await conn.get_full_state()

    # Add metadata
    config = {
        "metadata": {
            "exported_at": datetime.now().isoformat(),
            "bridge_ip": conn.bridge_ip,
        },
        "config": state.get("config", {}),
        "lights": state.get("lights", {}),
        "groups": state.get("groups", {}),
        "scenes": state.get("scenes", {}),
        "sensors": state.get("sensors", {}),
        "rules": state.get("rules", {}),
        "schedules": state.get("schedules", {}),
        "resourcelinks": state.get("resourcelinks", {}),
    }

    return config


async def export_config(
    conn: BridgeConnection,
    output_path: Union[Path, str],
    console: Optional[Console] = None,
) -> None:
    """Export the full bridge configuration to a JSON file."""
    if console is None:
        console = Console()

    output_path = Path(output_path)

    with console.status("[bold green]Fetching bridge configuration..."):
        config = await get_full_config(conn)

    # Redact sensitive information
    if "config" in config:
        config["config"].pop("whitelist", None)  # Remove API keys
        config["config"].pop("linkbutton", None)

    with open(output_path, "w") as f:
        json.dump(config, f, indent=2, sort_keys=True)

    file_size = output_path.stat().st_size / 1024  # KB
    console.print(f"[green]Configuration exported to {output_path} ({file_size:.1f} KB)[/green]")

    # Print summary
    console.print("\n[bold]Export Summary:[/bold]")
    console.print(f"  Lights:    {len(config.get('lights', {}))}")
    console.print(f"  Groups:    {len(config.get('groups', {}))}")
    console.print(f"  Scenes:    {len(config.get('scenes', {}))}")
    console.print(f"  Sensors:   {len(config.get('sensors', {}))}")
    console.print(f"  Rules:     {len(config.get('rules', {}))}")
    console.print(f"  Schedules: {len(config.get('schedules', {}))}")


async def export_lights_csv(
    conn: BridgeConnection,
    output_path: Union[Path, str],
    console: Optional[Console] = None,
) -> None:
    """Export lights to a CSV file for easy editing."""
    if console is None:
        console = Console()

    from .lights import get_all_lights, get_light_type_short

    output_path = Path(output_path)

    with console.status("[bold green]Fetching lights..."):
        lights = await get_all_lights(conn)

    lines = ["id,name,room,type,model,is_on,reachable"]
    for light in lights:
        light_type = get_light_type_short(light)
        room = light.room_name or ""
        lines.append(
            f'{light.id},"{light.name}","{room}","{light_type}","{light.model_id}",'
            f"{light.is_on},{light.reachable}"
        )

    with open(output_path, "w") as f:
        f.write("\n".join(lines))

    console.print(f"[green]Exported {len(lights)} lights to {output_path}[/green]")


async def export_rename_plan(
    conn: BridgeConnection,
    pattern: str,
    output_path: Union[Path, str],
    console: Optional[Console] = None,
) -> None:
    """Export a rename plan to JSON for review/editing before applying."""
    if console is None:
        console = Console()

    from .lights import get_all_lights
    from .rename import generate_pattern_renames

    output_path = Path(output_path)

    with console.status("[bold green]Generating rename plan..."):
        lights = await get_all_lights(conn)
        operations = generate_pattern_renames(lights, pattern)

    plan = {
        "metadata": {
            "generated_at": datetime.now().isoformat(),
            "pattern": pattern,
        },
        "renames": [
            {
                "device_type": op.device_type,
                "device_id": op.device_id,
                "old_name": op.old_name,
                "new_name": op.new_name,
                "changed": op.changed,
            }
            for op in operations
        ],
    }

    with open(output_path, "w") as f:
        json.dump(plan, f, indent=2)

    changed = sum(1 for op in operations if op.changed)
    console.print(f"[green]Rename plan exported to {output_path}[/green]")
    console.print(f"[dim]{changed} renames planned, {len(operations) - changed} unchanged[/dim]")
