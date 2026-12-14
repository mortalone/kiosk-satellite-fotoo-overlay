"""Tests for Nature Frame DataUpdateCoordinator, switch polling, timeouts & backoff."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import importlib
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image


def _install_ha_stubs() -> dict[str, types.ModuleType]:
    """Install minimal Home Assistant module stubs for isolated unit tests."""
    modules: dict[str, types.ModuleType] = {}

    def _mod(name: str) -> types.ModuleType:
        m = types.ModuleType(name)
        modules[name] = m
        return m

    _mod("homeassistant")
    core = _mod("homeassistant.core")
    core.HomeAssistant = object
    core.callback = lambda fn: fn

    config_entries = _mod("homeassistant.config_entries")
    config_entries.ConfigEntry = object

    exceptions = _mod("homeassistant.exceptions")

    class HomeAssistantError(Exception):
        pass

    exceptions.HomeAssistantError = HomeAssistantError

    util = _mod("homeassistant.util")
    util.slugify = lambda s: (
        "".join(c if c.isalnum() else "_" for c in str(s).lower()).strip("_")
    )

    _mod("homeassistant.components")
    _mod("homeassistant.components.http")
    http_auth = _mod("homeassistant.components.http.auth")
    http_auth.async_sign_path = Mock(
        side_effect=lambda hass, path, exp, **kw: f"{path}?authSig=test"
    )

    switch_mod = _mod("homeassistant.components.switch")

    class SwitchEntity:
        _attr_should_poll = True
        hass = None

        @property
        def should_poll(self) -> bool:
            return self._attr_should_poll

        def async_write_ha_state(self) -> None:
            pass

    switch_mod.SwitchEntity = SwitchEntity

    select_mod = _mod("homeassistant.components.select")

    class SelectEntity:
        _attr_should_poll = True
        hass = None

        @property
        def should_poll(self) -> bool:
            return self._attr_should_poll

        def async_write_ha_state(self) -> None:
            pass

    select_mod.SelectEntity = SelectEntity

    _mod("homeassistant.helpers")
    aiohttp_client = _mod("homeassistant.helpers.aiohttp_client")
    aiohttp_client.async_get_clientsession = Mock()

    entity_mod = _mod("homeassistant.helpers.entity")

    class DeviceInfo(dict):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)

    entity_mod.DeviceInfo = DeviceInfo

    coord_mod = _mod("homeassistant.helpers.update_coordinator")

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator:
        def __class_getitem__(cls, item):
            return cls

        def __init__(
            self,
            hass,
            logger,
            *,
            name,
            update_interval=None,
            config_entry=None,
        ):
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.config_entry = config_entry
            self.data = None
            self._listeners: list = []

        async def async_config_entry_first_refresh(self):
            self.data = await self._async_update_data()

        async def async_refresh(self):
            self.data = await self._async_update_data()
            self.async_update_listeners()

        def async_add_listener(self, update_callback):
            self._listeners.append(update_callback)

            def _remove():
                if update_callback in self._listeners:
                    self._listeners.remove(update_callback)

            return _remove

        def async_update_listeners(self):
            for listener in list(self._listeners):
                listener()

    class CoordinatorEntity:
        _attr_should_poll = False

        def __class_getitem__(cls, item):
            return cls

        def __init__(self, coordinator):
            self.coordinator = coordinator

        @property
        def should_poll(self) -> bool:
            return False

    coord_mod.DataUpdateCoordinator = DataUpdateCoordinator
    coord_mod.CoordinatorEntity = CoordinatorEntity
    coord_mod.UpdateFailed = UpdateFailed

    return modules


def _load_package():
    repo_root = Path(__file__).parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    stubs = _install_ha_stubs()
    for name in list(sys.modules):
        if name == "custom_components.nature_frame" or name.startswith(
            "custom_components.nature_frame."
        ):
            sys.modules.pop(name, None)
    sys.modules.update(stubs)

    pkg = importlib.import_module("custom_components.nature_frame")
    catalog_mod = importlib.import_module("custom_components.nature_frame.catalog")
    coord_mod = importlib.import_module("custom_components.nature_frame.coordinator")
    switch_mod = importlib.import_module("custom_components.nature_frame.switch")
    select_mod = importlib.import_module("custom_components.nature_frame.select")
    framing_mod = importlib.import_module("custom_components.nature_frame.framing")
    return pkg, catalog_mod, coord_mod, switch_mod, select_mod, framing_mod


class FakeConfigEntry:
    def __init__(self, entry_id: str, profile_name: str, options: dict | None = None):
        self.entry_id = entry_id
        self.title = f"Nature Frame · {profile_name}"
        self.data = {
            "profile_name": profile_name,
            "profile_id": profile_name.lower().replace(" ", "_"),
        }
        self.options = dict(options or {})
        self._unload_callbacks: list = []

    def async_on_unload(self, cb):
        self._unload_callbacks.append(cb)


class FakeHass:
    def __init__(self):
        self.data: dict = {}
        self.executor_calls: list[str] = []
        self.forwarded: list[tuple[str, list[str]]] = []
        self.config_entries = types.SimpleNamespace(
            async_forward_entry_setups=self._forward,
            async_unload_platforms=self._unload,
            async_update_entry=self._update_entry,
        )

    async def _forward(self, entry, platforms):
        self.forwarded.append((entry.entry_id, list(platforms)))

    async def _unload(self, entry, platforms):
        return True

    def _update_entry(self, entry, *, options):
        entry.options = dict(options)

    async def async_add_executor_job(self, func, *args):
        self.executor_calls.append(getattr(func, "__name__", repr(func)))
        return func(*args)


class NatureFrameCoordinatorAndBackoffTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        (
            self.pkg,
            self.catalog_mod,
            self.coord_mod,
            self.switch_mod,
            self.select_mod,
            self.framing_mod,
        ) = _load_package()
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.roots_patch = patch.multiple(
            self.catalog_mod,
            LOCAL_MEDIA_ROOT=root,
            PRIVATE_MEDIA_ROOT=root / "nature-frame/private",
            PRIVATE_PREVIEW_ROOT=root / "nature-frame/previews/private",
        )
        self.roots_patch.start()
        self.framing_roots_patch = patch.multiple(
            self.framing_mod,
            MEDIA_ROOT=root,
            CACHE_ROOT=root / "nature-frame/framed",
        )
        self.framing_roots_patch.start()

    async def asyncTearDown(self):
        self.framing_roots_patch.stop()
        self.roots_patch.stop()
        self.temp.cleanup()

    async def test_switches_and_select_disable_polling_and_share_coordinator_per_entry(self):
        hass = FakeHass()
        entry1 = FakeConfigEntry("e1", "Living room")
        entry2 = FakeConfigEntry("e2", "Kitchen tablet")

        sample_birds = self.catalog_mod.NatureGallery(
            "birds", "Birds · Inky Bird Frame", "test", (), ()
        )
        sample_zoo = self.catalog_mod.NatureGallery(
            "zoo-swainson", "Zoo · Public · Swainson", "test", (), ()
        )

        load_inky = AsyncMock(return_value=sample_birds)
        load_commons = AsyncMock(side_effect=lambda key, spec, **kw: sample_zoo if key == "zoo-swainson" else self.catalog_mod.NatureGallery(key, spec.title, "test", (), ()))

        with (
            patch.object(self.catalog_mod.NatureFrameCatalog, "_async_load_inky", load_inky),
            patch.object(self.catalog_mod.NatureFrameCatalog, "_async_load_commons", load_commons),
        ):
            self.assertTrue(await self.pkg.async_setup_entry(hass, entry1))
            self.assertTrue(await self.pkg.async_setup_entry(hass, entry2))

            # Both config entries share one NatureFrameCatalog so remote sources
            # were only fetched once across all profiles!
            self.assertEqual(load_inky.await_count, 1)

            coordinators = hass.data["nature_frame"]["coordinators"]
            self.assertIsNot(coordinators["e1"], coordinators["e2"])
            self.assertIs(coordinators["e1"].catalog, coordinators["e2"].catalog)

            added_switches: list = []
            await self.switch_mod.async_setup_entry(
                hass,
                entry1,
                lambda ents, update_before_add=True: (
                    self.assertFalse(update_before_add),
                    added_switches.extend(ents),
                ),
            )
            self.assertGreaterEqual(len(added_switches), 2)
            for sw in added_switches:
                self.assertFalse(sw.should_poll)
                self.assertFalse(sw._attr_should_poll)
                self.assertIs(sw.coordinator, coordinators["e1"])
                # Individual switches must NOT implement their own async_update.
                self.assertNotIn("async_update", type(sw).__dict__)

            added_selects: list = []
            await self.select_mod.async_setup_entry(
                hass,
                entry1,
                lambda ents, update_before_add=True: (
                    self.assertFalse(update_before_add),
                    added_selects.extend(ents),
                ),
            )
            self.assertEqual(len(added_selects), 1)
            self.assertFalse(added_selects[0].should_poll)

    async def test_slow_upstream_hits_budget_quickly_uses_fallback_and_backs_off(self):
        hass = FakeHass()
        library = self.catalog_mod.NatureFrameCatalog(hass)

        async def hang_forever(*args, **kwargs):
            await asyncio.sleep(30)

        with (
            patch.object(self.catalog_mod, "REMOTE_REFRESH_BUDGET_SECONDS", 0.25),
            patch.object(self.catalog_mod, "BACKOFF_BASE_SECONDS", 60),
            patch.object(library, "_async_load_inky", side_effect=hang_forever),
            patch.object(library, "_async_load_commons", side_effect=hang_forever),
        ):
            started = time.monotonic()
            await library.async_refresh()
            elapsed = time.monotonic() - started

            # Must return right around the short budget, never hanging for >10s.
            self.assertLess(elapsed, 2.0)
            self.assertEqual(library._remote_failure_count, 1)
            self.assertEqual(library.remote_backoff_seconds, 60.0)
            # Built-in fallbacks + private-zoo remain available.
            self.assertIn("zoo-swainson", library.galleries)
            self.assertIn("private-zoo", library.galleries)

            # Subsequent refresh during backoff must NOT hit remote sources at all.
            call_count = 0

            async def should_not_be_called(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                raise AssertionError("Remote fetch should be skipped during backoff")

            with (
                patch.object(library, "_async_load_inky", side_effect=should_not_be_called),
                patch.object(library, "_async_load_commons", side_effect=should_not_be_called),
            ):
                await library.async_refresh()
            self.assertEqual(call_count, 0)

    async def test_degraded_refresh_preserves_cached_live_galleries_and_recovers(self):
        hass = FakeHass()
        library = self.catalog_mod.NatureFrameCatalog(hass)
        live_image = self.catalog_mod.NatureImage(
            key="live-1", title="Live Bird", orientation="portrait", url="https://example.invalid/bird.png"
        )
        live_birds = self.catalog_mod.NatureGallery(
            "birds", "Birds · Inky Bird Frame", "test", (live_image,), ()
        )
        library._remote_galleries = {"birds": live_birds}
        library._last_refresh = 0.0

        with (
            patch.object(library, "_async_load_inky", side_effect=TimeoutError("timeout")),
            patch.object(library, "_async_load_commons", side_effect=TimeoutError("timeout")),
        ):
            await library.async_refresh(force=True)
            # Previously cached live birds gallery must be preserved!
            self.assertIs(library.gallery("birds"), live_birds)
            self.assertEqual(library._remote_failure_count, 1)
            self.assertEqual(library.remote_backoff_seconds, 60.0)

            # Second failure doubles backoff to 120s.
            await library.async_refresh(force=True)
            self.assertEqual(library._remote_failure_count, 2)
            self.assertEqual(library.remote_backoff_seconds, 120.0)

        # Recovery resets backoff to 0.
        with (
            patch.object(library, "_async_load_inky", AsyncMock(return_value=live_birds)),
            patch.object(
                library,
                "_async_load_commons",
                AsyncMock(
                    side_effect=lambda key, spec, **kw: self.catalog_mod.NatureGallery(
                        key, spec.title, "test", (live_image,), ()
                    )
                ),
            ),
        ):
            await library.async_refresh(force=True)
            self.assertEqual(library._remote_failure_count, 0)
            self.assertEqual(library.remote_backoff_seconds, 0.0)
            self.assertIsNone(library.last_remote_error)

    async def test_coordinator_backs_off_and_returns_cached_data_on_error(self):
        hass = FakeHass()
        entry = FakeConfigEntry("e1", "Living room")
        library = self.catalog_mod.NatureFrameCatalog(hass)
        cached_gallery = self.catalog_mod.NatureGallery(
            "birds", "Birds", "test", (), ()
        )
        library.galleries = {"birds": cached_gallery}

        coordinator = self.coord_mod.NatureFrameCoordinator(hass, entry, library)
        coordinator.data = {"birds": cached_gallery}

        with patch.object(library, "async_refresh", side_effect=RuntimeError("boom")):
            data = await coordinator._async_update_data()
            self.assertIn("birds", data)
            self.assertEqual(coordinator.update_interval, timedelta(seconds=60))

            await coordinator._async_update_data()
            self.assertEqual(coordinator.update_interval, timedelta(seconds=120))

        with patch.object(library, "async_refresh", AsyncMock(return_value=None)):
            await coordinator._async_update_data()
            self.assertEqual(coordinator.update_interval, self.coord_mod.DEFAULT_UPDATE_INTERVAL)

    async def test_framing_offloads_local_stat_and_cache_check_to_executor(self):
        hass = FakeHass()
        entry = FakeConfigEntry("e1", "Living room")
        private_dir = self.framing_mod.MEDIA_ROOT / "nature-frame/private/Test"
        private_dir.mkdir(parents=True)
        src = private_dir / "poster.png"
        Image.new("RGB", (200, 300), (40, 80, 120)).save(src)

        image = self.catalog_mod.NatureImage(
            key="p1",
            title="Poster",
            orientation="portrait",
            url="/media/local/nature-frame/private/Test/poster.png",
        )
        framed_url = await self.framing_mod.async_framed_url(
            hass, entry, image, "portrait"
        )
        self.assertTrue(framed_url.startswith("/media/local/nature-frame/framed/"))
        # Verify fingerprint, cache is_file, local read, and PIL render all ran in executor.
        self.assertIn("_local_source_fingerprint", hass.executor_calls)
        self.assertIn("is_file", hass.executor_calls)
        self.assertIn("_read_local_image_bytes", hass.executor_calls)
        self.assertIn("_render_frame", hass.executor_calls)

    async def test_unload_keeps_shared_catalog_until_last_entry_and_dynamic_switches_appear(self):
        hass = FakeHass()
        entry1 = FakeConfigEntry("e1", "Living room")
        entry2 = FakeConfigEntry("e2", "Kitchen tablet")

        birds = self.catalog_mod.NatureGallery("birds", "Birds", "test", (), ())
        with (
            patch.object(self.catalog_mod.NatureFrameCatalog, "_async_load_inky", AsyncMock(return_value=birds)),
            patch.object(self.catalog_mod.NatureFrameCatalog, "_async_load_commons", side_effect=TimeoutError("skip")),
        ):
            await self.pkg.async_setup_entry(hass, entry1)
            await self.pkg.async_setup_entry(hass, entry2)

        added: list = []
        await self.switch_mod.async_setup_entry(
            hass,
            entry1,
            lambda ents, update_before_add=True: added.extend(ents),
        )
        initial_keys = {sw.gallery_key for sw in added}
        self.assertIn("birds", initial_keys)

        # Simulate a newly recovered/discovered gallery arriving on a later refresh.
        coordinator = hass.data["nature_frame"]["coordinators"]["e1"]
        coordinator.catalog.galleries["aurora"] = self.catalog_mod.NatureGallery(
            "aurora", "Aurora", "test", (), ()
        )
        coordinator.async_update_listeners()
        self.assertIn("aurora", {sw.gallery_key for sw in added})

        # Unloading entry1 keeps shared catalog alive for entry2.
        self.assertTrue(await self.pkg.async_unload_entry(hass, entry1))
        self.assertIn("nature_frame", hass.data)
        self.assertIn("e2", hass.data["nature_frame"]["coordinators"])

        # Unloading entry2 cleans up domain data completely.
        self.assertTrue(await self.pkg.async_unload_entry(hass, entry2))
        self.assertNotIn("nature_frame", hass.data)


if __name__ == "__main__":
    unittest.main()
