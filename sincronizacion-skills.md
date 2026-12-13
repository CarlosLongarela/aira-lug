# Sincronización de skills entre equipos

Las skills personales pueden mantenerse en un repositorio Git privado, independiente del vault de Obsidian. Cada equipo usa su propio clon y GitHub actúa como punto de intercambio. El índice QMD del vault y su mantenimiento son procesos diferentes.

En la instalación actual, la sincronización está configurada en Windows y en el VPS. **La configuración del Mac está pendiente**: esta guía describe cómo se plantea, pero no afirma que ya exista ni que se haya probado allí.

## Qué hace el sincronizador

El script [skills-sync.py](scripts/skills-sync.py) comprueba el repositorio y ejecuta el siguiente ciclo:

1. Comprueba que está en `main`, que no hay una operación Git en curso ni cambios ya preparados para commit, y adquiere un bloqueo para impedir ejecuciones simultáneas del mismo sincronizador.
2. Consulta `origin/main` mediante `git fetch`.
3. Si hay archivos locales modificados, eliminados o nuevos no ignorados, comprueba los archivos y que su contenido no cambie durante cinco segundos. Después los prepara, comprueba el diff y crea un commit local.
4. Si solo hay cambios remotos y el directorio está limpio, actualiza mediante `git merge --ff-only`. Si solo hay commits locales pendientes, los envía mediante un push normal a `main`.
5. Si hay commits locales y remotos divergentes, se detiene y conserva el commit local para integrar manualmente. Tampoco ejecuta `push --force` ni resuelve conflictos por su cuenta.

El script funciona sobre **todo el repositorio indicado**, no solo sobre archivos `SKILL.md`. Esto permite sincronizar referencias y scripts, pero también implica que añadirá o eliminará otros archivos no ignorados. Utiliza un repositorio privado dedicado a las skills, revisa el contenido que los agentes pueden escribir y confirma el remoto antes de automatizarlo.

La comprobación de cinco segundos reduce el riesgo de capturar una escritura en curso, pero **no coordina a los editores** ni demuestra que no vayan a volver a guardar después. Conviene que los agentes terminen una edición coherente antes de que se ejecute la tarea.

### Seguridad y límites

- El script bloquea algunos nombres y patrones habituales de secretos, enlaces simbólicos, archivos binarios y archivos de más de 10 MB. Es una protección limitada: **no garantiza detectar todos los secretos**. No guardes credenciales en el repositorio y revisa sus archivos antes de activar la sincronización automática.
- Si detecta un problema tras preparar archivos, puede dejarlos preparados para revisión. No los descarta automáticamente.
- El bloqueo solo coordina instancias de este script que usan el mismo directorio Git común. No bloquea otros comandos Git, editores ni agentes.
- Los errores, divergencias y comprobaciones fallidas quedan en el registro local. El módulo opcional de Telegram descrito más abajo puede avisar de fallos repetidos; no detecta por sí solo que el equipo o la tarea hayan dejado de ejecutarse.
- La tarea usa Git y acceso SSH no interactivo. Si la clave necesita una frase de paso, el agente SSH o el mecanismo elegido debe estar disponible en el entorno de la tarea. Los permisos del repositorio y de la clave deben permitir las operaciones necesarias.

## Preparación común

1. Crea un repositorio **privado** para las skills y clónalo en cada máquina. Configura la identidad de Git y el acceso a `origin` para esa máquina; no copies claves privadas entre equipos ni las incluyas en el repositorio.
2. Comprueba que el clon está en la rama `main`, que `origin` apunta al repositorio privado correcto y que los cambios existentes están revisados. El script actual está limitado a `main` y a `origin/main`.
3. Copia [skills-sync.py](scripts/skills-sync.py) a una ubicación local estable y ejecuta una primera prueba manual indicando la ruta absoluta de la raíz del clon y la ruta de un registro **fuera de ese clon**:

   ```sh
   python3 /ruta/al/sincronizador/skills-sync.py --repo /ruta/al/clon --log /ruta/a/skills-sync.log
   ```

   En Windows, usa el Python instalado y las rutas de ese equipo. La ejecución puede crear commits y hacer push: revisa primero `git status` y la configuración del remoto.
4. Programa el script solo después de comprobar el resultado y el registro. Los instaladores actuales de AIra Lug **no crean estas tareas automáticamente**.

## Windows: configuración aplicada

Se utiliza el **Programador de tareas**, con una tarea llamada `AIra Lug Skills Sync`. Se ejecuta al iniciar sesión y cada cinco minutos, con la sesión del usuario. La acción llama a `pythonw.exe` —para no abrir una consola— con los argumentos `skills_sync.py --repo <clon> --log <registro>`. El script instalado es una copia local de `scripts/skills-sync.py`; esa copia y el registro están fuera del repositorio de skills.

En Windows, el script también inicia los procesos de Git con `CREATE_NO_WINDOW` para evitar que aparezcan consolas al sincronizar. En macOS y Linux no se aplica esa opción. Si sigues viendo ventanas, comprueba los horarios y acciones de las otras tareas antes de atribuirlas a esta sincronización.

Para revisar o ejecutar la tarea desde PowerShell:

```powershell
Get-ScheduledTaskInfo -TaskName 'AIra Lug Skills Sync' |
	Select-Object LastRunTime, LastTaskResult, NextRunTime
Start-ScheduledTask -TaskName 'AIra Lug Skills Sync'
```

Consulta la ubicación concreta del registro en los argumentos de la acción de la tarea. Un código `0` indica que esa ejecución terminó sin error; confirma también que el commit esperado existe en el remoto. El inicio automático tras reiniciar debe comprobarse en cada instalación.

## VPS: configuración aplicada

En el VPS usado para AIra Lug, Hermes se ejecuta en un contenedor Docker y el clon de skills y el script están en su volumen persistente. El **host Linux** ejecuta el temporizador `aira-skills-sync.timer`, que inicia `aira-skills-sync.service` aproximadamente cada cinco minutos y después del arranque. El servicio usa `docker exec` como el usuario de Hermes y pasa a Git la configuración SSH necesaria para seleccionar la clave de ese clon.

Cada despliegue necesita adaptar la unidad al nombre real de su contenedor, sus rutas persistentes y su mecanismo de autenticación. Si el contenedor se renombra, se recrea sin el volumen o la clave deja de estar disponible, la unidad debe revisarse. No pongas claves ni tokens en los archivos de unidad.

En el host del VPS:

```sh
systemctl status aira-skills-sync.timer
systemctl status aira-skills-sync.service
journalctl -u aira-skills-sync.service -n 50 --no-pager
```

El registro detallado se guarda en el volumen persistente del contenedor, fuera del repositorio de skills. Si el contenedor está parado o falla la autenticación, el ciclo no puede sincronizar; hay que corregir la causa y comprobar la siguiente ejecución.

## Avisos opcionales por Telegram

El módulo [skills-sync-telegram.py](scripts/skills-sync-telegram.py) ejecuta el sincronizador y avisa por Telegram tras **dos ejecuciones consecutivas fallidas**. Envía un único aviso mientras el error continúe y otro al recuperarse. Si no puede entregar un mensaje, conserva el estado y vuelve a intentarlo en una ejecución posterior. Los mensajes incluyen un icono, el equipo, una categoría general y pasos de diagnóstico adaptados, con las rutas del repositorio y del registro; no incluyen contenido de archivos, salida de Git ni credenciales. Considera que esas rutas se envían a Telegram.

Para usarlo, configura un bot y un chat propios, y guarda un archivo JSON **fuera de cualquier repositorio**, con permisos limitados al usuario que ejecuta la tarea:

```json
{
	"bot_token": "TOKEN_DEL_BOT",
	"chat_id": "ID_NUMERICO_DEL_CHAT"
}
```

No publiques ni compartas el token. Usar el mismo bot desde varias máquinas exige proteger la credencial en cada una. Configura la tarea para ejecutar el módulo con los argumentos `--sync`, `--repo`, `--sync-log`, `--alert-log`, `--config`, `--state` y `--device`; las rutas de configuración, estado y registros deben estar fuera del clon de skills. `--device` admite `Windows`, `VPS` o `Mac`. En un VPS, los argumentos opcionales `--container` y `--ssh-host` permiten añadir instrucciones de acceso al aviso; son nombres de conexión, no credenciales. Los instaladores del proyecto no crean estas tareas ni gestionan las credenciales.

En la instalación actual, Windows usa la tarea existente `AIra Lug Skills Sync`; en el VPS, una configuración adicional del servicio `aira-skills-sync.service` llama al módulo dentro del contenedor. Ambas conservan su programación cada cinco minutos. En macOS queda pendiente de configuración y pruebas.

Si Telegram no está disponible, los mensajes pendientes se reintentan cuando vuelve a ejecutarse la tarea; los fallos de entrega quedan en el registro de avisos. Un equipo apagado, un servicio que nunca se inicia o una tarea detenida no pueden avisar por sí solos. Para detectar esas situaciones se necesita vigilancia externa. Los registros pueden contener información operativa y deben protegerse.

## macOS: pendiente de configuración

La intención es utilizar el mismo script sobre el clon privado del Mac y una tarea `launchd` del usuario, con rutas absolutas y un entorno `PATH` y SSH adecuados. **Todavía no se ha creado ni probado la tarea en el Mac.** Antes de activarla hay que revisar su clon y sus cambios locales, comprobar el acceso a GitHub y probar el script manualmente. Después se podrá crear y validar el LaunchAgent, incluidos el inicio de sesión, la recepción de cambios y el envío de una modificación de prueba.

## Qué hacer si se detiene

Revisa el registro y ejecuta `git status --short --branch` en el clon afectado. Si hay divergencia, conserva los commits y archivos locales, examina los cambios de ambos lados y resuelve la integración de forma consciente antes de reanudar la tarea. No uses `push --force` ni descartes cambios para desbloquearla.

Si el registro indica que existe `skills-sync.lock`, puede haber otra ejecución activa o un bloqueo abandonado por una interrupción. Comprueba primero que no hay ningún sincronizador ejecutándose. Solo entonces valora eliminar ese directorio de bloqueo dentro del directorio Git común mostrado por `git rev-parse --git-common-dir`.

Las pruebas realizadas cubren commits y push, actualización fast-forward, bloqueo de un nombre sensible y conservación de cambios divergentes en repositorios temporales. Las tareas reales de Windows y del VPS se han ejecutado sin cambios; aún falta una prueba de ida y vuelta entre máquinas y validar el comportamiento tras reinicios.

Para repetir las pruebas aisladas desde la raíz de AIra Lug, ejecuta `python tests/test-skills-sync.py` en Windows o `python3 tests/test-skills-sync.py` en macOS/Linux. Crean repositorios temporales sin conectar con GitHub.

Para comprobar la lógica de los avisos sin enviar mensajes, ejecuta `python tests/test-skills-alerts.py` en Windows o `python3 tests/test-skills-alerts.py` en macOS/Linux.
