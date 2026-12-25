"""Live cooking status for the Posha MCP Client integration."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import datetime as dt
import json
import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import TIMEOUT, TokenManager, mcp_client

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL = dt.timedelta(seconds=60)
CURRENT_COOK_TOOL = "get_current_cook"


@dataclass
class PoshaCookStatus:
    """Snapshot of what the Posha is doing right now."""

    state: str = "unknown"
    recipe: str | None = None
    step: str | None = None
    message: str | None = None
    minutes_remaining: float | None = None
    expected_finish: dt.datetime | None = None
    expected_finish_text: str | None = None
    last_cook: str | None = None
    raw: str | None = None


async def async_fetch_current_cook(
    hass: HomeAssistant, url: str, token_manager: TokenManager | None
) -> str:
    """Call the Posha get_current_cook tool and return its text."""
    async with asyncio.timeout(TIMEOUT):
        async with mcp_client(hass, url, token_manager) as (session, _):
            result = await session.call_tool(CURRENT_COOK_TOOL, {})

    parts: list[str] = []
    for item in result.content:
        text = getattr(item, "text", None)
        if text:
            parts.append(text)
    raw = "\n".join(parts).strip()
    if getattr(result, "is_error", False):
        raise HomeAssistantError(f"Posha tool error: {raw[:200]}")
    return raw


class PoshaStatusCoordinator(DataUpdateCoordinator[PoshaCookStatus]):
    """Poll the Posha for the current cooking status."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        token_manager: TokenManager | None = None,
    ) -> None:
        """Initialize the status coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_status",
            config_entry=entry,
            update_interval=UPDATE_INTERVAL,
        )
        self.entry = entry
        self.token_manager = token_manager

    async def _async_update_data(self) -> PoshaCookStatus:
        """Fetch the current cooking status from the Posha MCP server."""
        try:
            raw = await async_fetch_current_cook(
                self.hass, self.entry.data[CONF_URL], self.token_manager
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Could not read Posha cooking status: %s", err)
            raise UpdateFailed(f"Could not read Posha cooking status: {err}") from err
        _LOGGER.debug("Posha current cook: %s", raw)
        return parse_current_cook(raw)


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

def _norm_key(value: str) -> str:
    """Normalize a label or key for matching."""
    return re.sub(r"[^a-z0-9]+", "", value.lower())


_FIELD_LABELS: dict[str, tuple[str, ...]] = {
    "state": ("state", "status", "current state", "cooking state"),
    "recipe": ("recipe", "recipe name", "recipe title", "dish", "cooking"),
    "step": ("step", "current step", "step title", "step name"),
    "message": ("message", "step message", "status message", "detail"),
    "minutes": (
        "minutes remaining",
        "minutes left",
        "minutes remaining:",
        "remaining minutes",
        "time remaining",
        "remaining time",
        "remaining",
        "minutes",
    ),
    "finish": (
        "expected finish",
        "expected finish time",
        "expected finish time:",
        "finish time",
        "expected to finish",
        "expected completion",
        "completion time",
        "finishes",
        "finishes at",
        "done by",
        "eta",
    ),
    "last_cook": (
        "last cook",
        "last finished cook",
        "last finished",
        "last cooking",
        "previous cook",
    ),
}

_NORMALIZED_LABELS: dict[str, str] = {}
for _field, _labels in _FIELD_LABELS.items():
    for _label in _labels:
        _NORMALIZED_LABELS[_norm_key(_label)] = _field


def _clean_value(value: Any) -> str | None:
    """Turn a JSON value into a short text."""
    if value is None or isinstance(value, (dict, list)):
        return None
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value).strip()
    return text or None


def _flatten_json(node: Any, prefix: str = "") -> dict[str, Any]:
    """Flatten nested JSON into normalized dotted keys to scalar values."""
    flat: dict[str, Any] = {}
    if isinstance(node, dict):
        for key, value in node.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(value, (dict, list)):
                flat.update(_flatten_json(value, name))
            else:
                flat[_norm_key(name)] = value
    elif isinstance(node, list):
        for item in node:
            flat.update(_flatten_json(item, prefix))
    return flat


def _extract_fields(data: Any) -> dict[str, str]:
    """Map flattened JSON keys to our fields."""
    flat = _flatten_json(data)
    found: dict[str, str] = {}
    for key, value in flat.items():
        cleaned = _clean_value(value)
        if cleaned is None:
            continue
        if field := _NORMALIZED_LABELS.get(key):
            found.setdefault(field, cleaned)
            continue
        if key.startswith(("lastcook", "lastfinished", "lastcooking")):
            found.setdefault("last_cook", cleaned)
            continue
        # Try the last part or last two parts of a dotted key, e.g.
        # recipe.name -> recipename, currentStep.title -> steptitle
        if "." in key:
            parts = key.rsplit(".", 2)
            for candidate in (_norm_key(parts[-1]), _norm_key("".join(parts[-2:]))):
                if field := _NORMALIZED_LABELS.get(candidate):
                    found.setdefault(field, cleaned)
                    break
            else:
                last = parts[-1]
                if last in ("title", "name", "text", "label"):
                    if "step" in key:
                        found.setdefault("step", cleaned)
                    elif "recipe" in key or "dish" in key:
                        found.setdefault("recipe", cleaned)
                    elif "message" in key:
                        found.setdefault("message", cleaned)
    return found


def _extract_text_fields(text: str) -> dict[str, str]:
    """Read 'Label: value' lines from plain text or markdown."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        # Drop markdown bullets, headings and emphasis
        stripped = re.sub(r"^[#>*\-\u2022]+\s*", "", stripped)
        stripped = stripped.replace("**", "").replace("__", "").replace("`", "")
        match = re.match(r"^([A-Za-z][A-Za-z /_-]{1,40}?)\s*[:\-\u2013]\s*(.+)$", stripped)
        if not match:
            continue
        label, value = match.group(1), match.group(2).strip()
        field = _NORMALIZED_LABELS.get(_norm_key(label))
        if field and value:
            found.setdefault(field, value)
    return found


def _parse_state(value: str | None, text: str) -> str:
    """Return cooking, paused, idle or unknown."""
    if value:
        low = value.lower()
        if "pause" in low:
            return "paused"
        if "cook" in low and "not" not in low:
            return "cooking"
        if any(word in low for word in ("none", "idle", "nothing")):
            return "idle"
        if any(word in low for word in ("complete", "finished", "done", "ended")):
            return "idle"

    low = text.lower()
    for phrase in (
        "not cooking",
        "isn't cooking",
        "is not cooking",
        "nothing is cooking",
        "no active cook",
        "no cook in progress",
    ):
        low = low.replace(phrase, " idle ")
    if re.search(r"\bpaused\b|\bpause\b", low):
        return "paused"
    if re.search(r"\bcooking\b|\bin progress\b|\brunning\b", low):
        return "cooking"
    if re.search(r"\bidle\b|\bnone\b|\bnothing\b|\bfinished\b|\bcompleted\b", low):
        return "idle"
    return "unknown"


def _parse_minutes(value: str | None, text: str) -> float | None:
    """Read a number of minutes from a value or the whole text."""
    if value:
        if match := re.search(r"\d+(?:\.\d+)?", value):
            return float(match.group(0))
    if match := re.search(
        r"(\d+(?:\.\d+)?)\s*(?:min|mins|minute|minutes)\s*(?:remaining|left)",
        text,
        re.IGNORECASE,
    ):
        return float(match.group(1))
    if match := re.search(
        r"(?:minutes remaining|minutes left|time remaining|remaining)\D{0,10}(\d+(?:\.\d+)?)",
        text,
        re.IGNORECASE,
    ):
        return float(match.group(1))
    return None


def _parse_finish(value: str | None, text: str) -> tuple[dt.datetime | None, str | None]:
    """Read an expected finish time as a datetime and as text."""
    candidates = [value] if value else []
    candidates += re.findall(
        r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?",
        text,
    )
    for candidate in candidates:
        if not candidate:
            continue
        parsed = dt_util.parse_datetime(candidate.strip())
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
            return parsed, value
    # Time-only value, e.g. "6:45 PM" or "18:45"
    time_candidates = [value] if value else []
    time_candidates += re.findall(
        r"\b\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?\b", text
    )
    for candidate in time_candidates:
        if not candidate:
            continue
        match = re.search(r"(\d{1,2}):(\d{2})\s*(AM|PM|am|pm)?", candidate)
        if not match:
            continue
        hour, minute = int(match.group(1)), int(match.group(2))
        suffix = (match.group(3) or "").upper()
        if suffix:
            if suffix == "AM" and hour == 12:
                hour = 0
            elif suffix == "PM" and hour != 12:
                hour += 12
        if hour > 23 or minute > 59:
            continue
        now = dt_util.now()
        finish = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if finish < now - dt.timedelta(minutes=30):
            finish += dt.timedelta(days=1)
        return finish, value
    return None, value


def parse_current_cook(raw: str) -> PoshaCookStatus:
    """Turn the get_current_cook output into a PoshaCookStatus."""
    text = (raw or "").strip()
    status = PoshaCookStatus(raw=text)
    if not text:
        return status

    fields: dict[str, str] = {}
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        data = None
    if data is not None:
        fields.update(_extract_fields(data))
    fields.update(_extract_text_fields(text))

    status.state = _parse_state(fields.get("state"), text)
    status.recipe = fields.get("recipe")
    status.step = fields.get("step")
    status.message = fields.get("message")
    status.minutes_remaining = _parse_minutes(fields.get("minutes"), text)
    finish, finish_text = _parse_finish(fields.get("finish"), text)
    status.expected_finish = finish
    status.expected_finish_text = finish_text
    status.last_cook = fields.get("last_cook")

    if status.state == "idle":
        status.recipe = None
        status.step = None
        status.message = None
        status.minutes_remaining = None
        status.expected_finish = None
    elif (
        status.state == "cooking"
        and status.expected_finish is None
        and status.minutes_remaining is not None
    ):
        status.expected_finish = dt_util.now() + dt.timedelta(
            minutes=status.minutes_remaining
        )
    return status
