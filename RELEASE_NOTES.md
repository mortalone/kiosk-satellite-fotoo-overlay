## Screensaver Overlay Suite 0.11.9

Includes **Nature Frame 0.8.3** with major Home Assistant polling and stability fixes:

- Replaces per-switch polling (`should_poll = True`) with one shared
  `DataUpdateCoordinator` (`NatureFrameCoordinator`) per config entry and sets
  `should_poll = False` on all gallery switches and selects, eliminating
  simultaneous `>10 seconds` entity update warnings across profiles.
- Shares a single `NatureFrameCatalog` cache across all configured screen
  profiles so multiple profiles no longer duplicate GitHub/Wikimedia API calls
  or `/media` scans.
- Enforces strict `aiohttp.ClientTimeout` limits (5 s per request, 8 s remote
  refresh budget, max 4 concurrent requests), preserves partial pagination and
  cached live galleries on transient failures, and adds exponential backoff.
- Moves remaining local `Path.resolve()` and cache `is_file()` checks in
  `framing.py` off the MainThread into `async_add_executor_job`, and avoids
  blocking `media_source` playback/browsing on remote refreshes.

Kiosk Satellite overlay plugins remain unchanged from 0.11.8.
