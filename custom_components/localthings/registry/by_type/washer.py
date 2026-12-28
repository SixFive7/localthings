"""Washer device registry."""

from ..capabilities import common, dishwasher, ignored, laundry, washer
from ._base import DeviceRegistry, _build
from ._laundry import AWM_M64_IGNORED, AWM_M64_SOUND, REMOTE_MANAGEMENT_IGNORED

REGISTRY = DeviceRegistry(
    name="washer",
    quick_poll_s=1.0,
    quick_hrefs=("/remotectrl/0", "/course/vs/0"),
    quick_turns=(
        "/operational/state/vs/0",
        "/washer/vs/0",
        "/operational/state/vs/0",
        "/power/0",
    ),
    settle_until_ack=True,
    capabilities=_build(
        [
            *ignored.without(washer.HREF_DRLC),
            *common.UNIVERSAL,
            *common.POWER,
            laundry.SOUND_MODE,
            *AWM_M64_SOUND,
            *AWM_M64_IGNORED,
            *REMOTE_MANAGEMENT_IGNORED,
            washer.WASHER_SETTINGS,
            washer.WASHER_COURSE,
            washer.DRLC,
            laundry.BUZZER_SOUND,
            laundry.JOB_BEGINNING_STATUS,
            common.WATER_METER,
            # Inert on washers that don't report either href; kept so a
            # washer reporting a filter still binds it. The AMF filter has
            # its own registry now (#626).
            common.WATER_FILTER,
            common.FILTER_STATUS,
            washer.WASHER_OPERATIONAL_STATE,
            dishwasher.DIAGNOSIS,
        ]
    ),
)
