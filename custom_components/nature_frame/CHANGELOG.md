# Nature Frame changelog

## 0.8.3

- Fixes repeated Home Assistant >10 second update timeout warnings across all
  
ature_frame gallery switches.
- Introduces one shared DataUpdateCoordinator (NatureFrameCoordinator) per
  config entry and sets should_poll = False on NatureFrameGallerySwitch and
  NatureFrameGallerySelect so individual entities never trigger their own
  network or disk polls.
- Shares a single NatureFrameCatalog cache across all configured screen
  profiles so multiple profiles no longer duplicate GitHub/Wikimedia API calls
  or /media scans.
- Enforces strict iohttp.ClientTimeout limits (5 s per request, 8 s total
  remote refresh budget, max 4 concurrent requests) and preserves partial
  pagination and cached live galleries on transient failures.
- Adds exponential backoff (60 s up to 1 h for remote sources; 60 s up to
  15 min on coordinator errors) instead of hammering slow or unreachable
  endpoints.
- Moves remaining local Path.resolve() and cache is_file() checks in
  raming.py off the Home Assistant MainThread into sync_add_executor_job.
- Avoids blocking media_source playback/browsing on remote catalog refreshes
  once galleries are cached.

## 0.8.2

- Signs private collection preview URLs with Home Assistant's content user and
  caches signed cover paths so Lovelace tiles render reliably without reloads.

## 0.8.1

- Fixes broken/missing Lovelace thumbnails for private collections such as
  **Zoo · Private**.
- Private collections now get a generated, browser-safe JPEG cover under
  `/media/nature-frame/previews/private/` instead of exposing the first source
  file directly as `entity_picture`.
- The cover filename is fingerprinted from the source path, size and mtime, so
  replacing the first private image refreshes the cover automatically.
- Transparent PNGs, Unicode/spaces in filenames and recently replaced source
  files no longer make the selector tile lose its image.

## 0.8.0

- Adds per-profile selectable empty-area fill modes:
  **Off**, **Solid color**, **Edge stretch**, **Edge stretch + blur** and
  **Mirror**.
- Edge stretch preserves different colors along the nearest image edge instead
  of collapsing the entire top/bottom/side area into one dominant color.
- Adds configurable edge sample size from 1–32 px.
- Adds configurable blur radius from 0–30 px for Edge stretch + blur.
- New profiles default to Edge stretch + blur (8 px sample, 10 px blur).
- Existing profiles retain Solid color as the backwards-compatible default
  until the option is changed.
- Framing cache keys include method/sample/blur settings.
- Local/private framed-cache invalidation now also includes source file size
  and modification time, so replacing a poster at the same path regenerates it.

## 0.7.6

- Automatically trims transparent outer padding before fitting private artwork.
- Also detects and trims large opaque, near-uniform export canvases such as
  white margins added by background-removal or upscaling tools.
- The poster itself is then scaled to fill the available screen on one axis
  while preserving its full aspect ratio.
- Bumps framed-image cache generation so existing small cached renders are not
  reused.

## 0.7.6

- Fixes private PNG posters becoming tiny after background removal.
- Transparent outer canvas/padding is cropped before Nature Frame scales and
  frames the artwork.
- Preserves the visible poster itself and its border; only transparent padding
  outside the visible artwork is removed.
- Bumps the framing cache key so existing cached images are regenerated
  automatically.

## 0.7.5

- Fixes private collections not appearing in the Lovelace selector after images
  are added.
- Private collection contents are rescanned automatically.
- Collection switch thumbnails and image_count attributes now use live catalog
  data instead of the startup snapshot.
- No Home Assistant restart is required just to add images to an existing
  private collection such as Zoo · Private.

## 0.7.4

- Gives virtual collections such as Kitchen · Mixed and Art · Misc their own
  representative cover image instead of reusing the first source collection's
  thumbnail.
- Deduplicates active playlists by image URL when a virtual collection and one
  of its source collections are enabled together.
- Keeps public fallback catalogues, per-screen profiles, Lovelace thumbnails
  and solid edge-color framing.

## 0.7.3

- Adds built-in fallback catalogues for Zoo · Public · Swainson and the three
  Kitchen collections.
- Public collection switches now still exist when the Wikimedia API cannot be
  reached from Home Assistant during startup.
- The normal Wikimedia API catalogue remains preferred and supplies the larger
  collection when available.
- Keeps per-screen profiles, Lovelace thumbnails and solid edge-color framing.

## 0.7.2

- Adds solid edge-color framing for screen-profile playlists.
- Nature Frame now creates a screen-ratio canvas before handing an image to
  Kiosk Satellite. Empty top/bottom or side areas are filled with solid median
  colors sampled from the nearest image edge instead of black.
- Keeps the full artwork intact: use Kiosk Satellite **Fill the screen = Off**.
- Adds a per-profile screen aspect-ratio setting with 16:9, 16:10, 4:3 and 3:2
  presets. Portrait mode automatically uses the inverted ratio.
- Generated framed images are cached lazily under
  `/media/nature-frame/framed/`; images are only processed when displayed.

## 0.7.1

- Exposes each collection's representative thumbnail through the switch
  entity's `entity_picture`.
- Adds profile, gallery key, image count, source and private/virtual metadata
  attributes to collection switches.
- Adds stable suggested entity IDs for newly created screen profiles.
- Adds a native Lovelace Picture Entity grid example with tap-to-toggle.

## 0.7.0

- Adds one independent collection profile per tablet/screen.
- Existing installations migrate implicitly to a backwards-compatible Default
  profile without changing the config-entry version.
- Additional Nature Frame entries can be named after the target screen, such as
  Kitchen tablet, Living room or 1st floor.
- Every profile gets its own Home Assistant device and collection switches.
- Adds **Nature Frame -> Screens / profiles** to the Media Browser.
- Adds stable per-profile media paths:
  `media-source://nature_frame/profile/<profile>/portrait` and
  `.../landscape`.
- Keeps legacy `active/portrait` and `active/landscape` paths working for
  the first/Default profile.

## 0.6.0

- Replaces the broad Zoo-art source with **Zoo · Public · Swainson**, balanced
  across *Zoological Illustrations* Volumes I–III.
- Creates **Zoo · Private** automatically under Home Assistant local media.
- Adds **Kitchen · USDA Pomological Watercolors**.
- Adds **Kitchen · Köhler Botanical Plates**.
- Adds **Kitchen · Mrs Beeton Plates**.
- Adds virtual **Kitchen · Mixed** and **Art · Misc · Curated** collections.
- Keeps existing Birds, mammal and astronomy collections.
- Balances multi-collection playlists so large libraries do not dominate small
  collections.
- Keeps the legacy single-gallery select for backwards compatibility.
- Corrects documentation: Kiosk Satellite Smart fill may crop artwork on the
  tested setup; use Fill the screen = Off for guaranteed no-crop display until
  the dedicated ambient renderer is available.

## 0.5.0

- Added multi-collection selection through Home Assistant switches.
- Added private/local collection discovery.
- Added thumbnails in the Home Assistant Media Browser.
- Added stable Active collections Portrait/Landscape media folders.

## 0.4.0

- Added streaming Wikimedia Commons collections and Media Browser thumbnails.
