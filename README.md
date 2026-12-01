[🇬🇧 English](README.md) | [🇭🇺 Magyar](README_HU.md)
# DragonLens — Real-Time Game Translator

**Play in your language. Stream in your language.**

Windows x64 | v2.5.0-beta | Open Source | MIT

DragonLens is a real-time subtitle translation application for gamers, streamers and content creators. It recognizes and translates on-screen subtitles without modifying game files.

## 🎬 Video Showcase

Watch DragonLens in action! (Hungarian language)

[![DragonLens - Video Showcase](https://img.youtube.com/vi/CwWpMg_CcmQ/maxresdefault.jpg)](https://youtu.be/CwWpMg_CcmQ)

## Key Features

- **Real-Time Translation** — Automatic subtitle recognition and translation.
- **User Mode** — Translated subtitles displayed directly over the original content.
- **Streamer Mode** — Dedicated transparent OBS output with one-click setup.
- **Multiple Translation Providers** — Google, DeepL, Microsoft and OpenAI-compatible services.
- **Dual OCR Engine** — Windows OCR with Tesseract fallback.
- **Flexible Screen Capture** — Window and monitor capture with up to three configurable subtitle regions.
- **Customizable Subtitles** — Adjustable appearance and positioning.
- **Translation Cache & Glossary** — Reusable translations and custom terminology.
- **11 Interface Languages** — Multilingual desktop interface.
- **Automatic Updates** — Beta and stable channels with rollback support.
- **Portable Application** — No traditional installation required.

## Download & Installation

1. Download the latest Windows x64 ZIP from [GitHub Releases](https://github.com/RomanBalazs/dragon_lens/releases).
2. Install the official [Microsoft Visual C++ x64 Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170).
3. Extract the entire ZIP into a writable folder.
4. Launch `DragonLens.exe`.

Keep the `_internal` folder alongside the executable.

**Target platform:** Windows 11 x64. Clean-system validation is pending.

## Quick Start

1. Enable subtitles in your game.
2. Select User Mode or Streamer Mode.
3. Configure your capture source and subtitle regions.
4. Choose your languages and translation provider.
5. Save your settings and start translation.

**Recommended:** Use white in-game subtitles with a dark background for better OCR accuracy.

## Public Beta

DragonLens is currently in public beta. Translation accuracy, latency and compatibility may vary. OBS synchronization and complete subtitle coverage are not guaranteed.

OCR runs locally, while recognized text may be sent to your selected translation provider. Internet access, API credentials or provider fees may apply. Release packages are unsigned.

For technical details, see `BUILDING.md`, `SECURITY.md` and `RELEASE_NOTES.md`.

## Feedback & Support

Report bugs and suggestions through [GitHub Issues](https://github.com/RomanBalazs/dragon_lens/issues). Never include API keys or private data.

- **Developer:** Dragon989 Labs
- [Official Website](https://dragon989.hu/)
- [Support the Project via Revolut](https://revolut.me/balzstl0y)

## License

DragonLens source code is released under the MIT License. Third-party components retain their respective licenses. See `LICENSE`, `THIRD_PARTY_NOTICES.md` and `SOURCES.md` for details.
