# Hue Manager

CLI tool for managing Philips Hue lights with bulk rename and organization features.

## Installation

```bash
# Install with pip (from project directory)
pip install -e .

# Or with Poetry
poetry install
```

## Quick Start

```bash
# 1. Find your bridge
hue discover

# 2. Authenticate (press bridge button when prompted)
hue auth

# 3. List your lights
hue lights
```

## Commands

### Discovery & Authentication

```bash
hue discover              # Find bridges on the network
hue auth                  # Authenticate with bridge (press button)
hue auth --bridge-ip IP   # Authenticate with specific bridge
hue status                # Show connection status
```

### Listing Devices

```bash
hue lights                # List all lights
hue lights --room Kitchen # Filter by room
hue rooms                 # List rooms and zones
hue rooms --tree          # Show as tree with lights
hue switches              # List switches and sensors
hue switches --all        # Include virtual sensors
```

### Renaming

```bash
# Preview renames with pattern
hue rename --dry-run --pattern "{room} - {type} {n}"

# Apply pattern-based renames
hue rename --pattern "{room} - {type} {n}"

# Interactive rename mode
hue rename --interactive

# Rename single light
hue rename --light 5 --name "Kitchen Ceiling"
```

**Pattern variables:**
- `{room}` - Room name
- `{type}` - Light type (Color, Strip, Ambiance, etc.)
- `{n}` - Sequential number (1, 2, 3...)
- `{N}` - Zero-padded number (01, 02, 03...)

### Export

```bash
hue export config.json           # Export full configuration
hue export lights.csv --format csv  # Export lights as CSV
```

## Naming Convention

The default pattern `{room} - {type} {n}` produces names like:
- `Living Room - Color 1`
- `Kitchen - Strip 2`
- `Bedroom - Signe 1`

These names are:
- Human-readable
- Work well with voice assistants
- Consistent across your home

## Configuration

Credentials are stored in `~/.hue_bridge_config` with secure permissions (0600).

## Requirements

- Python 3.11+
- Philips Hue Bridge on the same network
