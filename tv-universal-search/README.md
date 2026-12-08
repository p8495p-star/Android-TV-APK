# TV Universal Search — Russian media sources

This build is a focused derivative of [tvOS-Launcher](https://github.com/techgenius1/tvOS-Launcher), pinned to upstream commit `14973fcb38f709ff99b7925e1c7df5f33fb8ce27` (Apache-2.0).

## Build

The GitHub Actions workflow builds the APK from the pinned upstream source and applies the patch in `scripts/patch.py`. No VPS, self-hosted runner, external backend, or private API key is required.

The APK is published as a GitHub Actions artifact named `tvOS-Universal-Search-...`.

## Using voice search over another app

The upstream launcher already includes a translucent full-screen search overlay which can be launched over another running app:

1. Open the tvOS Launcher's Control Panel and choose **Search**, or assign **Search (Overlay)** to a remote button in Button Mapper.
2. Focus the microphone button in the search bar and start voice dictation.
3. Results and app shortcuts are shown in the overlay. Back closes it and returns to the previous app.

This is user-triggered microphone access, not an always-listening background microphone service.

## Source behavior and honest limitations

- **YouTube / SmartTube:** the upstream implementation can fetch real video cards using YouTube's public Innertube interface.
- **Apps exposing Android SearchManager providers:** their in-app suggestions can be queried by the upstream search implementation.
- **Kinopoisk and Okko:** their Android TV packages are included as known app shortcuts. JustWatch offers may also resolve to an installed service when the active country catalogue provides a matching offer.
- **Lampa / Lift, Seena / FreeZona and VK Video:** the build discovers installed TV apps by their launcher display names and adds them to the quick-open source row. When one of these apps exposes `ACTION_SEARCH`, the query is passed to it; otherwise the app is opened and its own search must be used.
- A shortcut is not the same as a unified catalogue result. This build does **not** claim that Kinopoisk, Okko, Lampa, Lift, Seena, FreeZona or VK Video expose public catalogue APIs. Their exact search capabilities depend on the installed app version.

The app's JustWatch results remain limited to the active region and to providers actually returned by JustWatch for that region.

## Signing

The workflow creates a debug-signed APK because no private release-signing key is supplied to this repository. It installs on Android TV, but it may not update an existing copy signed by the original publisher or another key. In that case Android requires the previous package to be uninstalled first. User data in the old app may be removed by uninstalling; back it up before doing so.
