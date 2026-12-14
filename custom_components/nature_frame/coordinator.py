from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .catalog import NatureFrameCatalog, NatureGallery
from .const import DOMAIN
from .profile import entry_profile_id

_LOGGER = logging.getLogger(__name__)

DEFAULT_UPDATE_INTERVAL = timedelta(seconds=60)
MAX_BACKOFF_INTERVAL = timedelta(seconds=900)


class NatureFrameCoordinator(DataUpdateCoordinator[dict[str, NatureGallery]]):
    """Per-config-entry coordinator sharing one NatureFrameCatalog."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        catalog: NatureFrameCatalog,
    ) -> None:
        self.catalog = catalog
        self.entry = entry
        self._consecutive_failures = 0
        profile_id = entry_profile_id(entry)
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{profile_id}",
            update_interval=DEFAULT_UPDATE_INTERVAL,
            config_entry=entry,
        )

    async def _async_update_data(self) -> dict[str, NatureGallery]:
        try:
            await self.catalog.async_refresh()
        except Exception as err:
            self._consecutive_failures += 1
            backoff_seconds = min(
                int(MAX_BACKOFF_INTERVAL.total_seconds()),
                int(
                    DEFAULT_UPDATE_INTERVAL.total_seconds()
                    * (2 ** (self._consecutive_failures - 1))
                ),
            )
            self.update_interval = timedelta(seconds=backoff_seconds)

            cached = self.catalog.galleries or self.data
            if cached:
                _LOGGER.warning(
                    "Nature Frame coordinator (%s) update failed (%s); "
                    "serving cached catalog and backing off for %ss",
                    self.name,
                    err,
                    backoff_seconds,
                )
                return dict(cached)

            raise UpdateFailed(
                f"Error updating Nature Frame catalog: {err}"
            ) from err

        if self._consecutive_failures > 0:
            _LOGGER.info(
                "Nature Frame coordinator (%s) recovered after %d failed attempt(s)",
                self.name,
                self._consecutive_failures,
            )
            self._consecutive_failures = 0
            self.update_interval = DEFAULT_UPDATE_INTERVAL

        return dict(self.catalog.galleries)
