# Diagnóstico de rendimiento — 2026-09-28

**Español** | [English](PERFORMANCE.en.md)

## Alcance y conclusión

Se midió la instalación actual sin modificar motor, parámetros persistentes, dependencias ni Windows. No se hizo una actualización upstream ni se reinició el servicio. El servidor usa CUDA/FP16 y no tiene `--compile`. Antes de la prueba no había trabajos Studio activos.

No se observó agotamiento de RAM/swap durante la prueba corta. La generación autoregresiva sin compilar es el principal candidato a optimizar: alrededor de 6 tokens/s, GPU parcialmente ocupada y un hilo lógico de CPU ocupado. Esto es una inferencia de métricas/código, no un perfil de kernels que pruebe causalidad. La capacidad de VRAM sí limita qué modelos/optimizaciones conviene probar.

## Recursos medidos

Equipo: Intel i5-12500H, 12 núcleos/16 hilos, aproximadamente 32 GB de RAM física; WSL ve 15.48 GiB. GPU NVIDIA RTX 4060 Laptop, 8188 MiB VRAM.

Muestreo de `/proc` y `nvidia-smi` cada aproximadamente 0.5 s, incluyendo reposo y cuatro peticiones de síntesis. Sin instalar herramientas de medición adicionales.

| Medida | Observado |
| --- | --- |
| RAM residente del proceso API/modelo | ~3510 MiB (3.43 GiB) |
| RAM residente del sidecar Studio | ~71 MiB |
| CPU del motor | ~101 % de un hilo lógico, aproximadamente un hilo ocupado; no 101 % de toda la CPU |
| CPU del sidecar | ~0.27 % de un hilo en esta prueba directa a API |
| VRAM total de la GPU en reposo, modelo cargado | ~6026 MiB (5.89 GiB) |
| Pico VRAM total, referencia sin caché | 7249 MiB (7.08 GiB) |
| Pico VRAM total, referencia con caché | 6462 MiB (6.31 GiB) |
| Uso GPU durante síntesis | media ~58 %, picos 99 % |
| Potencia GPU durante síntesis | media ~46 W, pico ~51 W |
| Temperatura GPU | máximo 75 °C |
| RAM disponible vista desde WSL | ~11.97 GiB |
| Swap WSL utilizado | 0 MiB |

VRAM/utilización/potencia son de la GPU completa, incluyendo Windows y otras aplicaciones. WSL no devolvió un reparto utilizable de memoria GPU por proceso. RAM residente no incluye todos los costes del navegador, WSL, driver y cachés del sistema. La potencia no es consumo total de la PC. No es una prueba térmica prolongada.

## Prueba A/B de caché

Texto: «Esta es una prueba para medir la velocidad de generación.» Referencia neutra local, mismos parámetros de Studio, misma semilla. Alternancia off/on/off/on; la caché on ya estaba poblada por la petición anterior. No se modificó el default del producto.

| Petición | Tiempo | Audio | Tiempo/audio |
| --- | --- | --- | --- |
| off 1 | 13.002 s | 3.158 s | 4.117 |
| on 1 | 11.002 s | 3.158 s | 3.484 |
| off 2 | 11.715 s | 3.158 s | 3.710 |
| on 2 | 11.589 s | 3.158 s | 3.670 |

Promedios: off 12.3585 s; on 11.2955 s; reducción de tiempo 8.60 %. Los cuatro WAV tienen el mismo SHA-256. Muestra pequeña y primer off incluye subida de frecuencia de GPU: sirve como señal, no para prometer 9 % en cualquier narración. El SHA idéntico solo demuestra igualdad en este caso.

La prueba real previa de Studio produjo 13.20 s de narración en 51.47 s (~3.9 veces la duración). Extrapolar daría unos 39 minutos para 10 minutos de audio, pero no se midió una narración de esa duración y puede variar con longitud, voz y carga.

## Configuración que explica parte del coste

- `studio/run.py` y `scripts/run_api_safe.sh`: CUDA/FP16 sin `--compile`. El código ya soporta compilación; `scripts/run_webui_fast.sh` la utiliza para Gradio. No es necesario migrar a S2 para probarla.
- `studio/server/service.py`: `use_memory_cache=off`; cada fragmento recodifica la referencia. Caché on evita ese trabajo. Su clave upstream es solo hash del audio: una mejora persistente debe contemplar audio + transcripción y referencias privadas para evitar textos de referencia obsoletos.
- `studio/server/domain.py`: 160 caracteres y una unidad/frase por fragmento. Es conservador y favorece fidelidad, a cambio de más solicitudes/preparaciones. Probar 220–260 caracteres y agrupación requiere evaluar calidad y VRAM, no solo velocidad.
- `fish_speech/models/text2semantic/inference.py`: decodificación autoregresiva que fuerza SDPA MATH; no compila en el proceso activo.
- `fish_speech/models/text2semantic/llama.py`: atiende sobre capacidad completa de caché K/V. El checkpoint local configura `max_seq_len=8192`; puede haber trabajo innecesario con prefijos cortos.
- `fish_speech/inference_engine/__init__.py`: limpia caché CUDA y ejecuta GC por solicitud. No se atribuyó un coste medido individual a esas llamadas.

## Diferencias upstream

Base local upstream: `d3df50503b36314a964f66cac1af1e19e95bcfa3`, 2026-01-08. Core/API sin diferencias locales contra esa base. Consulta a GitHub del 2026-09-28: main `214da3cd841bda85da2496b96cd3c4d7edb1337e`, 2026-09-16; 39 commits desde la base, aparte de nuestros commits locales.

1. **S2-Pro:** nueva generación centrada en calidad, más de 80 idiomas, control emocional mediante etiquetas y soporte multihablante/multiturno. La guía actual recomienda 24 GB de VRAM. No es una actualización ligera para la RTX 4060 de 8 GB. Los benchmarks de streaming con RTF 0.195 son de una H200, no de esta máquina. Fuentes: [README oficial](https://github.com/fishaudio/fish-speech), [inferencia](https://speech.fish.audio/inference/), [modelo S2-Pro](https://huggingface.co/fishaudio/s2-pro).
2. **Atención al prefijo activo de caché K/V, PR #1312 (integrado):** evita pasar toda la capacidad preasignada a atención. En S2-Pro/Quadro GV100 32 GB reporta 4.60x sin compilar y 1.97x compilado; contexto 32768. Nuestro contexto/modelo son distintos: candidato a adaptar y medir, no ganancia garantizada ni cherry-pick automático. [PR #1312](https://github.com/fishaudio/fish-speech/pull/1312).
3. **Compatibilidad de torch.compile, PR #1179:** sustituye operaciones in-place problemáticas; revisar si son necesarias para nuestra ruta al probar compilación. [PR #1179](https://github.com/fishaudio/fish-speech/pull/1179).
4. **Correcciones:** validación de IDs de referencia para evitar traversal (#1207), compatibilidad torchaudio 2.9, carga de audio por tipo, workers del servidor, herramientas y dependencias. La validación de IDs es candidata a incorporar antes de exponer directamente la API; Studio ya restringe sus IDs y no expone esas rutas. [PR #1207](https://github.com/fishaudio/fish-speech/pull/1207).
5. **Interfaz y despliegue:** Awesome WebUI, documentación de SGLang/vLLM-Omni, AMD ROCm y soporte de GPUs nuevas. No justifican sustituir nuestro Studio por sí solos. El upstream también cambió su licencia: revisar la [licencia actual](https://github.com/fishaudio/fish-speech/blob/main/LICENSE) antes de una migración.

## Prioridad propuesta, todavía no aplicada

1. Comparación controlada de S1-mini con/sin `torch.compile` en WSL, sin cargar dos modelos en paralelo; medir compilación inicial por separado, VRAM máxima y rendimiento caliente. Conservar ruta actual como fallback.
2. Caché de referencia coherente con audio y transcripción; medir varias voces y textos, incluyendo el caso misma grabación/transcripción cambiada.
3. Perfil opcional de fragmentos más largos, con escucha/transcripción para detectar omisiones.
4. Adaptar selectivamente la optimización de prefijo K/V y correcciones compatibles, con pruebas de regresión.
5. Evaluar S2-Pro en hardware adecuado solo si se busca su calidad/capacidades; no actualizar todo el repositorio esperando una aceleración automática en 8 GB.

Evidencias y script reproducible: `studio/.data/performance-2026-09-28/` (ignorado por Git), con `benchmark.json`, `measure.py`, WAV y comparación upstream. La API quedó funcionando con su configuración original.

## Experimento posterior: generación en segundo plano

El usuario autorizó una prueba corta conservando S1-mini y priorizando no interferir con el trabajo habitual. Evidencias locales: `studio/.data/background-probe/`. Son scripts experimentales, no un modo de producción ni una modificación del arranque normal.

Se compara un mismo texto, voz neutra y semilla: dos solicitudes a la API original sin compilar y un proceso separado compilado con referencias cacheadas. Nunca se cargan ambos modelos simultáneamente. El script detiene Studio solo tras comprobar que no hay trabajos activos y restaura su launcher original en `finally`.

El proceso experimental tiene afinidad a cuatro hilos lógicos de los 16 disponibles, prioridad Linux reducida (`nice 10`), dos hilos PyTorch y dos workers de compilación. Todas esas opciones son del proceso WSL; no se modifican ajustes de Windows. El decodificador espera después de cada token con objetivo de 45 % de tiempo activo. Esto no garantiza un techo de utilización GPU: prefill, codec, preparación y otras aplicaciones pueden producir picos. Tampoco limita la VRAM al 50 %.

La comparación mide un perfil conjunto (compilación, hilos, caché y pausas), no atribuye toda diferencia a una única optimización. Se registra preparación inicial por separado, duración real de WAV, RMS, SHA-256 y métricas GPU/proceso cada ~0.5 s. Una muestra corta no demuestra ausencia de interferencia con aplicaciones del usuario ni fidelidad para narraciones largas.

### Resultado medido

Texto completo: «Esta prueba de audio permite escuchar la voz mientras sigo trabajando con tranquilidad en mi computadora.» La duración objetivo era aproximadamente 5 segundos; la duración natural resultó 5.944 s sin compilar y 6.362 s compilado. No se recortó, aceleró ni rellenó el audio para ajustar la duración.

| Medida | API habitual | Perfil experimental en segundo plano |
| --- | --- | --- |
| Dos tiempos de generación | 21.703 / 21.589 s | 7.287 / 7.286 s |
| Tiempo medio | 21.646 s | 7.2865 s |
| Duración WAV | 5.944 s | 6.362 s |
| GPU media por ejecución | 59.15 / 57.12 % | 33.79 / 29.50 % |
| GPU pico por ejecución | 100 / 85 % | 63 / 40 % |
| CPU motor, % de un hilo lógico | ~100 % | ~52 % |
| RAM residente motor | ~3.43 GiB | ~3.95 GiB |
| VRAM total pico con referencia preparada | — | 6307 MiB (~6.16 GiB) |

El tiempo de solicitud bajó ~66.3 % para este texto (casi 3 veces más rápido), aun con pausas. En 16 hilos, el uso CPU medio observado del motor equivale aproximadamente a 6.25 % del total antes y 3.2 % después; no es una medición de todas las aplicaciones Windows. La selección de cuatro hilos no equivale a reservar rendimiento, ni prueba que otras aplicaciones mantengan un rendimiento concreto.

Costes y límites:

- Primera preparación compilada: **384.989 s (~6 min 25 s)**, excluida de los tiempos de generación. Incluye carga/calentamiento/compilación; no se midió el arranque posterior usando la caché en disco.
- Primera solicitud con referencia aún sin preparar: **8.666 s**, GPU media 31.88 %, pico **85 %**, VRAM total pico **7603 MiB (~7.42 GiB)**. Al cachearla, las siguientes solicitudes bajaron a ~7.29 s y ~6.16 GiB pico.
- No se cumple un límite estricto de GPU <=50 %. Se redujo su carga media; la preparación, codec y otras aplicaciones pueden superar ese umbral. No confundir utilización GPU, memoria GPU y pérdida de rendimiento del escritorio.
- Los dos WAV habituales son idénticos entre sí; los tres compilados también. **Los WAV entre perfiles difieren** (duración y hash): no se promete equivalencia sonora ni fidelidad textual solo por verificar RMS y formato. Requieren escucha; no se ejecutó transcripción automática.
- WAV PCM a 44.1 kHz, no silenciosos, RMS ~0.105 habitual y ~0.097 compilado. Audio completo guardado sin modificar en ambos perfiles.
- No se adaptó aún el cambio upstream de atención K/V, no se migraron modelos, no se instalaron dependencias y no se modificó el core ni Studio. La caché de referencia utilizada se limita a esta misma voz/transcripción experimental.

Conclusión: merece evaluar un perfil opcional compilado con pausas antes de integrarlo. Esta prueba es favorable para carga media de segundo plano, pero no certifica el objetivo de <=50 % en todo momento ni la calidad en textos largos. No dejarlo como default sin resolver caché coherente, ciclo de vida, preparación inicial y regresiones.

Evidencias: `studio/.data/background-probe/results.json`, `compiled.log`, `baseline-1.wav`, `compiled-background-1.wav` y `comparacion.html`. API original y Studio restaurados y comprobados al terminar; los scripts experimentales contienen PIDs de esta sesión y **no deben reejecutarse sin adaptarlos**.
