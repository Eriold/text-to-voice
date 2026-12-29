# Quickstart WSL (RTX 4060 8GB)

## 1) Go to project

```bash
cd ~/workspace/fish-speech
```

## 2) Check environment

```bash
./scripts/status_env.sh
```

## 3) Download model (one time)

```bash
./scripts/download_model.sh
```

`download_model.sh` tries Hugging Face first, then falls back to ModelScope mirror automatically.

If both fail due gated access:

1) Open https://huggingface.co/fishaudio/openaudio-s1-mini  
2) Accept model terms  
3) Run:

```bash
hf auth login
./scripts/download_model.sh
```

## 4) Run options

- Recommended for your GPU (8GB VRAM):

```bash
./scripts/run_webui_safe.sh
```

- Faster mode (higher chance of OOM):

```bash
./scripts/run_webui_fast.sh
```

- API server:

```bash
./scripts/run_api_safe.sh
```

- CPU-only:

```bash
./scripts/run_webui_cpu.sh
```

## 5) Long stories (10-20 min) with one command

For long texts, do **not** generate in one single request (can OOM on 8GB VRAM).
Use the automatic script below. It will:

1) ensure API is up  
2) register/use your reference voice  
3) split long story into safe chunks  
4) generate all chunks and merge into one WAV

```bash
./scripts/run_long_story_auto.sh \
  --story-file "$HOME/Documentos/cuento.txt" \
  --reference-id entrenamiento \
  --training-dir "$HOME/Documentos/entrenamiento" \
  --output-file "$HOME/Documentos/cuento_final.wav"
```

Notes:
- In `training-dir`, include one reference audio (`.wav` recommended) and `text.txt`.
- For better stability on 8GB VRAM, defaults are conservative (`max_new_tokens=380`, `chunk_length=120`).
