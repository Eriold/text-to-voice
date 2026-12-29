# Verificación de Studio — 2026-09-27

## Resultado

- **19 tests backend:** muestra de 30 palabras, vacío/límites, sesión/clave/cookie, aislamiento, cola serial/límite global, cancelación, reinicio, calibración por texto/voz/propietario, WAV corrupto, subida inválida/excesiva, descargas parciales para reproducción, retención periódica y bloqueo de segunda instancia.
- **4 E2E en Chrome:** login, texto/estimación, muestra/completo/descarga, recarga, subida de voz, pantalla móvil sin overflow, clave incorrecta, motor desconectado y reintento conservando texto.
- `pnpm build`: TypeScript y bundle de producción correctos.
- `pnpm audit` y `pnpm audit --prod`: sin vulnerabilidades conocidas notificadas en dependencias JS al ejecutar. Esto no es una auditoría del motor Python upstream.
- Sintaxis PowerShell válida; launcher ejecutado realmente desde la raíz.

## Prueba real con el modelo

RTX 4060 Laptop 8 GB, Python 3.12.3, PyTorch 2.8.0+cu128, OpenAudio-S1-mini. Voz local neutra. Texto original de 34 palabras.

| Resultado | Audio | Generación + descarga aproximada | Fragmentos |
| --- | --- | --- | --- |
| Muestra (30 palabras + coletilla) | 12.60 s | 47.75 s | 4 |
| Narración completa | 13.20 s | 51.47 s | 4 |

Ambos WAV fueron descargados mediante el botón web, reproducidos por el elemento audio del navegador y reabiertos tras recarga. 44 100 Hz, datos finitos y no silenciosos (RMS 0.0865 / 0.0935). Se inspeccionaron capturas de escritorio y móvil. Cero excepciones JavaScript. No se realizó una evaluación humana de dicción ni transcripción automática de fidelidad.

Prueba independiente de la API original: `/v1/health` y `/v1/tts` devolvieron 200; WAV de 2.55 s; listado de referencias idéntico antes y después. `git diff` confirmó que core, API, generador, comandos, cuentos, salidas, pyproject y uv.lock originales no cambiaron.

## Revisión independiente

La revisión detectó retención incompleta de archivos; se reprodujo con prueba fallida y se corrigió mediante mantenimiento periódico, expiración de voces privadas sin uso y protección de referencias de trabajos activos. Se ampliaron pruebas de reinicio, calibración cruzada, cola y respuesta corrupta. También se añadió bloqueo de instancia con prueba de regresión para evitar que un segundo arranque altere trabajos activos.

## Límites de la verificación

- Las pruebas automatizadas de cola y errores usan motor simulado; la prueba real usa un texto corto multichunk. No se hizo una carga de varias narraciones de 20 000 caracteres.
- Acceso validado localmente; no se publicó túnel ni se probó desde otra red.
- La cola cubre clientes Studio, no peticiones externas directas a la API original.
- Estimaciones y tiempo de cómputo varían con voz/texto/GPU; la estimación del producto corresponde a duración final, no al tiempo de espera.

Evidencia local no versionada: `studio/.data/verification/` contiene `real-smoke.json`, `original-api.json`, capturas y WAV. Comandos reproducibles en `README.md`.
