"""Gracefully stop only this checkout's Studio, when its queue is idle."""
import json
import os
from pathlib import Path
import signal
import time


def checked_pid(root, proc=Path('/proc')):
    data = root / 'studio/.data'
    lock = data / 'studio.lock'
    if not lock.exists():
        return None
    pid = int(lock.read_text().strip())
    process = proc / str(pid)
    if not process.exists():
        return None
    command = (process / 'cmdline').read_bytes().split(b'\0')
    if b'studio.run' not in command or (process / 'cwd').resolve() != root.resolve():
        raise RuntimeError('El PID no corresponde al Studio de este repositorio; no se detuvo nada.')
    for path in (data / 'jobs').glob('*/job.json'):
        if json.loads(path.read_text()).get('status') in {'running', 'queued'}:
            raise RuntimeError('Hay audios activos. Espera a que terminen o cancélalos en Studio antes de detenerlo.')
    return pid


def main():
    root = Path(__file__).resolve().parents[1]
    pid = checked_pid(root)
    if pid is None:
        print('Studio no está ejecutándose.')
        return
    os.kill(pid, signal.SIGTERM)
    for _ in range(45):
        path = Path(f'/proc/{pid}/stat')
        if not path.exists() or path.read_text().split(')')[-1].split()[0] == 'Z':
            print('Studio detenido. Su motor propio también se ha cerrado.')
            return
        time.sleep(1)
    raise RuntimeError('Studio aún está cerrándose; no se forzó su terminación.')


if __name__ == '__main__':
    main()
