from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .catalog import NatureFrameCatalog
from .const import DATA_CATALOG, DATA_COORDINATORS, DOMAIN
from .coordinator import NatureFrameCoordinator

PLATFORMS = ["select", "switch"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    domain_data = hass.data.setdefault(DOMAIN, {})
    catalog: NatureFrameCatalog | None = domain_data.get(DATA_CATALOG)
    if catalog is None:
        catalog = NatureFrameCatalog(hass)
        domain_data[DATA_CATALOG] = catalog

    coordinator = NatureFrameCoordinator(hass, entry, catalog)
    await coordinator.async_config_entry_first_refresh()

    coordinators: dict[str, NatureFrameCoordinator] = domain_data.setdefault(
        DATA_COORDINATORS, {}
    )
    coordinators[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        domain_data = hass.data.get(DOMAIN, {})
        coordinators = domain_data.get(DATA_COORDINATORS, {})
        coordinators.pop(entry.entry_id, None)
        if not coordinators:
            hass.data.pop(DOMAIN, None)
    return ok
