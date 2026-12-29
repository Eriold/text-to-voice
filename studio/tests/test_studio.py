import base64
import io
import tempfile
import threading
import time
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from studio.server.domain import estimate, preview_parts
from studio.server.service import ROOT, Studio, Settings
from studio.server.app import create_app


def wav(seconds=1):
    f = io.BytesIO()
    sf.write(f, np.zeros(8000 * seconds), 8000, format="WAV")
    return f.getvalue()


class FakeEngine:
    def __init__(self):
        self.calls = []
        self.active = 0
        self.peak = 0
        self.fail = False

    def health(self):
        return not self.fail

    def synthesize(self, text, audio, transcript):
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            self.calls.append(text)
            time.sleep(0.02)
            if self.fail:
                raise RuntimeError("Motor no disponible")
            return wav()
        finally:
            self.active -= 1


class DomainTests(unittest.TestCase):
    def test_second_studio_instance_cannot_share_data(self):
        from studio import run
        scratch = ROOT / "studio/.data/tmp"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            first = run.acquire_instance(Path(directory))
            try:
                with self.assertRaises(RuntimeError):
                    run.acquire_instance(Path(directory))
            finally:
                first.close()
            run.acquire_instance(Path(directory)).close()

    def test_preview_uses_30_words_and_separate_suffix(self):
        text = " ".join(f"palabra{i}" for i in range(45))
        content, suffix = preview_parts(text)
        self.assertEqual(len(content.split()), 30)
        self.assertEqual(suffix, "Esto es un ejemplo")
        self.assertNotIn("palabra30", content)

    def test_short_preview_and_empty(self):
        self.assertEqual(preview_parts(" Hola mundo ")[0], "Hola mundo")
        with self.assertRaises(ValueError):
            preview_parts(" \n ")

    def test_estimate_is_audio_duration_with_range(self):
        result = estimate(" ".join(["hola"] * 150))
        self.assertEqual(result["words"], 150)
        self.assertGreaterEqual(result["seconds"], 60)
        self.assertLess(result["lower_seconds"], result["seconds"])
        self.assertGreater(result["upper_seconds"], result["seconds"])
        self.assertEqual(estimate("")["seconds"], 0)


class AppTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / "studio/.data/tmp"
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        root = Path(self.temp.name)
        voice = root / "training" / "neutra"
        voice.mkdir(parents=True)
        (voice / "voice.wav").write_bytes(wav())
        (voice / "text.txt").write_text("Una referencia de prueba", encoding="utf-8")
        self.engine = FakeEngine()
        self.settings = Settings(data_dir=root / "data", training_dir=root / "training", access_code="test-password", cleanup_interval_seconds=0.05)
        self.studio = Studio(self.settings, engine=self.engine)
        self.client = TestClient(create_app(self.studio))
        self.client.__enter__()
        self.login()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.temp.cleanup()

    def login(self):
        self.assertEqual(self.client.post("/studio-api/login", json={"password": "test-password"}).status_code, 200)

    def test_json_newlines_reach_engine_for_full_and_preview(self):
        text = '(sad) Primera línea\nSegunda línea\n\n(whispering) Tercera línea'
        for kind in ('full', 'preview'):
            self.engine.calls.clear()
            response = self.submit(text=text, kind=kind)
            self.assertEqual(response.status_code, 202)
            job = self.wait(response.json()['id'])
            self.assertEqual(job['status'], 'done')
            self.assertEqual(job['text'], text)
            self.assertEqual(self.engine.calls[:3], [
                '(sad) Primera línea\n', 'Segunda línea\n\n', '(whispering) Tercera línea'])

    def test_verified_job_retries_and_labels_only_matched_result(self):
        from studio.tests.test_verification import wav as voiced_wav
        class Verifier:
            calls = 0
            def check(self, path, text, cancelled):
                self.calls += 1
                return {'matched': self.calls > 1, 'transcript': text if self.calls > 1 else 'Parcial'}
            def close(self): pass
        self.settings.verify_text = True
        self.studio.verifier = Verifier()
        self.engine.synthesize = lambda *args, **kwargs: voiced_wav()
        response = self.submit(text='Todo el texto debe estar presente.')
        result = self.wait(response.json()['id'])
        self.assertEqual(result['status'], 'done')
        self.assertEqual(result['text_verification'], 'matched_asr')
        self.assertEqual(result['verification_retries'], 1)

    def test_verification_failure_never_exposes_complete_audio(self):
        from studio.tests.test_verification import wav as voiced_wav
        class Verifier:
            def check(self, path, text, cancelled): return {'matched': False, 'transcript': 'Parcial'}
            def close(self): pass
        self.settings.verify_text = True
        self.studio.verifier = Verifier()
        self.engine.synthesize = lambda *args, **kwargs: voiced_wav()
        response = self.submit(text='Todo el texto debe estar presente.')
        job_id = response.json()['id']
        result = self.wait(job_id)
        self.assertEqual(result['status'], 'error')
        self.assertEqual(result['text_verification'], 'unconfirmed')
        self.assertNotEqual(self.client.get(f'/studio-api/jobs/{job_id}/audio').status_code, 200)

    def submit(self, text="Hola, esta es una prueba.", kind="full", voice_id="local:neutra"):
        return self.client.post("/studio-api/jobs", json={"text": text, "kind": kind, "voice_id": voice_id})

    def wait(self, job_id):
        for _ in range(150):
            job = self.client.get(f"/studio-api/jobs/{job_id}").json()
            if job["status"] in {"done", "error", "cancelled"}:
                return job
            time.sleep(0.02)
        self.fail("Job never completed")

    def test_requires_login_and_rejects_bad_password(self):
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/studio-api/jobs").status_code, 401)
        self.assertEqual(self.client.post("/studio-api/login", json={"password": "wrong"}).status_code, 401)

    def test_preview_and_full_download_without_suffix_leak(self):
        text = " ".join(["hola"] * 35)
        preview = self.submit(text, "preview").json()
        result = self.wait(preview["id"])
        self.assertEqual(result["status"], "done")
        self.assertGreater(result["preview_content_seconds"], 0)
        self.assertEqual(self.engine.calls[-1], "Esto es un ejemplo")
        before = len(self.engine.calls)
        full = self.wait(self.submit(text).json()["id"])
        self.assertEqual(full["status"], "done")
        self.assertGreater(full["generation_seconds"], 0)
        self.assertEqual(full["engine_profile"], "standard")
        self.assertNotIn("Esto es un ejemplo", self.engine.calls[before:])
        response = self.client.get(f"/studio-api/jobs/{full['id']}/audio?download=1")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"RIFF"))
        self.assertIn("attachment", response.headers["content-disposition"])

    def test_other_session_cannot_access_jobs_or_audio(self):
        job = self.wait(self.submit().json()["id"])
        self.client.cookies.clear()
        self.login()
        self.assertEqual(self.client.get(f"/studio-api/jobs/{job['id']}").status_code, 404)
        self.assertEqual(self.client.get(f"/studio-api/jobs/{job['id']}/audio").status_code, 404)
        self.assertEqual(self.client.get("/studio-api/jobs").json(), [])

    def test_upload_is_shared_and_invalid_audio_rejected(self):
        bad = self.client.post("/studio-api/voices", data={"name": "Voz", "text": "Hola"}, files={"audio": ("bad.wav", b"invalid", "audio/wav")})
        self.assertEqual(bad.status_code, 422)
        good = self.client.post("/studio-api/voices", data={"name": "Mi voz", "text": "Hola"}, files={"audio": ("../../voice.wav", wav(), "audio/wav")})
        self.assertEqual(good.status_code, 201)
        voice_id = good.json()["id"]
        self.assertEqual(self.wait(self.submit(voice_id=voice_id).json()["id"])["status"], "done")
        self.client.cookies.clear()
        self.login()
        self.assertEqual(self.submit(voice_id=voice_id).status_code, 202)

    def test_shared_voice_edit_delete_and_restart(self):
        voice = self.client.post('/studio-api/voices', data={'name': 'Antes', 'text': 'Hola'}, files={'audio': ('voice.wav', wav(), 'audio/wav')}).json()
        key = voice['id']
        self.client.cookies.clear()
        self.login()
        self.assertEqual(self.client.get(f'/studio-api/voices/{key}').json()['text'], 'Hola')
        changed = self.client.put(f'/studio-api/voices/{key}', data={'name': 'Después', 'text': 'Otra referencia'}, files={'audio': ('new.wav', wav(2), 'audio/wav')})
        self.assertEqual(changed.status_code, 200)
        restored = Studio(self.settings, engine=self.engine)
        self.assertEqual(next(v for v in restored.list_voices('other') if v['id'] == key)['name'], 'Después')
        audio, transcript = restored.voice_assets('other', key)
        self.assertEqual(transcript, 'Otra referencia')
        self.assertAlmostEqual(sf.info(io.BytesIO(audio)).duration, 2)
        self.assertEqual(self.client.delete(f'/studio-api/voices/{key}').status_code, 200)
        self.assertEqual(self.submit(voice_id=key).status_code, 404)

    def test_invalid_voice_edit_keeps_reference_and_finished_audio(self):
        key = self.client.post('/studio-api/voices', data={'name': 'Original', 'text': 'Hola'}, files={'audio': ('voice.wav', wav(), 'audio/wav')}).json()['id']
        job = self.wait(self.submit(voice_id=key).json()['id'])
        bad = self.client.put(f'/studio-api/voices/{key}', data={'name': 'Cambio', 'text': 'Nuevo'}, files={'audio': ('bad.wav', b'invalid', 'audio/wav')})
        self.assertEqual(bad.status_code, 422)
        self.assertEqual(self.client.get(f'/studio-api/voices/{key}').json()['name'], 'Original')
        self.assertEqual(self.client.delete(f'/studio-api/voices/{key}').status_code, 200)
        self.assertEqual(self.client.get(f"/studio-api/jobs/{job['id']}/audio").status_code, 200)
        restored = Studio(self.settings, engine=self.engine)
        self.assertNotIn(key, {v['id'] for v in restored.list_voices('other')})
        self.client.cookies.clear()
        self.assertEqual(self.client.delete('/studio-api/voices/local:neutra').status_code, 401)
        self.assertEqual(self.client.put('/studio-api/voices/local:neutra', data={'name': 'Nuevo', 'text': 'Hola'}).status_code, 401)

    def test_local_voice_edit_delete_preserves_original_files(self):
        key = 'local:neutra'
        self.assertEqual(self.client.put('/studio-api/voices/' + key, data={'name': 'Narrador', 'text': 'Nueva referencia'}).status_code, 200)
        self.assertEqual(self.studio.voice_assets('other', key)[1], 'Nueva referencia')
        self.assertEqual(self.client.delete('/studio-api/voices/' + key).status_code, 200)
        self.assertTrue((self.settings.training_dir / 'neutra' / 'voice.wav').exists())
        restored = Studio(self.settings, engine=self.engine)
        self.assertNotIn(key, {v['id'] for v in restored.list_voices('other')})

    def test_active_voice_cannot_be_edited_or_deleted(self):
        with self.studio.lock:
            self.studio.jobs['busy'] = {'id': 'busy', 'status': 'queued', 'voice_id': 'local:neutra'}
        for method in ('put', 'delete'):
            response = getattr(self.client, method)('/studio-api/voices/local:neutra', **({'data': {'name': 'Nuevo', 'text': 'Hola'}} if method == 'put' else {}))
            self.assertEqual(response.status_code, 409)
        del self.studio.jobs['busy']

    def test_one_day_cleanup_preserves_references_and_active_jobs(self):
        self.assertEqual(self.settings.retention_days, 1)
        done = self.wait(self.submit().json()['id'])
        with self.studio.lock:
            self.studio.jobs[done['id']]['created_at'] = time.time() - 25 * 3600
            self.studio.jobs['active'] = {'id': 'active', 'status': 'queued', 'created_at': time.time() - 25 * 3600}
            self.studio.cleanup()
            self.assertNotIn(done['id'], self.studio.jobs)
            self.assertIn('active', self.studio.jobs)
            del self.studio.jobs['active']
        self.assertTrue(self.studio.list_voices('other'))

    def test_logout_deletes_finished_results_but_keeps_shared_voices(self):
        key = self.client.post('/studio-api/voices', data={'name': 'Permanente', 'text': 'Hola'}, files={'audio': ('voice.wav', wav(), 'audio/wav')}).json()['id']
        done = self.wait(self.submit(voice_id=key).json()['id'])
        self.assertEqual(self.client.post('/studio-api/logout').status_code, 200)
        self.assertFalse((self.studio.data / 'jobs' / done['id']).exists())
        self.login()
        self.assertEqual(self.client.get('/studio-api/jobs').json(), [])
        self.assertIn(key, {v['id'] for v in self.client.get('/studio-api/voices').json()})

    def test_validation_and_origin(self):
        self.assertEqual(self.submit(" ").status_code, 422)
        self.assertEqual(self.submit("x" * 20001).status_code, 422)
        self.assertEqual(self.submit(voice_id="../../secret").status_code, 404)
        response = self.client.post("/studio-api/jobs", headers={"origin": "https://evil.example"}, json={"text": "Hola", "kind": "full", "voice_id": "local:neutra"})
        self.assertEqual(response.status_code, 403)

    def test_serial_worker_and_error_recovery(self):
        a = self.submit().json()["id"]
        b = self.submit().json()["id"]
        self.assertEqual(self.wait(a)["status"], "done")
        self.assertEqual(self.wait(b)["status"], "done")
        self.assertEqual(self.engine.peak, 1)
        self.engine.fail = True
        failed = self.wait(self.submit().json()["id"])
        self.assertEqual(failed["status"], "error")
        self.assertEqual(self.client.get(f"/studio-api/jobs/{failed['id']}/audio").status_code, 409)
        self.engine.fail = False
        self.assertEqual(self.wait(self.submit().json()["id"])["status"], "done")

    def test_cancel_and_restart_state(self):
        original = self.engine.synthesize
        gate = threading.Event()
        def blocking(*args):
            gate.wait(2)
            return original(*args)
        self.engine.synthesize = blocking
        a = self.submit().json()["id"]
        b = self.submit().json()["id"]
        self.assertEqual(self.client.delete(f"/studio-api/jobs/{b}").status_code, 200)
        gate.set()
        self.assertEqual(self.wait(a)["status"], "done")
        self.assertEqual(self.wait(b)["status"], "cancelled")

    def test_expired_jobs_removed_but_shared_voices_persist(self):
        uploaded = self.client.post("/studio-api/voices", data={"name": "Temporal", "text": "Hola"}, files={"audio": ("voice.wav", wav(), "audio/wav")}).json()
        job = self.wait(self.submit().json()["id"])
        expired = time.time() - 8 * 86400
        with self.studio.lock:
            self.studio.jobs[job["id"]]["created_at"] = expired
            self.studio.voices[uploaded["id"]]["created_at"] = expired
            self.studio.voices[uploaded["id"]]["last_used_at"] = expired
        for _ in range(30):
            if not (self.studio.data / "voices" / uploaded["id"]).exists():
                break
            time.sleep(0.02)
        self.assertFalse((self.studio.data / "jobs" / job["id"]).exists())
        self.assertTrue((self.studio.data / "voices" / uploaded["id"]).exists())
        self.assertEqual(self.client.get(f"/studio-api/jobs/{job['id']}/audio").status_code, 404)

    def test_restart_marks_unfinished_jobs_and_preserves_finished_and_sessions(self):
        done = self.wait(self.submit().json()["id"])
        with self.studio.lock:
            unfinished = dict(self.studio.jobs[done["id"]])
            unfinished.update(id="a" * 32, status="running")
            self.studio._save(unfinished)
        restarted = Studio(self.settings, engine=FakeEngine())
        with TestClient(create_app(restarted)) as client:
            client.cookies.update(self.client.cookies)
            self.assertEqual(client.get(f"/studio-api/jobs/{done['id']}").json()["status"], "done")
            self.assertEqual(client.get(f"/studio-api/jobs/{unfinished['id']}").json()["status"], "error")
            self.assertEqual(client.get(f"/studio-api/jobs/{done['id']}/audio").status_code, 200)
            self.assertEqual(restarted.engine.calls, [])

    def test_calibration_cannot_cross_text_voice_or_owner(self):
        text = "Hola mundo. Esta es una prueba de voz."
        preview = self.wait(self.submit(text, "preview").json()["id"])
        payload = {"text": text, "voice_id": "local:neutra", "preview_id": preview["id"]}
        self.assertTrue(self.client.post("/studio-api/estimate", json=payload).json()["calibrated"])
        self.assertFalse(self.client.post("/studio-api/estimate", json={**payload, "text": "Texto cambiado"}).json()["calibrated"])
        self.assertFalse(self.client.post("/studio-api/estimate", json={**payload, "voice_id": "other"}).json()["calibrated"])
        self.client.cookies.clear()
        self.login()
        self.assertEqual(self.client.post("/studio-api/estimate", json=payload).status_code, 404)

    def test_large_upload_rejected_before_parsing(self):
        response = self.client.post("/studio-api/voices", content=b"x" * (11 * 1024 * 1024 + 1))
        self.assertEqual(response.status_code, 413)

    def test_audio_range_request(self):
        job = self.wait(self.submit().json()["id"])
        response = self.client.get(f"/studio-api/jobs/{job['id']}/audio", headers={"Range": "bytes=0-43"})
        self.assertEqual(response.status_code, 206)
        self.assertEqual(len(response.content), 44)
        self.assertTrue(response.content.startswith(b"RIFF"))

    def test_corrupt_audio_is_error_not_downloadable(self):
        self.engine.synthesize = lambda *args: b"not a wav"
        job = self.wait(self.submit().json()["id"])
        self.assertEqual(job["status"], "error")
        self.assertEqual(self.client.get(f"/studio-api/jobs/{job['id']}/audio").status_code, 409)

    def test_global_and_session_queue_limits(self):
        with self.studio.lock:
            template = {"status": "queued", "created_at": time.time(), "owner": "someone"}
            for i in range(32):
                self.studio.jobs[str(i)] = {**template, "id": str(i)}
        self.assertEqual(self.submit().status_code, 429)
        with self.studio.lock:
            self.studio.jobs.clear()

    def test_cookie_tampering_and_login_rate_limit(self):
        self.client.cookies.clear()
        self.client.cookies.set("fish_studio_session", "forged.0.invalid")
        self.assertEqual(self.client.get("/studio-api/session").status_code, 401)
        for _ in range(10):
            self.assertEqual(self.client.post("/studio-api/login", json={"password": "wrong"}).status_code, 401)
        self.assertEqual(self.client.post("/studio-api/login", json={"password": "wrong"}).status_code, 429)


if __name__ == "__main__":
    unittest.main()
