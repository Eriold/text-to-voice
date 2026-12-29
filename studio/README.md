# Fish Speech Studio

**Español** | [English](README.en.md)

Interfaz React adicional para generar narraciones. El motor, los endpoints de la API original, Gradio y los comandos anteriores siguen intactos. Studio consume la API por HTTP; no carga un segundo modelo.

## Arrancar Studio

Desde PowerShell, en la raíz del repositorio:

```powershell
.\studio\start.ps1
```

Abre **http://localhost:8090**. La clave está en:

```powershell
Get-Content .\studio\.data\access-code.txt
```

El script utiliza Node/PNPM ya instalados para construir React si hace falta, y Python de `Ubuntu-22.04` para ejecutar el servicio. No instala programas globales ni cambia configuración, firewall o políticas de Windows. El primer arranque del modelo tarda más por carga y calentamiento.

### Preparar Fish Speech en Ubuntu 22.04

En Ubuntu 22.04, ejecuta desde el checkout Linux de Fish Speech:

```bash
cd ~/workspace/fish-speech
bash ./scripts/setup_wsl.sh
bash ./scripts/download_model.sh
```

El setup instala dependencias multimedia/desarrollo, crea el entorno Fish Speech con Python 3.10 + CUDA 12.8 y prepara Studio. Los pesos se descargan por separado; si Hugging Face exige aceptar los términos del modelo, el script usa ModelScope como espejo alternativo.

Por defecto lee Python y pesos desde `~/workspace/fish-speech`; se pueden cambiar con `-PythonWsl`, `-ModelDir` y `-Distro`. Usa el código de **este repositorio**. No copia ni modifica el checkout Linux. Todos los datos/cachés/logs de Studio se guardan en `studio/`.

- Si una API ya escucha en 8080, la reutiliza y no la apaga al salir.
- Si el script inicia su propia API, intenta cerrarla al detener Studio con Ctrl+C.
- `-NoEngine` inicia solo Studio para conectarlo a una API que administras por separado.
- Después de editar React: `.\studio\start.ps1 -Build`.
- Puerto alternativo: `.\studio\start.ps1 -Port 8092`.
- Solo una instancia de Studio puede usar estos datos a la vez; un segundo arranque se rechaza antes de tocar la cola.

## Usarlo

1. Pega el texto en español (hasta 20 000 caracteres). El campo **Segundo idioma** permite pegar tu propia traducción y elegir inglés o ruso; su selector no modifica el texto español.
2. Elige una voz de las subcarpetas de `entrenamiento/`, o añade un audio de 1–60 segundos y su transcripción exacta. Máximo 10 MB por referencia. La biblioteca es compartida y permanente: todos pueden crear, editar y borrar voces. No hay límite de diez voces por sesión.
3. **Escuchar ejemplo** lee hasta 30 palabras y termina con «Esto es un ejemplo». No añade esa frase al texto original.
4. **Generar audio completo** narra todo el texto en español. El botón del segundo idioma genera un trabajo aparte con la misma voz y el idioma seleccionado. No traduce automáticamente ni reutiliza el WAV de muestra.
5. Escucha o descarga el WAV desde **Tus audios**.

Cada trabajo nuevo recibe un indicativo único `voz-idioma-código`, por ejemplo `enmer-esp-0001.wav`. El nombre usa la voz seleccionada, `esp`/`eng`/`rus` y un contador global persistente en `studio/.data/job-code-counter.txt`; el indicativo aparece en la tarjeta y se usa como nombre del WAV descargado.

Las voces añadidas se guardan solo en Studio y se envían como referencia inline, sin registrar/modificar IDs de la API. Las voces locales permiten cambios mediante metadatos y audio alternativo en Studio, sin modificar los originales de `entrenamiento/`. Borrarlas las oculta de la biblioteca mediante un registro persistente.

La estimación es **duración del audio**, no cuánto tarda tu PC en generarlo. Parte de 150 palabras/minuto más las pausas entre fragmentos. Tras la muestra se ajusta a esa voz y texto, excluyendo «Esto es un ejemplo» y añadiendo las pausas previstas. Es orientativa, no una garantía de dicción ni de fidelidad palabra por palabra.

## Cola, privacidad y archivos

- Un trabajador de Studio genera un trabajo a la vez, hasta 2 pendientes por sesión y 32 en total. Los clientes que usan directamente la API mantienen su funcionamiento independiente y también consumen GPU.
- Cancelar detiene entre fragmentos; una petición TTS ya enviada debe terminar o agotar su timeout.
- Recargar conserva tus trabajos mientras mantengas la cookie. Reiniciar conserva los completos y marca como fallidos los interrumpidos; no los vuelve a ejecutar automáticamente.
- Cookies HttpOnly/SameSite; la clave se comparte, pero cada navegador tiene su sesión y solo ve sus trabajos; las voces son compartidas. Cerrar sesión, borrar cookies o dejar que caduquen impide recuperar esos trabajos desde la interfaz; las voces siguen disponibles. No es un sistema de cuentas.
- Resultados borrados tras 24 horas desde su creación (solo trabajos terminados), o al pulsar Cerrar sesión; las referencias se conservan hasta su borrado manual. Limpieza cada minuto y al arrancar. Las referencias de `entrenamiento/` no se borran.
- Datos y credenciales: `studio/.data/`, ignorado por Git. Cada trabajo tiene su propio directorio; `salidas/` no se usa ni se sobrescribe.

## Acceso de amigos

Studio está listo para ser el punto de entrada web con clave. El arranque por defecto es local. Para escuchar en interfaces de red, sin modificar reglas de Windows:

```powershell
.\studio\start.ps1 -ListenHost 0.0.0.0
```

La accesibilidad desde otra máquina depende de la red y del modo de red WSL existentes. Para amigos fuera de casa hace falta una conexión externa (por ejemplo un proxy/túnel HTTPS hacia **8090**); esta tarea no publica una URL externa ni configura Windows/router. Mantén el motor 8080 en loopback. En un acceso exclusivamente HTTPS, añade `-SecureCookie`. El proxy debe conservar el encabezado Host público y el origen; Studio no confía en encabezados forwarded por defecto.

La PC, WSL y el servidor deben permanecer encendidos. No es necesario que tus amigos instalen React, Python ni el modelo; usan el navegador.

## Desarrollo y pruebas

Frontend, siempre PNPM:

```powershell
cd studio/web
pnpm install --frozen-lockfile
pnpm build
pnpm test:e2e
pnpm audit --prod
```

`pnpm dev` sirve desarrollo con proxy hacia Studio en 8090. PNPM mantiene store/caché dentro de `studio/`, espera 7 días para versiones nuevas y permite únicamente el script de instalación de esbuild. El lockfile fija la resolución.

### Comprobar palabras antes de publicar un audio (`VerifyText`)

Arranque con comprobación local por fragmento:

```powershell
.\studio\start.ps1 -Background -VerifyText
```

Sin `-Background` también se puede usar `-VerifyText`. El motor TTS usa la GPU habitual; el transcriptor Whisper large-v3-turbo usa CPU con 4 hilos e int8. La comprobación tarda más y necesita RAM adicional. No envía el audio a un servicio externo. El entorno del transcriptor está separado del Python del modelo.

Para preparar otro checkout desde WSL (ya está instalado en este equipo):

```bash
python3 -m venv studio/.data/asr-venv
studio/.data/asr-venv/bin/python -m pip install -r studio/requirements-verification.txt
```

El modelo ASR se descarga en `studio/.data/cache/asr` al primer uso; requiere red en esa primera descarga. Se reservan hasta 180 s por comprobación, incluida la primera carga/descarga; si no alcanza, el trabajo falla explícitamente y se puede reintentar tras completar la descarga.

Se transcribe sin proporcionar al reconocedor el texto esperado. La comparación ignora mayúsculas, acentos y puntuación, y normaliza escritura equivalente de números, metros/kilogramos, C1 y `skin care`/`skincare`. No acepta coincidencia aproximada de nombres ni elimina palabras desconocidas. Si hay diferencias, reintenta el fragmento con hasta cuatro semillas; si no coincide, el trabajo termina en error y no publica un WAV como completo. Se rechaza silencio antes de transcribir. Sonidos sin palabras, como `(laughing)`, no reciben certificación textual y aparecen señalados por separado.

Los intentos y transcripciones quedan en `.data/jobs/<id>/verification/`, sujetos a la misma retención del trabajo. Una coincidencia ASR no es garantía absoluta: el transcriptor también puede equivocarse, tanto rechazando una pronunciación correcta como pasando por alto un fallo. Escucha nombres propios y pronunciación. Sin `-VerifyText`, se mantiene el flujo rápido sin esta comprobación. Para comparar solo la normalización: `studio/.data/asr-venv/bin/python -m studio.verification_checks`.

### Editor y etiquetas

El editor conserva los saltos de línea al enviar y guardar el texto, también en la muestra de 30 palabras. Studio usa cada salto como frontera de generación y añade 220 ms de silencio; una línea vacía entre párrafos añade 350 ms (incluso si contiene espacios). Los saltos visuales automáticos por el ancho del cuadro no son saltos escritos con Enter. Espacios horizontales repetidos se normalizan y varias líneas vacías se reducen a una separación de párrafo. Estas pausas se suman a las que produzca el modelo.

Debajo del texto, **Emociones y forma de hablar** ofrece 66 etiquetas de S1-mini con nombres en español y búsqueda. Pulsar un botón inserta la etiqueta inglesa en el cursor, antes de una selección si existe, sin borrar el texto. El catálogo compartido está en `studio/emotions.json`; fuente: [ficha oficial S1-mini](https://huggingface.co/fishaudio/s1-mini). Son controles orientativos, no garantía de interpretación ni ajustes de volumen en dB.

Las etiquetas se conservan completas al dividir texto. Una emoción y un tono se mantienen en los siguientes fragmentos de la misma línea; una etiqueta nueva de la misma clase sustituye a la anterior. Cada nueva línea empieza sin estilo heredado. Una línea que contiene solo un estilo se une a la siguiente línea hablada. Los eventos (risas, suspiros, etc.) no se repiten automáticamente. La frase adicional de la muestra conserva su estilo normal. Ejemplo:

```text
(whispering) Acércate, quiero contarte un secreto. Escucha con atención.
(excited) ¡Por fin lo conseguimos!

(soft tone) Ahora podemos descansar.
```

Para activar estos cambios en un Studio que ya estaba abierto, termina los trabajos y reinícialo con su perfil habitual; recarga el navegador. El frontend fue reconstruido durante la implementación. Si reconstruyes desde otro checkout, usa PNPM o `start.ps1 -Build`.

### División y unión de audio

Studio mantiene las oraciones de hasta 160 caracteres completas. Divide las más largas en grupos equilibrados, prefiriendo signos de puntuación y evitando palabras aisladas de una enumeración; conserva todas las palabras (una palabra individual de más de 160 caracteres no se mutila). Los cortes dentro de una frase añaden 60 ms, las comas 80 ms, dos puntos/punto y coma 120 ms y los finales de oración 220 ms. Son silencios añadidos: el motor puede producir pausas propias.

El WAV final aplica rampas de volumen de 5 ms en los extremos de cada fragmento, sin recortar muestras ni superponer voz. Los WAV de `segments/` conservan la salida original del motor. Esto reduce las discontinuidades de la unión; no comprueba ni garantiza que el modelo pronuncie todas las palabras. La estimación de duración usa las mismas pausas. Los cambios requieren reiniciar Studio y generar un trabajo nuevo; los audios anteriores no se modifican. No hace falta reconstruir React por estos cambios de backend.

Las E2E usan Chrome ya instalado y un servidor simulado separado en **8091**, sin GPU. `STUDIO_TEST_PYTHON` y `STUDIO_WSL_DISTRO` permiten cambiar el intérprete/distribución de pruebas. En Linux se usa `python` o `STUDIO_TEST_PYTHON`.

Backend desde la raíz del checkout Linux:

```bash
./.venv/bin/python -B -m unittest discover -s studio/tests -v
```

Prueba real opcional (consume GPU; requiere Studio ya iniciado en 8090):

```powershell
cd studio/web
pnpm exec node e2e/real-smoke.mjs
```

Guarda capturas, WAV descargados e informe en `studio/.data/verification/`. `studio/tests/check_existing_api.py` prueba directamente health/referencias/TTS de la API original. El entorno WSL existente ya aporta las dependencias de `studio/requirements.txt`; no se alteró para desarrollar Studio.

Más información: [guía de Studio en inglés](README.en.md) y [resumen del proyecto en español](../README.md).

## Archivos

### Prueba opcional en segundo plano

El punto anterior a esta integración es el commit `7ee3863`, etiqueta local
`checkpoint-before-background-studio`. El experimento se desarrolla en la rama
`feat/studio-background`. No se migró el modelo ni se modificó el motor upstream.

Desde PowerShell, en la raíz del repositorio:

```powershell
.\studio\stop.ps1
.\studio\start.ps1 -Background
```

`stop.ps1` solo detiene el Studio de este checkout y rechaza hacerlo si hay
audios en cola o generándose. Espera a que finalicen o cancélalos desde la web.
No envíes trabajos nuevos mientras cambias de modo: la comprobación y el
apagado no bloquean atómicamente las solicitudes de otros navegadores.
Si Studio ya está cerrado, puedes ejecutar directamente el segundo comando.
Una API iniciada por otro programa no se detiene: el perfil experimental exige
iniciar su propio motor y te indicará si el puerto ya está ocupado.

Abre **http://localhost:8090** y comprueba el indicador **Segundo plano experimental**.
La clave, voces, historial y funciones son los mismos. Puedes generar una muestra
y después el texto completo, hasta 20 000 caracteres. Los fragmentos siguen
uniéndose en un solo WAV descargable. Cada resultado nuevo muestra el tiempo de
generación y su perfil; el tiempo incluye todos los fragmentos y su unión,
excluyendo espera en cola y preparación del motor.

El perfil usa compilación FP16/CUDA, cuatro hilos lógicos permitidos, prioridad
reducida en WSL, dos hilos PyTorch y pausas con objetivo de actividad del 45 %
entre tokens. La caché privada del proceso guarda hasta ocho combinaciones de
audio y transcripción. **No es un límite estricto del 50 % de GPU ni de VRAM.**
No cambia ajustes de Windows. La preparación inicial puede tardar varios minutos;
el launcher espera hasta 20 minutos y guarda el registro en
`studio/.data/engine-background.log`. Las cachés de compilación quedan en
`studio/.data/cache/inductor` y `triton`. Si falla, cierra el launcher y vuelve al
modo habitual; no hay conmutación automática que oculte el fallo.

Para volver al modo habitual, termina tus trabajos y ejecuta:

```powershell
.\studio\stop.ps1
.\studio\start.ps1
```

No es necesario cambiar de rama ni deshacer commits para alternar perfiles.
No ejecutes los scripts históricos de `.data/background-probe/`: contienen PIDs
de otra sesión. Las mediciones iniciales y sus límites están en `PERFORMANCE.md`.

Prueba de navegador sobre GPU real con perfil experimental ya arrancado:

```powershell
cd studio/web
$env:STUDIO_EXPECT_PROFILE = 'background'
pnpm exec node e2e/real-smoke.mjs
Remove-Item Env:STUDIO_EXPECT_PROFILE
```

La evidencia de esa prueba queda en `studio/.data/verification-background/`.

### Mapa

- `server/domain.py`: división para muestras/estimación.
- `server/service.py`: cliente HTTP, voces, cola, persistencia y limpieza.
- `server/app.py`: autenticación, validación y endpoints `/studio-api/*`.
- `web/src/`: interfaz React/TypeScript.
- `run.py`, `start.ps1`: arranque y ciclo de vida de procesos propios.
- `tests/`, `web/e2e/`: pruebas automatizadas y pruebas reales opcionales.

Referencias técnicas consultadas: [Vite](https://vite.dev/guide/), [archivos en FastAPI](https://fastapi.tiangolo.com/tutorial/request-files/), [cambios de PNPM 11](https://github.com/pnpm/pnpm.io/blob/main/blog/releases/11.0.md).

### Biblioteca compartida de voces

Las referencias existentes en `.data/voices/` se comparten al actualizar, sin volver a cargarlas. No se recuperan referencias ya eliminadas por la limpieza anterior. La biblioteca se actualiza cada cinco segundos en los navegadores abiertos. Editar permite cambiar nombre y transcripción, y reemplazar opcionalmente el audio; mantiene el ID. Borrar pide confirmación, afecta a todos y conserva audios terminados. Editar/borrar se bloquea si cualquier sesión tiene trabajos pendientes o en curso con esa voz. Las voces locales borradas conservan sus originales en `entrenamiento/`, pero permanecen ocultas tras reiniciar.

Para activar el cambio, termina tus trabajos, detén Studio y vuelve a arrancarlo con el mismo perfil; recarga el navegador.

Cerrar el navegador no notifica un cierre de sesión al servidor: esos resultados se limpian al cumplir 24 horas, en el siguiente ciclo de limpieza o arranque. Los trabajos activos se conservan hasta terminar; cerrar sesión no los interrumpe. Las referencias compartidas son permanentes.
