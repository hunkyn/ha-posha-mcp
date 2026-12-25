"""Diagnostics support for the Posha MCP Client integration."""

from dataclasses import asdict
import datetime as dt
from typing import TYPE_CHECKING, Any

import probatio

from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant

from .coordinator import ModelContextProtocolConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ModelContextProtocolConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    runtime = entry.runtime_data
    coordinator = runtime.tools
    status = runtime.status.data
    server_info = coordinator.server_info
    if TYPE_CHECKING:
        assert server_info is not None
    return {
        "authentication": (
            "auth_implementation" in entry.data or CONF_API_TOKEN in entry.data
        ),
        "server": server_info.model_dump(mode="json", by_alias=True, exclude_none=True),
        "tools": [
            {
                "name": tool.name,
                "title": tool.title,
                "description": tool.description,
                "annotations": asdict(tool.annotations),
                "input_schema": probatio.to_openapi(tool.parameters),
            }
            for tool in coordinator.data
        ],
        "current_cook": {
            "state": status.state if status else None,
            "recipe": status.recipe if status else None,
            "step": status.step if status else None,
            "message": status.message if status else None,
            "minutes_remaining": status.minutes_remaining if status else None,
            "expected_finish": (
                status.expected_finish.isoformat()
                if status and isinstance(status.expected_finish, dt.datetime)
                else None
            ),
            "expected_finish_text": status.expected_finish_text if status else None,
            "last_cook": status.last_cook if status else None,
            "raw": status.raw if status else None,
        },
    }
