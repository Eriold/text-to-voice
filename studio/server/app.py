import hashlib
import hmac
import secrets
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, HTTPException, UploadFile, File, Form, Depends
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from typing import Literal

from studio.server.domain import MAX_TEXT, estimate, words
from studio.server.service import ROOT, Studio

COOKIE = "fish_studio_session"


class Login(BaseModel):
    password: str = Field(max_length=256)


class TextInput(BaseModel):
    text: str = Field(max_length=MAX_TEXT)
    preview_id: str | None = None
    voice_id: str | None = None


class JobInput(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TEXT)
    voice_id: str = Field(min_length=1, max_length=200)
    kind: Literal["preview", "full"]
    language: Literal["es", "en", "ru"] = "es"

    @field_validator("text")
    @classmethod
    def nonempty(cls, value):
        if not words(value):
            raise ValueError("Escribe un texto para narrar.")
        return value.strip()


def create_app(studio: Studio):
    @asynccontextmanager
    async def lifespan(app):
        studio.start()
        yield
        studio.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    attempts = {}

    def owner(request: Request):
        cookie = request.cookies.get(COOKIE, "")
        try:
            session, timestamp, signature = cookie.split(".")
            expected = hmac.new(studio.secret.encode(), f"{session}.{timestamp}".encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(signature, expected) or not 0 <= time.time() - int(timestamp) < 7 * 86400:
                raise ValueError()
            return session
        except (ValueError, TypeError):
            raise HTTPException(401, "Introduce la clave de acceso al estudio.")

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.headers.get("host"):
                return JSONResponse({"detail": "Origen no permitido."}, status_code=403)
            # Buffer with an actual byte limit before multipart parsing can spool.
            data = bytearray()
            async for chunk in request.stream():
                data.extend(chunk)
                if len(data) > 11 * 1024 * 1024:
                    return JSONResponse({"detail": "La solicitud supera el máximo de 10 MB de audio."}, status_code=413)
            request._body = bytes(data)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if request.url.path.startswith("/studio-api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(KeyError)
    async def not_found(request, exc):
        return JSONResponse({"detail": "No encontrado."}, status_code=404)

    @app.post("/studio-api/login")
    def login(body: Login, request: Request):
        key = request.client.host if request.client else "local"
        now = time.time()
        recent = [t for t in attempts.get(key, []) if now - t < 60]
        attempts[key] = recent
        if len(recent) >= 10:
            raise HTTPException(429, "Demasiados intentos. Espera un minuto.")
        if not secrets.compare_digest(body.password.encode(), studio.access_code.encode()):
            recent.append(now)
            raise HTTPException(401, "La clave no es correcta.")
        try:
            session = owner(request)
        except HTTPException:
            session = secrets.token_hex(24)
        value = f"{session}.{int(now)}"
        signature = hmac.new(studio.secret.encode(), value.encode(), hashlib.sha256).hexdigest()
        response = JSONResponse({"ok": True})
        response.set_cookie(COOKIE, f"{value}.{signature}", httponly=True, samesite="strict", secure=studio.settings.secure_cookie, max_age=7 * 86400)
        return response

    @app.post("/studio-api/logout")
    def logout(user=Depends(owner)):
        studio.clear_session_results(user)
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE)
        return response

    @app.get("/studio-api/session")
    def session(user=Depends(owner)):
        return {"authenticated": True, "max_characters": MAX_TEXT}

    @app.get("/studio-api/health")
    def health(user=Depends(owner)):
        return {"online": studio.engine.health(), "profile": "background" if studio.settings.background else "standard"}

    @app.get("/studio-api/voices")
    def voices(user=Depends(owner)):
        return studio.list_voices(user)

    @app.post("/studio-api/voices", status_code=201)
    async def upload(audio: UploadFile = File(...), name: str = Form(...), text: str = Form(...), user=Depends(owner)):
        try:
            if not 1 <= len(name.strip()) <= 80 or not 1 <= len(text.strip()) <= 4000:
                raise ValueError("Indica un nombre de hasta 80 caracteres y la transcripción (máximo 4000).")
            blob = await audio.read(10 * 1024 * 1024 + 1)
            return studio.add_voice(user, name.strip(), text.strip(), blob)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            await audio.close()

    @app.get("/studio-api/voices/{voice_id}")
    def voice_detail(voice_id: str, user=Depends(owner)):
        return studio.voice_detail(user, voice_id)

    @app.put("/studio-api/voices/{voice_id}")
    async def edit_voice(voice_id: str, name: str = Form(...), text: str = Form(...), audio: UploadFile | None = File(None), user=Depends(owner)):
        try:
            if not 1 <= len(name.strip()) <= 80 or not 1 <= len(text.strip()) <= 4000:
                raise ValueError("Indica un nombre de hasta 80 caracteres y la transcripción (máximo 4000).")
            blob = await audio.read(10 * 1024 * 1024 + 1) if audio else None
            return studio.update_voice(user, voice_id, name.strip(), text.strip(), blob)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(409, str(exc)) from exc
        finally:
            if audio:
                await audio.close()

    @app.delete("/studio-api/voices/{voice_id}")
    def delete_voice(voice_id: str, user=Depends(owner)):
        try:
            return studio.delete_voice(user, voice_id)
        except RuntimeError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/studio-api/estimate")
    def duration(body: TextInput, user=Depends(owner)):
        rate = None
        if body.preview_id:
            preview = studio.get(user, body.preview_id)
            if preview["kind"] == "preview" and preview["status"] == "done" and preview["text"] == body.text.strip() and preview["voice_id"] == body.voice_id:
                rate = preview["preview_content_seconds"] / max(1, preview["preview_words"])
        return estimate(body.text, rate)

    @app.get("/studio-api/jobs")
    def jobs(user=Depends(owner)):
        return studio.list_jobs(user)

    @app.post("/studio-api/jobs", status_code=202)
    def submit(body: JobInput, user=Depends(owner)):
        try:
            return studio.submit(user, body.text, body.voice_id, body.kind, body.language)
        except ValueError as exc:
            raise HTTPException(429, str(exc)) from exc

    @app.get("/studio-api/jobs/{job_id}")
    def job(job_id: str, user=Depends(owner)):
        return studio.get(user, job_id)

    @app.delete("/studio-api/jobs/{job_id}")
    def cancel(job_id: str, user=Depends(owner)):
        return studio.cancel(user, job_id)

    @app.get("/studio-api/jobs/{job_id}/audio")
    def audio(job_id: str, download: bool = False, user=Depends(owner)):
        job = studio.get(user, job_id)
        if job["status"] != "done":
            raise HTTPException(409, "Este audio todavía no está disponible.")
        path = studio.data / "jobs" / job_id / "audio.wav"
        if not path.is_file():
            raise HTTPException(404, "El archivo ya no está disponible.")
        indicator = job.get("indicator") or f"narracion-{job_id[:8]}"
        filename = f"{indicator}.wav"
        return FileResponse(path, media_type="audio/wav", filename=filename, content_disposition_type="attachment" if download else "inline")

    dist = ROOT / "studio/web/dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app
