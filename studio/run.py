"""Run the optional Studio, optionally starting an owned local API process."""
import argparse
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from studio.server.service import ROOT, Settings, Studio


def acquire_instance(data_dir: Path):
    """Protect persisted jobs before loading/recovering them (Linux/WSL)."""
    import fcntl
    data_dir.mkdir(parents=True, exist_ok=True)
    handle = (data_dir / "studio.lock").open("a+")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        handle.close()
        raise RuntimeError("Studio ya está ejecutándose con estos datos. Usa la ventana existente.") from exc
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


def main():
    parser = argparse.ArgumentParser(description="Fish Speech Studio (API original independiente)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--api-url", default=os.environ.get("FISH_API_URL", "http://127.0.0.1:8080"))
    parser.add_argument("--start-engine", action="store_true", help="Arranca una API local solo si no hay una escuchando.")
    parser.add_argument("--model-dir", type=Path, default=Path(os.environ.get("FISH_MODEL_DIR", ROOT / "checkpoints/openaudio-s1-mini")))
    parser.add_argument("--secure-cookie", action="store_true", help="Activar al servir exclusivamente por HTTPS.")
    parser.add_argument("--background", action="store_true", help="Perfil experimental compilado con pausas y prioridad reducida.")
    parser.add_argument('--verify-text', action='store_true', help='Comprobar texto con ASR local y reintentar fragmentos discrepantes.')
    args = parser.parse_args()
    if args.background and not args.start_engine:
        parser.error("--background requiere --start-engine; no se aplica sobre una API ajena.")
    if not (ROOT / "studio/web/dist/index.html").is_file():
        parser.error("Falta el frontend. Ejecuta pnpm install y pnpm build en studio/web.")
    settings = Settings(api_url=args.api_url, api_key=os.environ.get("FISH_API_KEY", ""), access_code=os.environ.get("STUDIO_ACCESS_CODE", ""), secure_cookie=args.secure_cookie, background=args.background, verify_text=args.verify_text)
    instance = acquire_instance(settings.data_dir)
    try:
        studio = Studio(settings)
    except Exception:
        instance.close()
        raise
    tempfile.tempdir = str(studio.data / "tmp")
    child = None
    logfile = None

    def stop(signum, frame):
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, stop)
    try:
        if args.start_engine:
            upstream = urlsplit(args.api_url)
            if upstream.hostname not in {"127.0.0.1", "localhost"}:
                parser.error("--start-engine solo es válido para una API local.")
            port = upstream.port or 8080
            with socket.socket() as probe:
                probe.settimeout(1)
                listening = probe.connect_ex(("127.0.0.1", port)) == 0
            if listening and args.background:
                raise RuntimeError("El perfil en segundo plano necesita iniciar su propio motor. Cierra la API existente y vuelve a iniciar Studio; no se cambió ese proceso.")
            if not listening:
                model = args.model_dir.expanduser().resolve()
                if not all((model / name).is_file() for name in ("model.pth", "codec.pth")):
                    parser.error(f"Faltan los pesos en {model}; indica --model-dir.")
                cache = studio.data / "cache"
                cache.mkdir(exist_ok=True)
                env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": str(studio.data / "tmp"), "XDG_CACHE_HOME": str(cache), "HF_HOME": str(cache / "huggingface"), "TORCH_HOME": str(cache / "torch"), "MPLCONFIGDIR": str(cache / "matplotlib"), "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"}
                if args.background:
                    env.update(OMP_NUM_THREADS="2", MKL_NUM_THREADS="2", TORCHINDUCTOR_COMPILE_THREADS="2", TORCHINDUCTOR_CACHE_DIR=str(cache / "inductor"), TRITON_CACHE_DIR=str(cache / "triton"))
                logname = "engine-background.log" if args.background else "engine.log"
                logfile = (studio.data / logname).open("a", encoding="utf-8")
                module = "studio.background" if args.background else "tools.api_server"
                command = [sys.executable, "-B", "-m", module, "--listen", f"127.0.0.1:{port}", "--llama-checkpoint-path", str(model), "--decoder-checkpoint-path", str(model / "codec.pth"), "--decoder-config-name", "modded_dac_vq", "--device", "cuda", "--half"]
                if args.background:
                    command.append("--compile")
                child = subprocess.Popen(command, cwd=ROOT, env=env, stdout=logfile, stderr=subprocess.STDOUT)
                print(f"Cargando el motor de voz. Registro: studio/.data/{logname}", flush=True)
                if args.background:
                    print("Perfil experimental en segundo plano. La primera compilación puede tardar varios minutos.", flush=True)
                for _ in range(600 if args.background else 180):
                    if child.poll() is not None:
                        raise RuntimeError(f"La API no pudo arrancar. Revisa studio/.data/{logname}.")
                    if studio.engine.health():
                        break
                    time.sleep(2)
                else:
                    raise RuntimeError("La API no respondió dentro del tiempo de arranque. Revisa el registro.")
            else:
                print("Reutilizando la API existente; Studio no la apagará al salir.", flush=True)
        print(f"Studio: http://{'localhost' if args.host == '0.0.0.0' else args.host}:{args.port}", flush=True)
        print("Clave de acceso: studio/.data/access-code.txt (o STUDIO_ACCESS_CODE si se configuró).", flush=True)
        import uvicorn
        from studio.server.app import create_app
        uvicorn.run(create_app(studio), host=args.host, port=args.port, proxy_headers=False)
    except KeyboardInterrupt:
        pass
    finally:
        if child and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=20)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        if logfile:
            logfile.close()
        instance.close()


if __name__ == "__main__":
    main()
