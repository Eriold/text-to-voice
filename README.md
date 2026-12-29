# Fish Speech Local Studio

**Español** | [English](README.en.md)

Adaptación comunitaria independiente de [Fish Speech](https://github.com/fishaudio/fish-speech), mantenida por Daniel Montoya. Conserva el motor de Fish Speech basado en OpenAudio-S1-mini e incorpora una interfaz local de narración en React y flujos para textos largos.

**Este proyecto no es oficial ni está respaldado por Fish Audio.** La atribución al proyecto original y su licencia se conservan en [NOTICE](NOTICE) y [LICENSE](LICENSE).

## Qué incluye

- Interfaz React local para narrar, escuchar y descargar WAV.
- Selección de voces y biblioteca de referencias para el flujo de Studio.
- Texto español y campo separado para traducciones propias en inglés o ruso.
- Generación por fragmentos para narraciones largas.
- Perfil opcional `-Background` con compilación y límites de CPU para reducir el tiempo de generación observado.
- Verificación opcional del texto generado con Whisper local.

## Inicio rápido

Requisitos: Windows con WSL Ubuntu 22.04, Python 3.10 y dependencias del modelo en WSL, pesos S1-mini descargados y Node.js con PNPM en Windows. La configuración de Fish Speech/WSL está en [QUICKSTART_WSL.md](QUICKSTART_WSL.md); la guía del Studio está en [studio/README.md](studio/README.md).

Desde PowerShell, en la raíz de este repositorio:

```powershell
.\studio\start.ps1
```

Abre `http://localhost:8090`. La clave local se muestra con:

```powershell
Get-Content .\studio\.data\access-code.txt
```

Para el perfil opcional en segundo plano:

```powershell
.\studio\start.ps1 -Background
```

## Rendimiento

En una prueba corta documentada, el perfil `-Background` redujo el tiempo medio de solicitud de 21.646 s a 7.2865 s para un WAV de unos seis segundos. Es una medición de un texto y una configuración concretos; los WAV de ambos perfiles fueron distintos. La preparación compilada inicial tomó 384.989 s. Consulta [las mediciones y sus límites](studio/PERFORMANCE.md) antes de extrapolar esos resultados.

## Relación con Fish Speech upstream

Este checkout parte de Fish Speech upstream en `d3df505` y conserva su documentación histórica en [README.upstream.md](README.upstream.md). El README, licencia y modelos upstream pueden cambiar con el tiempo. Este checkout conserva el archivo Apache 2.0 recibido con esa base; los pesos no están incluidos y pueden tener términos separados. Revisa la licencia asociada al checkpoint que descargues.

Más detalles de la adaptación y su origen: [NOTICE](NOTICE).
