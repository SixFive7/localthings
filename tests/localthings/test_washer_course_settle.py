"""A course chosen on the washer's own dial soon after a Home Assistant write
shows at once, instead of after the settle window (#1040)."""

from unittest.mock import AsyncMock, Mock

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.localthings.coordinator import LocalThingsCoordinator
from custom_components.localthings.registry.by_type import washer
from custom_components.localthings.registry.discovery import discover
from tests.conftest import _load_device
from tests.localthings.test_soundbar import ENTRY_DATA

COURSE = "/course/vs/0"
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
    coordinator._observe.apply(COURSE, _course("1C"), source="poll")
    return coordinator


@pytest.fixture
def entities():
    registry = washer.REGISTRY
    bound = discover(
        _load_device("washer_dryer_combo"), registry.capabilities, registry.pattern_capabilities
    )
    return {b.desc.key: b for b in bound}


def _shown(coordinator):
    return coordinator._cache.get(COURSE)[OPTIONS][0]


@pytest.mark.parametrize("source", ["observe", "sweep"])
async def test_a_third_course_is_the_dials(coordinator, entities, source) -> None:
    await coordinator.async_send_command(entities["cycle"], "36")
    assert _shown(coordinator) == "Course_36"

    assert coordinator._observe.apply(COURSE, _course("1B"), source=source)
    assert _shown(coordinator) == "Course_1B"
    # The window is over: going back to the old course on the dial shows too.
    assert coordinator._observe.apply(COURSE, _course("1C"), source=source)


@pytest.mark.parametrize("source", ["observe", "sweep"])
async def test_the_old_course_is_still_dropped(coordinator, entities, source) -> None:
    """The flicker the window exists for (#9, #60)."""
    await coordinator.async_send_command(entities["cycle"], "36")
    await coordinator.async_send_command(entities["cycle"], "25")

    for late in ("1C", "36"):
        assert not coordinator._observe.apply(COURSE, _course(late), source=source)
    assert _shown(coordinator) == "Course_25"


async def test_a_push_without_the_course_does_not_end_the_window(coordinator, entities) -> None:
    """A dial change can push a changed token alone (#579)."""
    await coordinator.async_send_command(entities["cycle"], "36")

    push = {OPTIONS: ["AvailableDelayTime_87"]}
    assert not coordinator._observe.apply(COURSE, push, source="observe")
    assert not coordinator._observe.apply(COURSE, _course("1C"), source="sweep")


async def test_another_setting_on_the_href_keeps_its_whole_window(coordinator, entities) -> None:
    await coordinator.async_send_command(entities["cycle"], "36")
    await coordinator.async_send_command(entities["bubble_soak"], "On")

    assert not coordinator._observe.apply(COURSE, _course("1B"), source="observe")
