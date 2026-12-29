# Fish Speech Studio

[Español](README.md) | **English**

Studio is a local React interface for narration. The original Fish Speech engine, API endpoints, Gradio interface, and existing commands remain available. Studio sends requests to the API over HTTP; it does not load a second model.

## Start Studio

From PowerShell, at the repository root:

```powershell
.\studio\start.ps1
```

Open **http://localhost:8090**. Get the locally generated access code with:

```powershell
Get-Content .\studio\.data\access-code.txt
```

The launcher uses Node/PNPM to build React when needed and runs the service with Python from WSL. The first model startup takes longer because it loads and warms up the model. Defaults can be changed with `-PythonWsl`, `-ModelDir`, and `-Distro`.

### Prepare Fish Speech in WSL Ubuntu 22.04

Run these commands in the Linux Fish Speech checkout:

```bash
cd ~/workspace/fish-speech
bash ./scripts/setup_wsl.sh
bash ./scripts/download_model.sh
```

The setup installs multimedia and development packages, creates a Python 3.10/CUDA 12.8 environment, and prepares Studio. Model weights are downloaded separately. If Hugging Face requires you to accept the model terms, the download script uses ModelScope as a mirror.

By default, Studio reads Python and model weights from `~/workspace/fish-speech`. It runs code from **this repository** and does not copy or modify the Linux checkout. Studio data, caches, and logs are stored under `studio/`.

- If an API is already listening on port 8080, Studio reuses it and does not stop it when Studio exits.
- If the launcher starts its own API, Studio tries to stop it when you press Ctrl+C.
- Use `-NoEngine` to start Studio without starting an engine.
- After editing React, run `.\studio\start.ps1 -Build`.
- Use `.\studio\start.ps1 -Port 8092` to choose another port.
- Only one Studio instance can use the same data directory at a time.

## Use Studio

1. Paste Spanish text (up to 20,000 characters). **Second language** lets you select English or Russian and paste your own translation. It does not change the Spanish text.
2. Choose a voice from a subfolder in `entrenamiento/`, or upload a 1–60 second audio reference with its exact transcript. Each reference can be up to 10 MB. The voice library is shared and permanent; users can create, edit, and delete voices.
3. **Listen to sample** reads up to 30 words and adds “This is an example” at the end. That phrase is not added to the original text.
4. **Generate full audio** narrates the complete Spanish text. The second-language button creates a separate job with the same voice and selected language. Studio does not translate automatically or reuse the sample WAV.
5. Listen to or download the WAV from **Your audio**.

Each new job gets a unique `voice-language-code` identifier, such as `enmer-eng-0001.wav`. The identifier uses the selected voice, `esp`/`eng`/`rus`, and a persistent global counter stored in `studio/.data/job-code-counter.txt`. It appears on the job card and is used as the downloaded WAV filename.

Uploaded voices are stored by Studio and sent inline as references; Studio does not register or modify IDs in the original API. Local voices can be edited in Studio using metadata and replacement audio without modifying the originals in `entrenamiento/`. Deleting a local voice hides it from the library through a persistent record.

The estimate is **audio duration**, not the time your PC needs to generate it. It starts at 150 words per minute plus pauses between chunks. After the sample, it is adjusted for that voice and text, excluding “This is an example” and including expected pauses. It is an estimate, not a guarantee of pronunciation or word-for-word fidelity.

## Queue, privacy, and files

- Studio runs one job at a time, with up to 2 queued jobs per session and 32 jobs total. Direct API clients remain independent and also use the GPU.
- Cancellation takes effect between chunks. An in-flight TTS request must finish or reach its timeout.
- Reloading the page preserves jobs while the session cookie remains valid. Restarting Studio keeps completed jobs and marks interrupted jobs as failed; it does not rerun them.
- Cookies are HttpOnly/SameSite. The access code is shared, but each browser has its own session and sees only its own jobs. Voices are shared. Signing out, deleting cookies, or allowing them to expire prevents access to previous jobs from the interface; shared voices remain available. This is not an account system.
- Completed results are removed 24 hours after creation or when signing out. References remain until manually deleted. Cleanup runs every minute and at startup. Files in `entrenamiento/` are not deleted.
- Data and credentials are stored in `studio/.data/`, which Git ignores. Each job has its own directory; Studio does not use or overwrite `salidas/`.

## Optional text verification

Start with local Whisper verification for each chunk:

```powershell
.\studio\start.ps1 -VerifyText
```

You can combine it with the background profile:

```powershell
.\studio\start.ps1 -Background -VerifyText
```

The TTS engine uses the usual GPU. Whisper large-v3-turbo runs locally on the CPU with four int8 threads and uses a separate Python environment. Verification takes longer and needs additional RAM; audio is not sent to an external service.

To prepare the ASR environment in WSL:

```bash
python3 -m venv studio/.data/asr-venv
studio/.data/asr-venv/bin/python -m pip install -r studio/requirements-verification.txt
```

The ASR model downloads to `studio/.data/cache/asr` on first use. That first download requires network access. Each check allows up to 180 seconds, including the first load/download; a timeout fails the job and can be retried after the download completes.

The recognizer does not receive the expected text. Comparison ignores case, accents, and punctuation, and normalizes equivalent number and unit spellings. It does not allow approximate name matches or remove unknown words. If a chunk differs, Studio retries it with up to four seeds. If it still differs, the job fails and does not publish a complete WAV. Silence is rejected before transcription. Non-verbal sounds such as `(laughing)` are not text-certified and are reported separately.

Attempts and transcripts are stored in `.data/jobs/<id>/verification/` and follow the job retention period. An ASR match is not an absolute guarantee: the recognizer can reject correct speech or miss an error. Listen for names and pronunciation. Without `-VerifyText`, Studio keeps the faster workflow without this check.

## Editor, emotion tags, and audio chunks

Studio preserves line breaks when sending and saving text, including in the 30-word sample. Each typed line is a generation boundary and adds 220 ms of silence; an empty line between paragraphs adds 350 ms. Automatic visual wrapping is not a line break. Repeated horizontal spaces are normalized and multiple blank lines are reduced to one paragraph break. These pauses are added to any pauses produced by the model.

The **Emotion and speaking style** panel offers 66 S1-mini tags with Spanish names and search. Selecting a tag inserts its English form at the cursor without deleting the text. The shared catalog is `studio/emotions.json`; its source is the [official S1-mini model card](https://huggingface.co/fishaudio/s1-mini). Tags are hints, not guaranteed interpretations or decibel controls.

Tags are preserved when text is split. An emotion and a tone carry over to later chunks on the same line; a new tag of the same class replaces the previous one. Each new line starts without inherited style. A line containing only a style is joined to the next spoken line. Non-verbal events such as laughter are not repeated automatically.

Studio keeps sentences up to 160 characters intact. Longer sentences are split into balanced chunks, preferring punctuation and avoiding isolated words in a list. No words are removed, including a single word longer than 160 characters. Splits inside a sentence add 60 ms, commas 80 ms, colons/semicolons 120 ms, and sentence endings 220 ms. The model may add its own pauses.

The final WAV applies 5 ms volume ramps at each chunk edge without trimming samples or overlapping speech. WAV files under `segments/` keep the original engine output. This reduces discontinuities at joins; it does not verify or guarantee that the model spoke every word. Backend changes require restarting Studio and creating a new job; existing audio is unchanged. Backend changes do not require rebuilding React.

## Let friends access Studio

Studio can listen on a network interface with an access code:

```powershell
.\studio\start.ps1 -ListenHost 0.0.0.0
```

Access from another device depends on your existing network and WSL network mode. Access from outside your home needs an external connection, such as an HTTPS proxy or tunnel to **8090**. Keep the engine on loopback at port 8080. For HTTPS-only access, add `-SecureCookie`. The proxy must preserve the public Host and origin headers; Studio does not trust forwarded headers by default.

Your PC, WSL, and the server must stay on. Friends only need a browser; they do not need React, Python, or the model installed.

## Development

Use PNPM for the frontend:

```powershell
cd studio/web
pnpm install --frozen-lockfile
pnpm build
pnpm test:e2e
pnpm audit --prod
```

`pnpm dev` serves development with a proxy to Studio on port 8090. PNPM keeps its store/cache inside `studio/`, waits seven days before checking for newer versions, and allows only esbuild's install script. The lockfile fixes dependency resolution.

The E2E suite uses an installed Chrome browser and a separate mock server on port **8091**, without a GPU. `STUDIO_TEST_PYTHON` and `STUDIO_WSL_DISTRO` can select a different interpreter/distribution. Linux uses `python` or `STUDIO_TEST_PYTHON`.

From the Linux checkout, run backend tests with:

```bash
./.venv/bin/python -B -m unittest discover -s studio/tests -v
```

An optional real smoke test uses the GPU and requires Studio already running on port 8090:

```powershell
cd studio/web
pnpm exec node e2e/real-smoke.mjs
```

## More information

- [Project overview in English](../README.en.md)
- [Performance measurements and limitations](PERFORMANCE.en.md)
- [Spanish Studio guide](README.md)
