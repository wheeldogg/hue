"""CLI entry point for Hue Manager."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.prompt import Confirm

from . import __version__
from .bridge import (
    AuthenticationError,
    BridgeConnection,
    authenticate,
    discover_bridges,
    get_bridge_info,
    load_credentials,
    save_credentials,
    test_connection,
)

app = typer.Typer(
    name="hue",
    help="CLI tool for managing Philips Hue lights with bulk rename and organization features.",
    no_args_is_help=True,
)
console = Console()


def run_async(coro):
    """Run an async coroutine synchronously."""
    return asyncio.run(coro)


@app.callback()
def callback():
    """Hue Manager - Philips Hue light management tool."""
    pass


@app.command()
def version():
    """Show version information."""
    console.print(f"Hue Manager v{__version__}")


@app.command()
def discover():
    """Find Hue bridges on the local network."""

    async def _discover():
        console.print("[bold]Discovering Hue bridges...[/bold]\n")
        bridges = await discover_bridges()

        if not bridges:
            console.print("[yellow]No bridges found on the network.[/yellow]")
            console.print("\nTroubleshooting tips:")
            console.print("  1. Make sure your bridge is powered on and connected")
            console.print("  2. Ensure you're on the same network as the bridge")
            console.print("  3. Try accessing https://discovery.meethue.com in a browser")
            return

        console.print(f"[green]Found {len(bridges)} bridge(s):[/green]\n")
        for bridge in bridges:
            bridge_id = bridge.get("id", "unknown")
            ip = bridge.get("internalipaddress", "unknown")
            console.print(f"  Bridge ID: [cyan]{bridge_id}[/cyan]")
            console.print(f"  IP Address: [green]{ip}[/green]")
            console.print()

        if len(bridges) == 1:
            console.print(
                f"[dim]Run 'hue auth --bridge-ip {bridges[0]['internalipaddress']}' "
                "to authenticate.[/dim]"
            )

    run_async(_discover())


@app.command()
def auth(
    bridge_ip: Annotated[
        Optional[str],
        typer.Option("--bridge-ip", "-b", help="Bridge IP address (auto-discovers if not provided)"),
    ] = None,
    timeout: Annotated[
        int,
        typer.Option("--timeout", "-t", help="Timeout in seconds to wait for button press"),
    ] = 30,
):
    """Authenticate with a Hue bridge. Press the bridge button when prompted."""

    async def _auth():
        # Auto-discover if no IP provided
        if not bridge_ip:
            console.print("[bold]Discovering bridges...[/bold]")
            bridges = await discover_bridges()
            if not bridges:
                console.print("[red]No bridges found. Please specify --bridge-ip manually.[/red]")
                raise typer.Exit(1)
            ip = bridges[0]["internalipaddress"]
            console.print(f"[green]Found bridge at {ip}[/green]\n")
        else:
            ip = bridge_ip

        console.print(f"[bold yellow]Press the button on your Hue bridge now![/bold yellow]")
        console.print(f"[dim]Waiting up to {timeout} seconds...[/dim]\n")

        try:
            username, client_key = await authenticate(ip, timeout=timeout)
            save_credentials(ip, username, client_key)

            console.print("[green]✓ Authentication successful![/green]")
            console.print(f"[dim]Credentials saved to ~/.hue_bridge_config[/dim]")

            # Show bridge info
            info = await get_bridge_info(ip, username)
            console.print(f"\nBridge: [cyan]{info.get('name', 'Unknown')}[/cyan]")
            console.print(f"Model: {info.get('modelid', 'Unknown')}")
            console.print(f"API Version: {info.get('apiversion', 'Unknown')}")

        except AuthenticationError as e:
            console.print(f"[red]Authentication failed: {e}[/red]")
            raise typer.Exit(1)

    run_async(_auth())


@app.command()
def status():
    """Show connection status and bridge info."""

    async def _status():
        creds = load_credentials()
        if not creds:
            console.print("[yellow]Not authenticated. Run 'hue auth' first.[/yellow]")
            raise typer.Exit(1)

        bridge_ip = creds["bridge_ip"]
        username = creds["username"]

        console.print(f"[dim]Stored bridge IP: {bridge_ip}[/dim]")

        if await test_connection(bridge_ip, username):
            console.print("[green]✓ Connection OK[/green]\n")
            info = await get_bridge_info(bridge_ip, username)
            console.print(f"Bridge Name: [cyan]{info.get('name', 'Unknown')}[/cyan]")
            console.print(f"Model: {info.get('modelid', 'Unknown')}")
            console.print(f"Software: {info.get('swversion', 'Unknown')}")
            console.print(f"API Version: {info.get('apiversion', 'Unknown')}")
            console.print(f"Zigbee Channel: {info.get('zigbeechannel', 'Unknown')}")
        else:
            console.print("[red]✗ Connection failed[/red]")
            console.print("[dim]Try running 'hue auth' to re-authenticate.[/dim]")
            raise typer.Exit(1)

    run_async(_status())


@app.command()
def lights(
    room: Annotated[
        Optional[str],
        typer.Option("--room", "-r", help="Filter by room name"),
    ] = None,
):
    """List all lights with their status."""
    from .lights import display_lights_table, get_all_lights

    async def _lights():
        try:
            conn = BridgeConnection.from_config()
        except AuthenticationError as e:
            console.print(f"[red]{e}[/red]")
            raise typer.Exit(1)

        async with conn:
            all_lights = await get_all_lights(conn)

            if room:
                all_lights = [
                    light
                    for light in all_lights
                    if light.room_name and room.lower() in light.room_name.lower()
                ]
                if not all_lights:
                    console.print(f"[yellow]No lights found in room matching '{room}'[/yellow]")
                    return

            display_lights_table(all_lights, console)

    run_async(_lights())


@app.command()
def rooms(
    tree: Annotated[
        bool,
        typer.Option("--tree", "-t", help="Display as tree with lights"),
    ] = False,
):
    """List all rooms and zones."""
    from .rooms import display_rooms_table, display_rooms_tree, get_all_rooms

    async def _rooms():
        try:
            conn = BridgeConnection.from_config()
        except AuthenticationError as e:
            console.print(f"[red]{e}[/red]")
            raise typer.Exit(1)

        async with conn:
            all_rooms = await get_all_rooms(conn)

            if tree:
                lights_data = await conn.get_all_lights()
                display_rooms_tree(all_rooms, lights_data, console)
            else:
                display_rooms_table(all_rooms, console)

    run_async(_rooms())


@app.command()
def switches(
    all: Annotated[
        bool,
        typer.Option("--all", "-a", help="Include virtual/software sensors"),
    ] = False,
):
    """List all switches and sensors."""
    from .sensors import display_sensors_table, get_all_sensors

    async def _switches():
        try:
            conn = BridgeConnection.from_config()
        except AuthenticationError as e:
            console.print(f"[red]{e}[/red]")
            raise typer.Exit(1)

        async with conn:
            sensors = await get_all_sensors(conn)
            display_sensors_table(sensors, show_virtual=all, console=console)

    run_async(_switches())


@app.command()
def devices():
    """Show summary of all devices and bridge limits."""
    from .devices import display_device_summary, get_device_summary

    async def _devices():
        try:
            conn = BridgeConnection.from_config()
        except AuthenticationError as e:
            console.print(f"[red]{e}[/red]")
            raise typer.Exit(1)

        async with conn:
            summary = await get_device_summary(conn)
            display_device_summary(summary, console)

    run_async(_devices())


@app.command()
def rename(
    interactive: Annotated[
        bool,
        typer.Option("--interactive", "-i", help="Interactive rename mode"),
    ] = False,
    pattern: Annotated[
        Optional[str],
        typer.Option("--pattern", "-p", help="Naming pattern (e.g., '{room} - {type} {n}')"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Preview changes without applying"),
    ] = False,
    light_id: Annotated[
        Optional[str],
        typer.Option("--light", "-l", help="Rename a specific light by ID"),
    ] = None,
    room_id: Annotated[
        Optional[str],
        typer.Option("--room", "-r", help="Rename a specific room/zone by ID"),
    ] = None,
    sensor_id: Annotated[
        Optional[str],
        typer.Option("--sensor", "-s", help="Rename a specific sensor by ID"),
    ] = None,
    name: Annotated[
        Optional[str],
        typer.Option("--name", help="New name (when renaming single device)"),
    ] = None,
):
    """Rename lights, rooms, or sensors using patterns or interactively.

    Pattern variables (for lights):
      {room}  - Room name
      {type}  - Light type (Color, Strip, Ambiance, etc.)
      {n}     - Sequential number (1, 2, 3...)
      {N}     - Zero-padded number (01, 02, 03...)

    Examples:
      hue rename --pattern "{room} - {type} {n}"
      hue rename --dry-run --pattern "{room} {type} {N}"
      hue rename --interactive
      hue rename --light 5 --name "Kitchen Ceiling"
      hue rename --room 2 --name "Living Room"
      hue rename --sensor 10 --name "Kitchen Motion"
    """
    from .lights import get_all_lights
    from .rename import (
        apply_renames,
        display_rename_preview,
        generate_pattern_renames,
        interactive_rename,
        rename_single,
    )

    async def _rename():
        try:
            conn = BridgeConnection.from_config()
        except AuthenticationError as e:
            console.print(f"[red]{e}[/red]")
            raise typer.Exit(1)

        async with conn:
            # Single device rename
            if light_id and name:
                await rename_single(conn, "light", light_id, name, console)
                return
            if room_id and name:
                await rename_single(conn, "room", room_id, name, console)
                return
            if sensor_id and name:
                await rename_single(conn, "sensor", sensor_id, name, console)
                return

            # Check for missing --name
            if light_id and not name:
                console.print("[red]--name is required when using --light[/red]")
                raise typer.Exit(1)
            if room_id and not name:
                console.print("[red]--name is required when using --room[/red]")
                raise typer.Exit(1)
            if sensor_id and not name:
                console.print("[red]--name is required when using --sensor[/red]")
                raise typer.Exit(1)

            # Interactive mode
            if interactive:
                operations = await interactive_rename(conn, console)
                if operations:
                    display_rename_preview(operations, console)
                    if not dry_run and Confirm.ask("\nApply these changes?", console=console):
                        success, errors = await apply_renames(conn, operations, console)
                        console.print(f"\n[green]Renamed {success} devices[/green]")
                        if errors:
                            console.print(f"[red]{errors} errors[/red]")
                return

            # Pattern-based rename
            if not pattern:
                pattern_to_use = "{room} - {type} {n}"
                console.print(f"[dim]Using default pattern: {pattern_to_use}[/dim]\n")
            else:
                pattern_to_use = pattern

            lights = await get_all_lights(conn)
            operations = generate_pattern_renames(lights, pattern_to_use)
            display_rename_preview(operations, console)

            if dry_run:
                console.print("\n[yellow]Dry run - no changes made.[/yellow]")
                return

            changed = [op for op in operations if op.changed]
            if changed and Confirm.ask("\nApply these changes?", console=console):
                success, errors = await apply_renames(conn, operations, console)
                console.print(f"\n[green]Successfully renamed {success} lights[/green]")
                if errors:
                    console.print(f"[red]{errors} errors occurred[/red]")

    run_async(_rename())


@app.command("export")
def export_config(
    output: Annotated[
        Path,
        typer.Argument(help="Output file path"),
    ] = Path("hue_config.json"),
    format: Annotated[
        str,
        typer.Option("--format", "-f", help="Export format: json, csv (lights only)"),
    ] = "json",
):
    """Export bridge configuration to a file."""
    from .export import export_config as do_export
    from .export import export_lights_csv

    async def _export():
        try:
            conn = BridgeConnection.from_config()
        except AuthenticationError as e:
            console.print(f"[red]{e}[/red]")
            raise typer.Exit(1)

        async with conn:
            if format == "csv":
                if not str(output).endswith(".csv"):
                    output_path = Path(str(output).rsplit(".", 1)[0] + ".csv")
                else:
                    output_path = output
                await export_lights_csv(conn, output_path, console)
            else:
                await do_export(conn, output, console)

    run_async(_export())


def main():
    """Entry point for the CLI."""
    app()


if __name__ == "__main__":
    main()
