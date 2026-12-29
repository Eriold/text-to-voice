# Fish Speech Local Studio

[Español](README.md) | **English**

An independent community adaptation of [Fish Speech](https://github.com/fishaudio/fish-speech), maintained by Daniel Montoya. It keeps the Fish Speech engine based on OpenAudio-S1-mini and adds a local React narration studio and long-text workflows.

**This project is not official and is not endorsed by Fish Audio.** Attribution to the upstream project and its license are documented in [NOTICE](NOTICE) and [LICENSE](LICENSE).

## Features

- A local React interface for generating, listening to, and downloading WAV files.
- Voice selection and a reference voice library for Studio.
- Spanish text plus a separate field for user-provided English or Russian translations.
- Chunked generation for long narrations.
- An optional `-Background` profile with compilation and CPU limits to reduce observed generation time.
- Optional local Whisper verification of generated speech.

## Quick start

Requirements: Windows with WSL Ubuntu 22.04, Python 3.10 and the model environment in WSL, downloaded S1-mini weights, and Node.js with PNPM on Windows. See [QUICKSTART_WSL.md](QUICKSTART_WSL.md) for Fish Speech/WSL setup and the [Studio guide](studio/README.en.md) for usage.

From PowerShell, in the repository root:

```powershell
.\studio\start.ps1
```

Open `http://localhost:8090`. Read the locally generated access code with:

```powershell
Get-Content .\studio\.data\access-code.txt
```

To use the optional background profile:

```powershell
.\studio\start.ps1 -Background
```

## Performance

In a documented short test, `-Background` reduced average request time from 21.646 s to 7.2865 s for a WAV of about six seconds. This measured one text and one configuration; the WAVs from the two profiles differed. Initial compilation took 384.989 s. See [the measurements and limitations](studio/PERFORMANCE.en.md) before extrapolating these results.

## Relationship to upstream Fish Speech

This checkout is based on upstream Fish Speech commit `d3df505`; its historical documentation is kept in [README.upstream.md](README.upstream.md). Upstream documentation, licenses, and models can change. This checkout retains the Apache 2.0 license file received with that base. Model weights are not included and may have separate terms; review the license for the checkpoint you download.

See [NOTICE](NOTICE) for more about this adaptation and its source.
