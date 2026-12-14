from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import DATA_COORDINATORS, DOMAIN
from .coordinator import NatureFrameCoordinator
from .profile import entry_profile_id, entry_profile_name
from .selection import async_update_gallery_selection, selected_gallery_keys


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    coordinator: NatureFrameCoordinator = hass.data[DOMAIN][DATA_COORDINATORS][
        entry.entry_id
    ]
    initial_keys = coordinator.catalog.gallery_keys()
    known_keys = set(initial_keys)
    entities = [
        NatureFrameGallerySwitch(coordinator, entry, key)
        for key in initial_keys
    ]
    async_add_entities(entities, update_before_add=False)

    @callback
    def _async_add_new_galleries() -> None:
        new_keys = [
            key
            for key in coordinator.catalog.gallery_keys()
            if key not in known_keys
        ]
        if not new_keys:
            return
        known_keys.update(new_keys)
        async_add_entities(
            [
                NatureFrameGallerySwitch(coordinator, entry, key)
                for key in new_keys
            ],
            update_before_add=False,
        )

    entry.async_on_unload(
        coordinator.async_add_listener(_async_add_new_galleries)
    )


class NatureFrameGallerySwitch(
    CoordinatorEntity[NatureFrameCoordinator],
    SwitchEntity,
):
    _attr_has_entity_name = True
    _attr_icon = "mdi:image-multiple"
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: NatureFrameCoordinator,
        entry: ConfigEntry,
        gallery_key: str,
    ) -> None:
        super().__init__(coordinator)
        self.entry = entry
        self.catalog = coordinator.catalog
        self.gallery_key = gallery_key

        profile_id = entry_profile_id(entry)
        profile_name = entry_profile_name(entry)
        gallery = self.catalog.gallery(gallery_key)

        self._attr_name = gallery.title if gallery else gallery_key
        self._attr_suggested_object_id = slugify(
            f"nature_frame_{profile_id}_{gallery.title if gallery else gallery_key}"
        )
        # Keep existing IDs stable for the migrated Default profile.
        self._attr_unique_id = (
            f"nature_frame_gallery_{gallery_key}"
            if profile_id == "default"
            else f"nature_frame_{profile_id}_gallery_{gallery_key}"
        )
        device_identifier = (
            (DOMAIN, DOMAIN)
            if profile_id == "default"
            else (DOMAIN, f"profile_{profile_id}")
        )
        self._attr_device_info = DeviceInfo(
            identifiers={device_identifier},
            name=f"Nature Frame · {profile_name}",
            manufacturer="Nature Frame",
            model="Screen collection profile",
        )

    @property
    def entity_picture(self) -> str | None:
        gallery = self.catalog.gallery(self.gallery_key)
        return gallery.thumbnail if gallery else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        gallery = self.catalog.gallery(self.gallery_key)
        if gallery is None:
            return {
                "profile": entry_profile_name(self.entry),
                "gallery_key": self.gallery_key,
            }
        image_count = len(
            {
                image.key
                for image in (*gallery.portrait, *gallery.landscape)
            }
        )
        return {
            "profile": entry_profile_name(self.entry),
            "gallery_key": self.gallery_key,
            "image_count": image_count,
            "source": gallery.source,
            "private": gallery.is_private,
            "virtual": gallery.is_virtual,
        }

    @property
    def is_on(self) -> bool:
        return self.gallery_key in selected_gallery_keys(
            self.entry, self.catalog.gallery_keys()
        )

    async def async_turn_on(self, **kwargs) -> None:
        available = self.catalog.gallery_keys()
        selected = selected_gallery_keys(self.entry, available)
        if self.gallery_key not in selected:
            selected.append(self.gallery_key)
        hass = self.hass or self.coordinator.hass
        async_update_gallery_selection(hass, self.entry, selected)
        self.coordinator.async_update_listeners()

    async def async_turn_off(self, **kwargs) -> None:
        available = self.catalog.gallery_keys()
        selected = selected_gallery_keys(self.entry, available)
        selected = [key for key in selected if key != self.gallery_key]
        if not selected:
            raise HomeAssistantError(
                "At least one Nature Frame collection must remain enabled"
            )
        hass = self.hass or self.coordinator.hass
        async_update_gallery_selection(hass, self.entry, selected)
        self.coordinator.async_update_listeners()
