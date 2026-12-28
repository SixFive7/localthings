"""This fork's washer: quick reads while the board claims to push, and a
settle window that ends when the board acknowledges the write."""

import asyncio
import time
from unittest.mock import AsyncMock, Mock

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.localthings.coordinator import LocalThingsCoordinator
from custom_components.localthings.observe import MODE_OBSERVE
from custom_components.localthings.registry.by_type import washer
from custom_components.localthings.registry.discovery import discover
from tests.conftest import _load_device
from tests.localthings.test_soundbar import ENTRY_DATA

COURSE = "/course/vs/0"
REMOTE = "/remotectrl/0"
POWER = "/power/0"
STATE = "/operational/state/vs/0"
SETTINGS = "/washer/vs/0"
OPTIONS = "x.com.samsung.da.options"


def _course(code):
    return {OPTIONS: [f"Course_{code}", "BubbleSoak_Off", "SoftenerLevel2Ctrl_1"]}


@pytest.fixture
def coordinator(hass, monkeypatch):
    coordinator = LocalThingsCoordinator(
        hass, MockConfigEntry(domain="localthings", data=ENTRY_DATA)
    )
    monkeypatch.setattr(coordinator, "async_request_refresh", AsyncMock())
    coordinator._session = Mock(write=Mock(return_value=(0x44, None)))
    coordinator._use_quick_reads(washer.REGISTRY)
    coordinator._observe.apply(COURSE, _course("1C"), source="poll")
    return coordinator


@pytest.fixture
def cycle():
    registry = washer.REGISTRY
    bound = discover(
        _load_device("washer_dryer_combo"), registry.capabilities, registry.pattern_capabilities
    )
    return next(b for b in bound if b.desc.key == "cycle")


def _shown(coordinator):
    return coordinator._cache.get(COURSE)[OPTIONS][0]


@pytest.mark.parametrize("source", ["observe", "poll"])
@pytest.mark.parametrize("code", ["1C", "1B"])
async def test_the_dial_shows_at_once(coordinator, cycle, source, code) -> None:
    """Also back on the course the write replaced."""
    await coordinator.async_send_command(cycle, "36")
    assert _shown(coordinator) == "Course_36"

    assert coordinator._observe.apply(
        COURSE, _course(code), source=source, read_since=time.monotonic()
    )
    assert _shown(coordinator) == f"Course_{code}"


async def test_a_read_from_before_the_write_is_dropped(coordinator, cycle) -> None:
    before = time.monotonic()
    await coordinator.async_send_command(cycle, "36")
    assert not coordinator._observe.apply(COURSE, _course("1C"), source="poll", read_since=before)
    assert _shown(coordinator) == "Course_36"


async def test_a_second_write_in_flight_keeps_its_window(coordinator) -> None:
    observe = coordinator._observe
    first = observe.mark_write_pending(COURSE, settle_s=43.0)
    second = observe.mark_write_pending(COURSE, settle_s=43.5)
    observe.write_acknowledged(COURSE, first, release=True)
    assert not observe.apply(COURSE, _course("1B"), source="observe")
    observe.write_acknowledged(COURSE, second, release=True)
    assert observe.apply(COURSE, _course("1B"), source="observe")


async def _rounds(coordinator, monkeypatch, seconds):
    read = []

    async def batch(hrefs, limits, *, apply=True):
        read.extend(hrefs)
        assert limits == {"timeout": 3.0}
        return {}, 0.0

    monkeypatch.setattr(coordinator, "_async_subpoll_batch", batch)
    monkeypatch.setattr(coordinator, "_SUBPOLL_STEP_S", 3.0)
    coordinator._hot_hrefs = [STATE]
    coordinator._warm_hrefs = [COURSE, POWER, REMOTE, SETTINGS]
    task = asyncio.create_task(coordinator._run_subpolls())
    await asyncio.sleep(seconds)
    task.cancel()
    return read


async def test_quick_reads_go_on_while_the_board_claims_to_push(coordinator, monkeypatch) -> None:
    coordinator._observe.mode = MODE_OBSERVE
    coordinator._quick_poll_s = 0.1
    read = await _rounds(coordinator, monkeypatch, 0.45)
    assert read[:12] == [
        *(REMOTE, COURSE, STATE),
        *(REMOTE, COURSE, SETTINGS),
        *(REMOTE, COURSE, STATE),
        *(REMOTE, COURSE, POWER),
    ]


async def test_an_appliance_that_is_off_is_read_less(coordinator, monkeypatch) -> None:
    coordinator._observe.apply(POWER, {"value": False}, source="poll")
    read = await _rounds(coordinator, monkeypatch, 0.45)
    assert read == [REMOTE, COURSE, POWER]


async def test_only_hrefs_the_board_has(coordinator, monkeypatch) -> None:
    coordinator._quick_poll_s = 0.1
    monkeypatch.setattr(coordinator, "_quick_hrefs", ("/not/there", REMOTE))
    read = await _rounds(coordinator, monkeypatch, 0.05)
    assert read == [REMOTE, STATE]
