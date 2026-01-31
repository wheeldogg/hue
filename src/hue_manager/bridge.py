"""Bridge discovery and authentication for Philips Hue."""

from __future__ import annotations

import asyncio
import json
import ssl
from pathlib import Path
from typing import Optional

import httpx

CONFIG_PATH = Path.home() / ".hue_bridge_config"
DISCOVERY_URL = "https://discovery.meethue.com"
APP_NAME = "hue_manager"


def get_config_path() -> Path:
    """Get the path to the bridge config file."""
    return CONFIG_PATH


def load_credentials() -> Optional[dict]:
    """Load stored bridge credentials from config file."""
    if not CONFIG_PATH.exists():
        return None
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


def save_credentials(bridge_ip: str, username: str, client_key: Optional[str] = None) -> None:
    """Save bridge credentials to config file."""
    config = {
        "bridge_ip": bridge_ip,
        "username": username,
    }
    if client_key:
        config["client_key"] = client_key
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)
    CONFIG_PATH.chmod(0o600)


async def discover_bridges() -> list[dict]:
    """Discover Hue bridges on the network using the Philips discovery service."""
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(DISCOVERY_URL, timeout=10.0)
            response.raise_for_status()
            bridges = response.json()
            return bridges
        except httpx.HTTPError as e:
            raise ConnectionError(f"Failed to discover bridges: {e}") from e


async def discover_bridge_mdns() -> list[dict]:
    """Fallback: discover bridges using mDNS/SSDP-like local discovery."""
    # Try common local addresses and the discovery endpoint
    common_ips = ["192.168.1.1", "192.168.0.1", "10.0.0.1"]
    found = []

    async with httpx.AsyncClient(verify=False, timeout=2.0) as client:
        for base in ["192.168.1", "192.168.0", "10.0.0"]:
            # Try common bridge IPs
            for suffix in [2, 3, 4, 5, 100, 200]:
                ip = f"{base}.{suffix}"
                try:
                    response = await client.get(f"http://{ip}/api/0/config")
                    if response.status_code == 200:
                        data = response.json()
                        if "bridgeid" in data:
                            found.append({"id": data["bridgeid"], "internalipaddress": ip})
                except httpx.HTTPError:
                    continue

    return found


async def authenticate(bridge_ip: str, timeout: int = 30) -> tuple:
    """
    Authenticate with the Hue bridge.

    User must press the bridge button within the timeout period.
    Returns (username, client_key) on success.
    """
    # Hue v2 API uses HTTPS with self-signed cert
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE

    url = f"https://{bridge_ip}/api"
    payload = {"devicetype": f"{APP_NAME}#python", "generateclientkey": True}

    async with httpx.AsyncClient(verify=False) as client:
        # Poll for authentication
        elapsed = 0
        interval = 2

        while elapsed < timeout:
            try:
                response = await client.post(url, json=payload, timeout=5.0)
                result = response.json()

                if isinstance(result, list) and len(result) > 0:
                    item = result[0]
                    if "success" in item:
                        username = item["success"]["username"]
                        client_key = item["success"].get("clientkey")
                        return username, client_key
                    elif "error" in item:
                        error = item["error"]
                        if error.get("type") == 101:
                            # Link button not pressed, keep waiting
                            await asyncio.sleep(interval)
                            elapsed += interval
                            continue
                        else:
                            raise AuthenticationError(f"Bridge error: {error.get('description')}")
            except httpx.HTTPError as e:
                raise ConnectionError(f"Failed to connect to bridge: {e}") from e

        raise AuthenticationError("Timeout waiting for bridge button press")


async def get_bridge_info(bridge_ip: str, username: str) -> dict:
    """Get basic bridge information."""
    url = f"https://{bridge_ip}/api/{username}/config"

    async with httpx.AsyncClient(verify=False) as client:
        response = await client.get(url, timeout=10.0)
        response.raise_for_status()
        return response.json()


async def test_connection(bridge_ip: str, username: str) -> bool:
    """Test if the stored credentials are still valid."""
    try:
        info = await get_bridge_info(bridge_ip, username)
        return "whitelist" in info or "name" in info
    except Exception:
        return False


class AuthenticationError(Exception):
    """Raised when bridge authentication fails."""

    pass


class BridgeConnection:
    """Manages connection to a Hue bridge."""

    def __init__(self, bridge_ip: str, username: str, client_key: Optional[str] = None):
        self.bridge_ip = bridge_ip
        self.username = username
        self.client_key = client_key
        self._client: Optional[httpx.AsyncClient] = None

    @classmethod
    def from_config(cls) -> "BridgeConnection":
        """Create a connection from stored config."""
        config = load_credentials()
        if not config:
            raise AuthenticationError(
                "No stored credentials. Run 'hue auth' first to authenticate with your bridge."
            )
        return cls(
            bridge_ip=config["bridge_ip"],
            username=config["username"],
            client_key=config.get("client_key"),
        )

    @property
    def api_url(self) -> str:
        """Base URL for API v1 requests."""
        return f"https://{self.bridge_ip}/api/{self.username}"

    @property
    def clip_url(self) -> str:
        """Base URL for CLIP v2 API requests."""
        return f"https://{self.bridge_ip}/clip/v2"

    async def __aenter__(self) -> "BridgeConnection":
        self._client = httpx.AsyncClient(
            verify=False,
            headers={"hue-application-key": self.username},
            timeout=30.0,
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def get(self, endpoint: str, api_version: int = 1) -> dict:
        """Make a GET request to the bridge."""
        if not self._client:
            raise RuntimeError("Connection not initialized. Use 'async with' context.")

        if api_version == 1:
            url = f"{self.api_url}/{endpoint}"
        else:
            url = f"{self.clip_url}/{endpoint}"

        response = await self._client.get(url)
        response.raise_for_status()
        return response.json()

    async def put(self, endpoint: str, data: dict, api_version: int = 1) -> dict:
        """Make a PUT request to the bridge."""
        if not self._client:
            raise RuntimeError("Connection not initialized. Use 'async with' context.")

        if api_version == 1:
            url = f"{self.api_url}/{endpoint}"
        else:
            url = f"{self.clip_url}/{endpoint}"

        response = await self._client.put(url, json=data)
        response.raise_for_status()
        return response.json()

    async def get_all_lights(self) -> dict:
        """Get all lights using API v1."""
        return await self.get("lights")

    async def get_all_groups(self) -> dict:
        """Get all groups (rooms/zones) using API v1."""
        return await self.get("groups")

    async def get_all_sensors(self) -> dict:
        """Get all sensors using API v1."""
        return await self.get("sensors")

    async def get_config(self) -> dict:
        """Get bridge configuration."""
        return await self.get("config")

    async def get_full_state(self) -> dict:
        """Get full bridge state (all resources)."""
        return await self.get("")

    async def rename_light(self, light_id: str, name: str) -> dict:
        """Rename a light."""
        return await self.put(f"lights/{light_id}", {"name": name})

    async def rename_group(self, group_id: str, name: str) -> dict:
        """Rename a group (room/zone)."""
        return await self.put(f"groups/{group_id}", {"name": name})

    async def rename_sensor(self, sensor_id: str, name: str) -> dict:
        """Rename a sensor."""
        return await self.put(f"sensors/{sensor_id}", {"name": name})
