# dragon_lens
# DragonLens — Real-Time Game Translator

**Play in your language. Stream in your language.**

DragonLens is a real-time on-screen subtitle translation application for Windows, designed for gamers, streamers and content creators.

It recognizes text in selected screen regions, translates it into your chosen language, and displays the translation over the original subtitles without modifying the game files.

### Key Features

- Real-time subtitle recognition and translation.
- User Mode for personal gaming.
- Streamer Mode with dedicated OBS output.
- Configurable subtitle regions.
- Multiple translation providers.
- Customizable subtitle appearance.
- Translation caching and glossary support.
- Modern multilingual desktop interface.
- Portable Windows x64 distribution.

### Public Beta

DragonLens is currently in public beta. Translation accuracy and compatibility may vary depending on the game, subtitle appearance, capture method and translation provider.

Developed by **Dragon989**.

Official website: https://dragon989.hu/


---

## Verified2.5.0-beta installation and current details

**Windows x64 · 2.5.0-beta · Dragon989 Labs**

DragonLens is a real-time on-screen subtitle translation application for games, videos and other windowed content. It recognizes text in selected screen regions, translates it into your chosen language, and displays the translation over the original subtitles without modifying the game files.

## Features

- **User Mode:** translated subtitles appear directly over the selected content.
- **Streamer Mode:** a separate transparent output for OBS Studio; the player's own screen retains the original subtitles. Configurable timing allows the translation to be prepared before the delayed gameplay reaches the audience.
- Up to three subtitle regions per source, with visual region editing.
- Window capture (Windows Graphics Capture) and monitor capture (DXGI).
- Windows OCR with Tesseract fallback, translation caching and glossary support.
- Multiple translation providers, including Google, DeepL, Microsoft and OpenAI-compatible services; availability and credentials depend on the selected provider.
- Customizable subtitle appearance, eleven interface languages, and a dark desktop UI designed for different screen sizes.

## Download and run

Download the Windows x64 portable ZIP from the [Releases](https://github.com/RomanBalazs/dragon_lens/releases) page. Extract the entire archive to a writable folder, then run `DragonLens.exe`. Keep its matching `_internal` directory alongside the executable. Do not run the EXE directly from inside the ZIP.

Windows 11 x64 is the tested target. Other Windows versions are not claimed to be supported. OBS Studio is optional and is required only for the streaming workflow. An internet connection and, where applicable, your own provider credentials are needed for online translation. Provider charges, quotas and service terms may apply.

Install the official **Microsoft Visual C++ v14 x64 Redistributable** before
starting the portable application. Obtain it from
[Microsoft's supported-runtime page](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170).
DragonLens does not bundle or automatically install Microsoft's runtime DLLs or
redistributable installer. The native application, OCR subprocess and updater all
use the independently installed prerequisite. A fresh independent clean-Windows prerequisite installation remains an explicit
owner validation item and has not been performed; the owner explicitly allows this beta before that trial. A missing prerequisite can prevent the EXE from starting.

## Updates

About contains manual update checks, beta/stable channel selection and an automatic-check toggle (at most once per 24 hours). Checks/downloads defer during active local work. Downloads and installation require confirmation. Packages use SHA256 and bounded archive/ownership validation; an independent helper journals installation and runs offline health. Packages are unsigned: account compromise remains a residual risk. See SECURITY.md and BUILDING.md. Local preparation is not a published release or live end-to-end acceptance.

## Quick start

1. Open the game or video you want to translate and enable original subtitles.
2. In DragonLens, select User Mode or Streamer Mode and choose the source on the Subtitle regions page.
3. Bring the selected window to the foreground when adding or editing a region. Select the smallest practical area that contains the complete subtitle, including speaker names and additional lines.
4. Select source and target languages and a translation provider. Configure credentials where required; save your settings.
5. Start translation. For Streamer Mode, use the reviewed OBS setup workflow, check that the DragonLens output is above the gameplay source, and verify the configured game delay and audio synchronization in a short local recording before going live.

> **Recommended in-game subtitle settings:** Use light-colored, preferably white subtitles on a dark background. This improves recognition reliability, particularly in moving scenes. This refers to the original game's subtitles, not the translated overlay decoration.

The eleven interface locales are UI translations, not a limit or guarantee of translation-language coverage. Windows OCR language installation and provider capabilities determine the usable language pairs.

## Public Beta: known limitations

- Original text may occasionally remain visible, especially speaker names or partially recognized multiline subtitles.
- Subtitles without a dark background, low-contrast text and very short captions may be missed or recognized incorrectly.
- Long translations may be reduced in size; if they cannot fit, the original subtitle may remain visible.
- Translation latency depends on OCR, provider response time, rate limits and system load. No fixed latency or frame-perfect OBS synchronization is guaranteed.
- OBS sources must be correctly bound and aligned. A successful preview does not guarantee a correct recording; check video and audio timing before broadcasting.
- Compatibility varies by application and capture method. Exclusive fullscreen, DRM/protected windows and anti-cheat systems may prevent capture; windowed/borderless Remote Play is preferred. Not every game or display configuration has been tested.
- The Tesseract fallback has a documented prior CLI slowdown; Windows OCR is primary. R04 journal sharing has bounded retry and verified exhaustion/recovery behavior. Persistent external locks can still require manual recovery.

## Privacy and provider use

Screen recognition uses local OCR. Recognized text may be transmitted to the translation provider you select. Provider credentials are stored using Windows Credential Manager; never share your keys, configuration files or private logs in issue reports. Review the selected provider's privacy policy and terms before use. DragonLens does not require modification of game files, but this is not a guarantee of compatibility with every anti-cheat system or game policy.

## Feedback and support

Report reproducible bugs through this repository's Issues page once enabled. Include the DragonLens version, Windows version, capture mode, provider (without credentials), and relevant steps. For OBS issues, include the source and output configuration and whether the issue appears in the final recording. Remove private content from screenshots and logs.

Developer: **Dragon989 Labs** · [GitHub profile](https://github.com/RomanBalazs) · [Official website](https://dragon989.hu/)

Optional support: [Revolut](https://revolut.me/balzstl0y). The application also includes a local Revolut support dialog.

## Source code and development

DragonLens is intended to be distributed with its complete first-party source code. The repository includes the application, build configuration, dependencies, tests and public development documentation required to inspect, modify and build it. See `BUILDING.md` for verified setup and build commands. Never commit local configuration or credentials; use your own provider accounts and the documented configuration mechanism.

## License

First-party code is MIT licensed (owner approved). See `LICENSE` and `THIRD_PARTY_NOTICES.md`. The owner authorized this first public beta after local R04/regression/frozen checks. Clean Windows remains pending with the owner; matching sources/notices accompany the release. No live game/provider/OBS or upgrade E2E is implied.


## First-install and verification notes

Private legacy Python3.12 clients require first manual installation into a new
folder, preserving backed-up user_data/settings/cache/glossary and Credential
Manager entries; never mix old _internal and new EXE. Clean Windows11 validation
is pending and will be performed personally by the owner. R04's bounded journal
retry is locally verified; the Microsoft VC++x64 runtime remains a separately
installed official prerequisite. Read RELEASE_NOTES.md and SECURITY.md for beta
limits, unsigned-checksum trust and future genuine-release live update testing.
