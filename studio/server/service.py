"""Private job queue and HTTP client; does not load or alter the TTS model."""
import base64
import hashlib
import io
import json
import logging
import queue
import re
import secrets
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

import requests
import soundfile as sf

from scripts.generate_long_story import find_reference_assets
from studio.server.audio import write_narration_audio
from studio.server.domain import chunks_for, preview_parts, words

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
TERMINAL = {"done", "error", "cancelled"}


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: ROOT / "studio/.data")
    training_dir: Path = field(default_factory=lambda: ROOT / "entrenamiento")
    api_url: str = "http://127.0.0.1:8080"
    api_key: str = ""
    access_code: str = ""
    retention_days: int = 1
    secure_cookie: bool = False
    cleanup_interval_seconds: float = 60
    background: bool = False
    verify_text: bool = False


class Engine:
    def __init__(self, settings: Settings):
        self.url = settings.api_url.rstrip("/")
        self.background = settings.background
        self.headers = {"Authorization": f"Bearer {settings.api_key}"} if settings.api_key else {}

    def health(self):
        try:
            return requests.get(f"{self.url}/v1/health", headers=self.headers, timeout=3).status_code == 200
        except requests.RequestException:
            return False

    def synthesize(self, text: str, audio: bytes, transcript: str, seed: int = 12345) -> bytes:
        # Avoid ambiguous stage-like dashes and unpronounced measurement symbols.
        spoken = text.replace('—', ', ')
        spoken = re.sub(r'(\d)\s*kg\b', r'\1 kilogramos', spoken)
        spoken = re.sub(r'(\d)\s*m\b', r'\1 metros', spoken)
        payload = {
            "text": spoken, "reference_id": None,
            "references": [{"audio": base64.b64encode(audio).decode("ascii"), "text": transcript}],
            "format": "wav", "streaming": False, "chunk_length": 100,
            "max_new_tokens": 560, "top_p": 0.82, "temperature": 0.60,
            "repetition_penalty": 1.03, "seed": seed, "use_memory_cache": "on" if self.background else "off",
        }
        try:
            result = requests.post(f"{self.url}/v1/tts", headers=self.headers, json=payload, timeout=(5, 300))
        except requests.RequestException as exc:
            raise RuntimeError("No se pudo conectar con el motor de voz. Comprueba que la API esté encendida.") from exc
        if result.status_code != 200:
            raise RuntimeError(f"El motor de voz devolvió un error ({result.status_code}). Revisa su registro y vuelve a intentar.")
        try:
            info = sf.info(io.BytesIO(result.content))
            if info.frames == 0 or info.format != "WAV":
                raise ValueError("empty or non-WAV")
        except Exception as exc:
            raise RuntimeError("El motor no devolvió un WAV válido.") from exc
        return result.content


class Studio:
    def __init__(self, settings: Settings, engine=None):
        self.settings = settings
        self.verifier = None
        self.data = settings.data_dir.resolve()
        for subdir in ("jobs", "voices", "tmp"):
            (self.data / subdir).mkdir(parents=True, exist_ok=True)
        self.secret = self._secret_file("session-secret.txt")
        self.access_code = settings.access_code or self._secret_file("access-code.txt")
        self.engine = engine or Engine(settings)
        self.lock = threading.RLock()
        self.jobs = {}
        self.voices = {}
        self.pending = queue.Queue()
        self.stop = threading.Event()
        self.worker = None
        self.maintenance = None
        for path in (self.data / "jobs").glob("*/job.json"):
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
                if job["status"] not in TERMINAL:
                    job.update(status="error", error="El estudio se reinició. Vuelve a generar el audio.")
                self.jobs[job["id"]] = job
                self._save(job)
            except (ValueError, KeyError, OSError):
                log.warning("Skipped unreadable job metadata: %s", path.name)
        for path in (self.data / "voices").glob("*/voice.json"):
            try:
                voice = json.loads(path.read_text(encoding="utf-8"))
                self.voices[voice["id"]] = voice
            except (ValueError, KeyError, OSError):
                log.warning("Skipped unreadable voice metadata")
        self.cleanup()

    def _secret_file(self, name):
        path = self.data / name
        if not path.exists():
            path.write_text(secrets.token_urlsafe(24), encoding="utf-8")
            path.chmod(0o600)
        return path.read_text(encoding="utf-8").strip()

    def start(self):
        self.worker = threading.Thread(target=self._work, name="studio-worker", daemon=True)
        self.worker.start()
        self.maintenance = threading.Thread(target=self._maintain, name="studio-cleanup", daemon=True)
        self.maintenance.start()

    def close(self):
        self.stop.set()
        self.pending.put(None)
        if self.worker:
            self.worker.join(timeout=310)
        if self.maintenance:
            self.maintenance.join(timeout=5)
        if self.verifier:
            self.verifier.close()

    def _maintain(self):
        while not self.stop.wait(self.settings.cleanup_interval_seconds):
            try:
                self.cleanup()
            except OSError:
                log.exception("Could not clean expired Studio files; will retry")

    def cleanup(self):
        cutoff = time.time() - self.settings.retention_days * 86400
        with self.lock:
            for key, job in list(self.jobs.items()):
                if job["status"] in TERMINAL and job["created_at"] < cutoff:
                    shutil.rmtree(self.data / "jobs" / key)
                    del self.jobs[key]

    def clear_session_results(self, owner):
        with self.lock:
            for key, job in list(self.jobs.items()):
                if job["owner"] == owner and job["status"] in TERMINAL:
                    shutil.rmtree(self.data / "jobs" / key)
                    del self.jobs[key]

    def list_voices(self, owner):
        with self.lock:
            return self._list_voices(owner)

    def _list_voices(self, owner):
        local = []
        if self.settings.training_dir.is_dir():
            for path in sorted(self.settings.training_dir.iterdir()):
                if path.is_dir() and not path.is_symlink():
                    try:
                        find_reference_assets(path)
                    except (ValueError, FileNotFoundError):
                        continue
                    key = f"local:{path.name}"
                    override = self.voices.get(key, {})
                    if not override.get("deleted"):
                        local.append({"id": key, "name": override.get("name", path.name.replace("_", " ").capitalize()), "source": "local"})
        with self.lock:
            uploaded = [{"id": v["id"], "name": v["name"], "source": "uploaded"} for v in self.voices.values() if not v["id"].startswith("local:") and not v.get("deleted")]
        return local + uploaded

    def voice_assets(self, owner, voice_id):
        with self.lock:
            if voice_id not in {v["id"] for v in self.list_voices(owner)}:
                raise KeyError("Voz no encontrada")
            metadata = self.voices.get(voice_id, {})
            path = self._voice_path(voice_id)
            if voice_id.startswith("local:"):
                audio, text = find_reference_assets(self.settings.training_dir / voice_id[6:])
                blob, transcript = audio.read_bytes(), text.read_text(encoding="utf-8-sig").strip()
            else:
                blob = (path / metadata.get("audio_file", "audio.wav")).read_bytes()
                transcript = (path / "text.txt").read_text(encoding="utf-8") if "text" not in metadata else metadata["text"]
            if metadata.get("audio_file"):
                blob = (path / metadata["audio_file"]).read_bytes()
            return blob, metadata.get("text", transcript)

    def _voice_path(self, voice_id):
        folder = "local-" + hashlib.sha256(voice_id.encode()).hexdigest() if voice_id.startswith("local:") else voice_id
        return self.data / "voices" / folder

    def voice_detail(self, owner, voice_id):
        with self.lock:
            voice = next((v for v in self.list_voices(owner) if v["id"] == voice_id), None)
            if voice is None:
                raise KeyError(voice_id)
            return {**voice, "text": self.voice_assets(owner, voice_id)[1]}

    def _editable_voice(self, owner, voice_id):
        detail = self.voice_detail(owner, voice_id)
        if any(j.get("voice_id") == voice_id and j["status"] not in TERMINAL for j in self.jobs.values()):
            raise RuntimeError("Espera a que terminen los trabajos que usan esta voz.")
        return detail

    def _save_voice(self, voice):
        path = self._voice_path(voice["id"])
        path.mkdir(exist_ok=True)
        temporary = path / "voice.tmp"
        temporary.write_text(json.dumps(voice, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path / "voice.json")
        self.voices[voice["id"]] = voice

    def update_voice(self, owner, voice_id, name, transcript, blob=None):
        normalized = self._validated_audio(blob) if blob is not None else None
        with self.lock:
            detail = self._editable_voice(owner, voice_id)
            voice = {**self.voices.get(voice_id, {}), "id": voice_id, "name": name, "text": transcript, "created_at": self.voices.get(voice_id, {}).get("created_at", time.time())}
            path = self._voice_path(voice_id)
            path.mkdir(exist_ok=True)
            if normalized is not None:
                filename = f"audio-{uuid4().hex}.wav"
                (path / filename).write_bytes(normalized)
                voice["audio_file"] = filename
            self._save_voice(voice)
            # Metadata is committed before obsolete replacement files are removed.
            for old in path.glob("audio-*.wav"):
                if old.name != voice.get("audio_file"):
                    old.unlink(missing_ok=True)
            return {"id": voice_id, "name": name, "source": detail["source"]}

    def delete_voice(self, owner, voice_id):
        with self.lock:
            self._editable_voice(owner, voice_id)
            path = self._voice_path(voice_id)
            if voice_id.startswith("local:"):
                self._save_voice({"id": voice_id, "deleted": True, "created_at": time.time()})
                for old in path.glob("audio-*.wav"):
                    old.unlink(missing_ok=True)
            else:
                shutil.rmtree(path)
                del self.voices[voice_id]
            return {"ok": True}

    @staticmethod
    def _validated_audio(blob):
        if len(blob) > 10 * 1024 * 1024:
            raise ValueError("El audio debe pesar como máximo 10 MB.")
        try:
            info = sf.info(io.BytesIO(blob))
            if not 1 <= info.duration <= 60 or info.channels > 2 or info.samplerate > 192000:
                raise ValueError("duration or channels")
            audio, rate = sf.read(io.BytesIO(blob), dtype="float32", always_2d=True)
            output = io.BytesIO()
            sf.write(output, audio, rate, format="WAV", subtype="PCM_16")
            return output.getvalue()
        except Exception as exc:
            raise ValueError("Usa un audio válido de 1 a 60 segundos, mono o estéreo (WAV, MP3, FLAC u OGG).") from exc

    def add_voice(self, owner, name, transcript, blob):
        normalized = self._validated_audio(blob)
        with self.lock:
            voice_id = uuid4().hex
            path = self.data / "voices" / voice_id
            path.mkdir()
            (path / "audio.wav").write_bytes(normalized)
            (path / "text.txt").write_text(transcript, encoding="utf-8")
            voice = {"id": voice_id, "name": name, "owner": owner, "created_at": time.time()}
            (path / "voice.json").write_text(json.dumps(voice, ensure_ascii=False), encoding="utf-8")
            self.voices[voice_id] = voice
        return {"id": voice_id, "name": name, "source": "uploaded"}

    def submit(self, owner, text, voice_id, kind, language="es"):
        # Resolve shared library IDs. No reference registration upstream.
        self.cleanup()
        with self.lock:
            self.voice_assets(owner, voice_id)
            active = [j for j in self.jobs.values() if j["status"] not in TERMINAL]
            if len(active) >= 32 or sum(j["owner"] == owner for j in active) >= 2:
                raise ValueError("La cola está llena. Espera a que termine uno de tus audios.")
            job = {
                "id": uuid4().hex, "owner": owner, "text": text, "voice_id": voice_id,
                "kind": kind, "language": language, "indicator": self._next_indicator(voice_id, language),
                "status": "queued", "progress": 0, "total": 0,
                "created_at": time.time(), "duration": None, "preview_content_seconds": None,
                "error": None, "cancel_requested": False,
                "text_hash": hashlib.sha256(text.encode()).hexdigest(),
                "preview_words": len(words(preview_parts(text)[0])),
            }
            self.jobs[job["id"]] = job
            if voice_id in self.voices:
                voice = self.voices[voice_id]
                voice["last_used_at"] = time.time()
                self._save_voice(voice)
            self._save(job)
            self.pending.put(job["id"])
            return self.public(job)

    def _save(self, job):
        path = self.data / "jobs" / job["id"]
        path.mkdir(exist_ok=True)
        temporary = path / "job.tmp"
        temporary.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path / "job.json")

    def _next_indicator(self, voice_id, language):
        counter_path = self.data / "job-code-counter.txt"
        try:
            current = int(counter_path.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            current = 0
        code = current + 1
        temporary = counter_path.with_suffix(".tmp")
        temporary.write_text(str(code), encoding="ascii")
        temporary.replace(counter_path)

        voice = self.voices.get(voice_id, {})
        voice_label = voice.get("name") or voice_id.partition(":")[2] or voice_id
        slug = re.sub(r"[^a-z0-9]+", "-", voice_label.lower()).strip("-") or "voz"
        language_code = {"es": "esp", "en": "eng", "ru": "rus"}[language]
        return f"{slug}-{language_code}-{code:04d}"

    def public(self, job):
        with self.lock:
            result = {key: value for key, value in job.items() if key not in {"owner", "cancel_requested"}}
            queued = sorted([j for j in self.jobs.values() if j["status"] == "queued"], key=lambda j: j["created_at"])
            result["queue_position"] = next((i + 1 for i, j in enumerate(queued) if j["id"] == job["id"]), 0)
            return result

    def get(self, owner, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if not job or job["owner"] != owner:
                raise KeyError("Audio no encontrado")
            return self.public(job)

    def list_jobs(self, owner):
        with self.lock:
            return [self.public(j) for j in sorted(self.jobs.values(), key=lambda j: j["created_at"], reverse=True) if j["owner"] == owner][:50]

    def cancel(self, owner, job_id):
        self.get(owner, job_id)
        with self.lock:
            job = self.jobs[job_id]
            if job["status"] not in TERMINAL:
                job["cancel_requested"] = True
                if job["status"] == "queued":
                    job["status"] = "cancelled"
                self._save(job)
            return self.public(job)

    def _work(self):
        while not self.stop.is_set():
            job_id = self.pending.get()
            if job_id is None:
                break
            with self.lock:
                job = self.jobs.get(job_id)
                if not job or job["status"] == "cancelled":
                    continue
                job["status"] = "running"
                self._save(job)
            try:
                self._generate(job)
            except InterruptedError:
                job['status'] = 'cancelled'
                if self.verifier:
                    self.verifier.close()
                    self.verifier = None
            except Exception as exc:
                log.exception("Studio job %s failed", job_id)
                with self.lock:
                    job.update(status="error", error=str(exc) if isinstance(exc, RuntimeError) else "No se pudo generar el audio. Comprueba la referencia y vuelve a intentar.")
            with self.lock:
                self._save(job)

    def _generate(self, job):
        generation_started = time.monotonic()
        if self.settings.verify_text and self.verifier is None:
            from studio.server.verification import TextVerifier
            self.verifier = TextVerifier(self.data)
        job['text_verification'] = 'checking' if self.settings.verify_text else 'not_requested'
        job['verification_retries'] = 0
        job['verification_events'] = 0
        job["engine_profile"] = "background" if self.settings.background else "standard"
        audio, transcript = self.voice_assets(job["owner"], job["voice_id"])
        if job["kind"] == "preview":
            content, suffix = preview_parts(job["text"])
            content_chunks = chunks_for(content)
            chunks = content_chunks + [suffix]
        else:
            content_chunks = []
            chunks = chunks_for(job["text"])
        with self.lock:
            job["total"] = len(chunks)
            self._save(job)
        blobs = []
        preview_seconds = 0
        for i, text in enumerate(chunks):
            if job["cancel_requested"] or self.stop.is_set():
                job["status"] = "cancelled"
                return
            if self.settings.verify_text:
                from studio.server.verification import synthesize_checked
                try:
                    blob, attempts = synthesize_checked(
                        self.engine, self.verifier, text, audio, transcript,
                        self.data / 'jobs' / job['id'] / 'verification' / f'{i + 1:04d}',
                        lambda: job['cancel_requested'] or self.stop.is_set())
                except RuntimeError:
                    job['text_verification'] = 'unconfirmed'
                    if self.verifier:
                        self.verifier.close()
                        self.verifier = None
                    raise
                job['verification_retries'] += len(attempts) - 1
                if attempts[-1].get('reason') == 'nonverbal_not_checked':
                    job['verification_events'] += 1
            else:
                blob = self.engine.synthesize(text, audio, transcript)
            # Validate fake/custom transports too, before reporting completion.
            info = sf.info(io.BytesIO(blob))
            if info.frames == 0:
                raise RuntimeError("El motor devolvió un audio vacío.")
            blobs.append(blob)
            if i < len(content_chunks):
                preview_seconds += info.duration
            with self.lock:
                job["progress"] = i + 1
                self._save(job)
        if job["cancel_requested"] or self.stop.is_set():
            job["status"] = "cancelled"
            return
        path = self.data / "jobs" / job["id"]
        write_narration_audio(blobs, chunks, path / "audio.wav", path / "segments")
        with self.lock:
            if self.settings.verify_text:
                job['text_verification'] = 'matched_asr'
            job.update(status="done", duration=round(sf.info(path / "audio.wav").duration, 2), generation_seconds=round(time.monotonic() - generation_started, 3))
            if content_chunks:
                job["preview_content_seconds"] = round(preview_seconds, 2)
