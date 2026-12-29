# Performance measurements

[Español](PERFORMANCE.md) | **English**

These are local measurements from **September 28, 2026**, not general performance guarantees. Results depend on the voice, text, GPU load, reference audio, and startup state.

## Hardware and scope

The measured system used an Intel i5-12500H (16 logical threads), about 32 GB of physical RAM, and an NVIDIA RTX 4060 Laptop GPU with 8 GB of VRAM. The API used CUDA/FP16. Measurements sampled `/proc` and `nvidia-smi` roughly every 0.5 seconds.

The background profile combines compilation, a four-thread CPU affinity, two PyTorch threads, a reference cache, and pauses between generated tokens. The comparison measures the combined profile; it does not attribute the speedup to one change.

## Reference-cache test

The same short text, voice, seed, and Studio parameters were alternated off/on/off/on. The cache was already populated for the first `on` request.

| Request | Time | WAV duration |
| --- | ---: | ---: |
| Cache off 1 | 13.002 s | 3.158 s |
| Cache on 1 | 11.002 s | 3.158 s |
| Cache off 2 | 11.715 s | 3.158 s |
| Cache on 2 | 11.589 s | 3.158 s |

Average request time fell from 12.3585 s to 11.2955 s (8.60%). All four WAV files had the same SHA-256 in this test. This small sample is only an indication; it does not predict other narrations.

## Optional background profile

Two requests with the usual API profile were compared with two requests using the compiled background profile. The text was about five seconds of speech. Both profiles were run with the same voice and seed.

| Measure | Usual API profile | Background profile |
| --- | ---: | ---: |
| Mean request time | 21.646 s | 7.2865 s |
| WAV duration | 5.944 s | 6.362 s |
| Average total GPU utilization | 59.15% / 57.12% | 33.79% / 29.50% |
| Peak total GPU utilization | 100% / 85% | 63% / 40% |
| Model process CPU, percent of one logical thread | ~100% | ~52% |
| Model process resident RAM | ~3.43 GiB | ~3.95 GiB |
| Peak total VRAM after reference preparation | — | 6,307 MiB (~6.16 GiB) |

For this one text, request time fell by about 66.3%. The WAV files from the two profiles differ in duration and hash, so this comparison does not establish audio equivalence or text fidelity.

### Startup and limits

- Initial compiled preparation took **384.989 s** (about 6 minutes 25 seconds), including model loading, warmup, and compilation. It is excluded from generation request times.
- The first request with an unprepared reference took **8.666 s** and reached **7,603 MiB (~7.42 GiB)** of total GPU memory. Later requests with the cached reference were about 7.29 s and reached about 6.16 GiB.
- The profile lowers average GPU load in this sample. It does not enforce a strict 50% GPU ceiling; preparation and codec work can create higher peaks.
- Lower measured GPU utilization does not prove that other Windows applications will maintain a particular level of performance.
- The two usual-profile WAVs matched each other, and the three compiled WAVs matched each other. WAVs across profiles differed. No automatic transcription was run for this comparison.
- Audio was PCM at 44.1 kHz and was not silent. RMS and file format checks do not certify pronunciation or fidelity.

## Interpretation

This short result supports trying the optional profile when shorter request times and lower average GPU load are useful. It does not predict long-form quality or speed. Listen to the generated audio and measure your own workload before relying on the result.
