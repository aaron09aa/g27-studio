# G27 Studio

Aplicación de Windows para usar un Logitech G27 como mando Xbox 360 virtual en Chiaki-ng, con centrado permanente y vibración proporcional.

[English](README.md) · [Descargas](https://github.com/aaron09aa/g27-studio/releases)

**Versión 1.1.1 Preview.** La interfaz, el protocolo y la lógica tienen pruebas automáticas. La fuerza física y la compatibilidad con una sesión de juego requieren validación con un G27 conectado.

## Nuevo: joystick derecho y panel táctil

En **Asignaciones**, elige **Joystick derecho · Arriba / Abajo / Izquierda / Derecha** y asigna cualquier botón físico, incluido el shifter. También puedes pulsar las flechas alrededor de R3 en el dibujo. La dirección se mantiene mientras pulses el botón y vuelve al centro al soltarlo. Se admiten diagonales; direcciones opuestas en el mismo eje se cancelan. R3 sigue siendo independiente.

**Panel táctil · Clic** aparece en el selector y como PANEL en el dibujo. Emite la tecla T, el atajo predeterminado de Touchpad en Chiaki-ng, solo cuando `chiaki.exe`, `chiaki-ng.exe` o `chiaki4deck.exe` está al frente. Si cambiaste ese atajo, asigna T a Touchpad en Chiaki. No simula gestos táctiles. No cambia el mando virtual Xbox ni los mapeos anteriores.

Referencia del atajo: [configuración de Chiaki-ng](https://github.com/chiaki-ng/chiaki-ng/blob/main/gui/src/settings.cpp).

## Ejecutar

1. Extrae el paquete completo en una carpeta. Conserva `G27Studio.exe`, `backend` y `runtime` juntos.
2. Abre **G27Studio.exe**. No necesitas instalar Python ni usar los antiguos archivos BAT.
3. Conecta el G27 y deja los pedales sueltos. Comprueba los movimientos en **Panel en vivo**.
4. Si tienes un `g27_map.json` anterior, impórtalo desde **Asignaciones**. También puedes detectar botones y ejes desde la interfaz.
5. Pulsa **Iniciar puente** y abre tu sesión de Chiaki-ng con el mando Xbox 360 virtual y vibración activada.

Requisitos: Windows de 64 bits, .NET Framework 4.x con WPF, controlador Logitech compatible y ViGEmBus instalado. Si el puente anterior funcionaba, normalmente ya tienes los controladores. No se instalan ni modifican automáticamente.

## Funciones

- Volante animado, pedales y botones del mando en tiempo real.
- Botones del dibujo seleccionables para configurar el destino.
- 32 botones físicos: asignación manual o detección por pulsación.
- Detección de ejes, recalibración de pedales e importación del mapeo anterior.
- Dureza, vibración, umbral, sensibilidad, zona muerta e inversión.
- Motor SDL / Logitech y modo de centrado seleccionables.
- Perfiles que incluyen ajustes y mapeo.
- Pruebas de vibración de 1,5 segundos, contadores y exportación de diagnóstico.
- Recuperación de efectos tras desconexión y liberación de recursos al cerrar.
- Una sola instancia de la interfaz por sesión de Windows.

## Valores de referencia

| Ajuste | Valor |
|---|---|
| Centrado | Resorte permanente |
| Dureza | 16 / 20 |
| Vibración | 80 / 100 |
| Umbral de vibración | 0 % |
| Modo de vibración | Proporcional (`scaled`) |
| Motor de fuerza | Automático: SDL, después Logitech |
| Sensibilidad | 100 % |
| Zona muerta | 0 % |
| Invertir dirección | No |
| Dispositivo | Automático |

**Restaurar valores por defecto** recupera estos valores sin borrar tus asignaciones. **Restaurar mapeo** es una acción separada.

Los ajustes se guardan de forma atómica en `%LOCALAPPDATA%\G27Studio\settings.json`. La aplicación no envía datos ni requiere cuentas. Los perfiles guardados con el mismo nombre se reemplazan.

## Sobre el centrado y la vibración

El resorte independiente mantiene resistencia de centrado durante el funcionamiento del puente. No lee ni reproduce de forma exacta la configuración interna original del controlador Logitech; puedes ajustar la dureza al tacto.

El puente recibe dos amplitudes de vibración del mando virtual, no telemetría del vehículo ni información del terreno. El umbral 0 evita descartar las señales débiles. Una señal nula detiene los efectos de vibración sin detener el resorte.

En el motor SDL, `square`, `dirt` y `bumpy` usan la misma onda senoidal de compatibilidad que el programa base. El SDK de Logitech usa sus efectos específicos. El modo nativo depende del controlador y no permite confirmar la dureza original.

## Desarrollo

La interfaz usa C# y WPF. El motor usa Python 3.13.12 portátil descargado de Python.org y verificado con SHA-256. Ambos se comunican por JSON Lines mediante stdin/stdout, sin puertos de red. El hilo principal del motor es el único que controla efectos y entrada; el callback ViGEm solo actualiza la última señal recibida.

```powershell
.\bootstrap.ps1
.\build.ps1
.\runtime\python.exe .\tests\test_studio.py
.\package.ps1
```

No se necesitan NuGet ni npm. `bootstrap.ps1` descarga las dependencias oficiales con hashes fijados; no ejecuta instaladores de controladores. `build.ps1` usa el compilador de .NET Framework de Windows. El ejecutable resultante necesita los directorios `runtime` y `backend`; no es un único binario autónomo.

### Estructura

- `src/Studio.cs`: interfaz, telemetría, controles y ciclo de vida del proceso.
- `src/Theme.xaml`: estilos WPF.
- `backend/studio.py`: validación, persistencia, perfiles, mapeo y bucle del puente.
- `backend/wheel_bridge.py`: lectura winmm y motores de fuerza derivados del programa original.
- `backend/deps`: dependencias verificadas, excluidas del repositorio.
- `tests`: pruebas con dispositivos simulados y del proceso portátil real.
- `.github/workflows/build.yml`: compilación y pruebas en Windows; no publica releases.

Consulta [VALIDATION.md](VALIDATION.md) para el alcance verificado y [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) para la procedencia de dependencias. Consulta también [SECURITY.md](SECURITY.md): ViGEmBus está retirado y esta versión sigue siendo preliminar. No se puede garantizar la compatibilidad con todos los juegos.

## PS5 y force feedback

Requiere un PC Windows y una sesión Remote Play de Chiaki-ng. No conecta el G27 directamente a PS5 ni convierte el mando virtual en un volante nativo. La resistencia proviene de un resorte configurable; la vibración se traduce de las dos amplitudes del mando. No hay telemetría de neumáticos ni force feedback físico calculado por el juego. Ajusta los grados de giro en Logitech.

## Seguridad del paquete

No incluye tus perfiles, credenciales ni instaladores ViGEmBus. Descarga el ZIP de Releases, extrae la carpeta completa y consulta el SHA-256 publicado. El ejecutable no está firmado. No desactives las protecciones de Windows. Para el controlador, consulta exclusivamente el [proyecto oficial](https://github.com/nefarius/ViGEmBus/releases) y su [aviso de fin de vida](https://docs.nefarius.at/projects/ViGEm/End-of-Life/).
