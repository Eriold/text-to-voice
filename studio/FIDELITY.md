# Pruebas de fidelidad — 30 de septiembre / 1 de octubre de 2026

Solicitud: comprobar narración corta y larga (menos de cinco minutos), conservar evidencia y corregir omisiones. Directorio de resultados locales: `studio/.data/fidelity-2026-09-30/`. Se inició Studio con autorización expresa del usuario; no había procesos ni trabajos activos al empezar.

## Hallazgos reproducidos

- Línea base por API de Studio, voz local neutra: corto de 46 palabras / 18.31 s y largo de 551 palabras / 227.69 s. Texto largo retoma el caso reportado y añade párrafos; no se simplificaron palabras problemáticas para ocultar fallos.
- ASR por fragmentos, sin texto esperado como prompt: corto sin diferencias en 4/4; largo con cinco fragmentos señalados en 36. Había diferencias de nombres/abreviaturas/escritura y una omisión inequívoca de tres palabras: «corresponden a ella».
- Misma frase con semilla 12346 recuperó la terminación; sustituir rayas por comas con semilla 12345 también la recuperó. Se normaliza ahora la raya larga a coma antes de TTS y se expanden `m`/`kg` junto a cifras a metros/kilogramos.
- Pruebas con la referencia original «Ensayo 2» reprodujeron pronunciación anómala de «Ha estado» y omisión de «tratamientos». Una prueba inicial por stdin sufrió conversión ASCII de PowerShell; está marcada INVALIDO y excluida de conclusiones. Las pruebas válidas se ejecutaron desde archivos UTF-8.

## Corrección

`start.ps1 -VerifyText` añade un verificador local con Whisper large-v3-turbo, CPU/int8/4 hilos. El entorno ASR es independiente del entorno TTS; dependencias fijadas en `requirements-verification.txt`. La comprobación compara palabras normalizadas, sin coincidencia aproximada de nombres, y permite cuatro semillas por fragmento. Tras cuatro discrepancias, no publica el trabajo como completo. Intentos, semillas y transcripciones se guardan junto al trabajo.

Se comprueba amplitud antes de ASR para rechazar silencio. Solicitudes/respuestas tienen identificadores; timeout, error o cancelación cierran el proceso para evitar reutilizar respuestas antiguas. Los eventos solo sonoros se señalan como no verificados textualmente. Las diferencias de números escritos en letras/cifras y unidades equivalentes no cuentan como omisiones; no se descartan palabras desconocidas.

## Alcance

Resultados finales guardados (perfil background):

| Prueba | Audio | Generación y comprobación | Reintentos | ASR por fragmentos |
|---|---:|---:|---:|---|
| Corta, 46 palabras | 18.21 s | 78.453 s | 0 | 4/4 coinciden |
| Larga, 551 palabras | 227.65 s | 642.378 s | 6 | 36/36 coinciden |
| Referencia original, regresión | 37.57 s | 91.615 s | 1 | 5/5 coinciden |

La transcripción independiente del WAV unido coincide en corto y voz original. En largo no detecta omisiones, pero reconoce «cenice» frente a «ceniza», aunque ese fragmento había coincidido individualmente. Queda pendiente revisión auditiva de esa pronunciación; no se presenta como coincidencia completa del WAV largo. Informes originales conservados, sin relajar el comparador para ocultar esta diferencia.

Los seis reintentos del largo recuperaron «K-dramas», «en lugar de series como Friends» y «y la estética». La referencia original necesitó un reintento en «Ha estado». Se comprobó el número de muestras del ensamblado. La comprobación del WAV unido usó el worker actualizado con identificadores de respuesta; las salvaguardas de timeout, cancelación y silencio también tienen pruebas automatizadas.

Validación de código realizada: 44 pruebas backend, dos métodos de pruebas del normalizador ASR, cinco E2E y build frontend satisfactorios. Studio y su motor se detuvieron al terminar. Los archivos de evidencia son locales e ignorados por Git.

La coincidencia automática no demuestra perfección acústica: un ASR puede equivocarse o transcribir lo que espera por contexto aun sin prompt explícito. Revisar oído, pronunciación y nombres sigue siendo necesario. Las pruebas inferiores a cinco minutos no son un benchmark de todas las voces ni una prueba de narraciones de horas. Studio mantiene su límite de 20 000 caracteres y procesa por fragmentos; no se añadió un límite de cinco minutos al producto.

La verificación es opcional y añade coste de CPU/RAM/tiempo. El modo habitual sin `-VerifyText` sigue disponible. No se modificaron pesos, entrenamiento ni dependencias del entorno Python del motor.

Los resultados finales se registran en `studio/.data/fidelity-2026-09-30/report.json` y su índice HTML de escucha; consultar los informes por fragmento y del WAV unido para el estado de cada prueba.
