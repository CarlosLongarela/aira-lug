# Sincronización de skills entre equipos

Las skills personales pueden mantenerse en un repositorio Git privado, independiente del vault de Obsidian. Cada equipo usa su propio clon y GitHub actúa como punto de intercambio. El índice QMD del vault y su mantenimiento son procesos diferentes.

En la instalación actual, la sincronización está configurada en Windows y en el VPS. **El agente del Mac está instalado y su ejecución real ya ha terminado correctamente**. El módulo Telegram ya se ha recuperado; su configuración y validación en macOS siguen pendientes; la recuperación tras suspensión está comprobada; el arranque del agente tras reinicio e inicio de sesión también está comprobado.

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

## macOS: preparación con LaunchAgent

Requisitos: Git con soporte de `--path-format=absolute`, Python 3, sesión gráfica del usuario y acceso SSH no interactivo al remoto privado. Hermes debe incluir el clon en `skills.external_dirs` del perfil activo; no hace falta copiar las skills a su carpeta interna. Revisa cada perfil por separado. No cambies la configuración de Hermes si ya apunta al clon correcto.

Antes de ejecutar el sincronizador, consulta sin alterar archivos:

```sh
git -C "$SKILLS_REPO" status --short --branch
git -C "$SKILLS_REPO" remote -v
git -C "$SKILLS_REPO" branch -vv
GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ControlMaster=no -o ControlPath=none' \
  git -C "$SKILLS_REPO" fetch --no-tags origin main
git -C "$SKILLS_REPO" rev-list --left-right --count HEAD...origin/main
```

Define `SKILLS_REPO` como la ruta absoluta de tu clon privado. `fetch` actualiza referencias locales, pero no el directorio de trabajo. Si hay cambios locales y commits remotos, **no inicies la tarea**: el sincronizador publicado crea primero un commit local y después se detiene por divergencia. Revisa e integra los cambios conscientemente antes de automatizar.

Una vez resuelta la integración, instala el script en una ruta estable y prepara el plist. Los comandos siguientes se ejecutan desde la raíz de AIRA-LUG. Sus variables y archivos generados son locales: no los añadas al repositorio público.

```sh
SYNC_HOME="$HOME/Library/Application Support/aira-skills-sync"
SYNC_LOG="$HOME/Library/Logs/aira-skills-sync/sync.log"
SYNC_PLIST="$HOME/Library/LaunchAgents/eu.longarela.aira-skills-sync.plist"
mkdir -p "$SYNC_HOME" "$(dirname "$SYNC_LOG")" "$(dirname "$SYNC_PLIST")"
# Comprueba antes que no exista una instalación anterior que debas conservar.
cp -n scripts/skills-sync.py "$SYNC_HOME/skills-sync.py"
python3 scripts/skills-sync-launchagent.py \
  --python /usr/bin/python3 --script "$SYNC_HOME/skills-sync.py" \
  --repo "$SKILLS_REPO" --log "$SYNC_LOG" --output "$SYNC_PLIST"
plutil -lint "$SYNC_PLIST"
```

El generador se niega a reemplazar un plist existente. Si ya hay un script instalado, compara sus versiones: `cp -n` no lo actualiza. Selecciona otro Python absoluto si `/usr/bin/python3` no está disponible. El plist no contiene secretos. Define `PATH` y SSH sin conexiones multiplexadas; esto evita depender del socket de una terminal, pero no sustituye la configuración de claves o del agente SSH. Nunca copies una clave privada para corregir un fallo de autenticación.

Prueba manualmente el mismo script, argumentos y entorno que usará launchd:

```sh
PATH=/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin \
GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ControlMaster=no -o ControlPath=none' \
  /usr/bin/python3 "$SYNC_HOME/skills-sync.py" --repo "$SKILLS_REPO" --log "$SYNC_LOG"
```

Solo tras revisar ese resultado, activa el agente:

```sh
launchctl bootstrap "gui/$(id -u)" "$SYNC_PLIST"
launchctl kickstart "gui/$(id -u)/eu.longarela.aira-skills-sync"
launchctl print "gui/$(id -u)/eu.longarela.aira-skills-sync"
tail -n 30 "$SYNC_LOG"
```

`RunAtLoad` ejecuta al cargar el agente y `StartInterval=300` solicita un ciclo cada cinco minutos. No garantiza una hora exacta ni ejecución durante suspensión o sin sesión iniciada. Comprueba el registro después de un intervalo natural, tras volver de suspensión y después de cerrar e iniciar sesión. `last exit code = 0` debe corresponder a una ejecución nueva; un resultado anterior no demuestra el estado actual. Si macOS deniega acceso a Documents, revisa los permisos de privacidad del proceso que ejecuta la tarea; no cambies el clon ni desactives protecciones para ocultar el error.

## Estado de alertas en el Mac

El módulo original y sus pruebas ya están publicados en `main`, commit `eb17c7c`. Se han recuperado y las pruebas de umbral, deduplicación, recuperación y reintento pasan en el Mac. También se probaron mensajes reales etiquetados de fallo y recuperación, aceptados por Telegram, con un repositorio y estado sintéticos separados; un adaptador local prefijó la etiqueta al envío sin modificar el módulo original. El módulo original ya está instalado en el agente del Mac: se verificaron su ejecución manual, la ejecución al cargar y un intervalo natural con código 0, sin fallos pendientes en el estado de alertas. El arranque tras reinicio e inicio de sesión se verificó posteriormente.

Mantén configuración de alertas, estado de fallo/recuperación y registros fuera de ambos repositorios, con permisos restringidos al usuario. No incluyas tokens ni identificadores de chat en ejemplos públicos. No es necesario regenerar credenciales. Para la prueba real deben etiquetarse claramente los avisos de fallo y recuperación y utilizarse un repositorio sintético y un estado separado del de producción. No confundir aceptación por Telegram con confirmación humana de recepción.

## Reversión

En macOS, detén el agente antes de retirar archivos:

```sh
launchctl bootout "gui/$(id -u)/eu.longarela.aira-skills-sync"
```

Después conserva el plist, script y registros en una copia privada o retíralos si ya no los necesitas. No borres el clon, sus commits ni credenciales. En Windows, deshabilita la tarea con `Disable-ScheduledTask -TaskName 'AIra Lug Skills Sync'`; para restaurarla usa `Enable-ScheduledTask` y vuelve a comprobar su acción. En el host Linux, `systemctl disable --now aira-skills-sync.timer` detiene futuras ejecuciones; comprueba si el servicio sigue activo y espera a que termine antes de retirar su configuración. Para restaurar, `systemctl enable --now aira-skills-sync.timer`. Estos comandos son un procedimiento; no se han vuelto a ejecutar en Windows ni en el VPS desde macOS.

## Qué hacer si se detiene

Revisa el registro y ejecuta `git status --short --branch` en el clon afectado. Si hay divergencia, conserva los commits y archivos locales, examina los cambios de ambos lados y resuelve la integración de forma consciente antes de reanudar la tarea. No uses `push --force` ni descartes cambios para desbloquearla.

Si el registro indica que existe `skills-sync.lock`, puede haber otra ejecución activa o un bloqueo abandonado por una interrupción. Comprueba primero que no hay ningún sincronizador ejecutándose. Solo entonces valora eliminar ese directorio de bloqueo dentro del directorio Git común mostrado por `git rev-parse --git-common-dir`.

Las pruebas realizadas cubren commits y push, actualización fast-forward, bloqueo de un nombre sensible y conservación de cambios divergentes en repositorios temporales. Las tareas reales de Windows y del VPS se han ejecutado sin cambios; aún falta una prueba de ida y vuelta entre máquinas y validar el comportamiento tras reinicios.

Para repetir las pruebas aisladas desde la raíz de AIra Lug, ejecuta `python tests/test-skills-sync.py` en Windows o `python3 tests/test-skills-sync.py` en macOS/Linux. Crean repositorios temporales sin conectar con GitHub.

## Resolver cambios locales y remotos sin pérdidas

Pausa primero la tarea correspondiente. Guarda una copia privada de los archivos modificados y nuevos, además de un diff binario y las referencias de los commits; un `git diff` por sí solo no incluye archivos nuevos. No guardes estas copias dentro de AIRA-LUG. Examina `git log --left-right HEAD...origin/main`, los diffs de ambos lados y los archivos que se solapan. Una rama de revisión o un clon aislado permite ensayar la integración. Resuelve cada conflicto con conocimiento del contenido; comprueba las skills resultantes y conserva el historial antes de enviar mediante push normal. No uses reset, force push ni stash automático como solución de la tarea. Reanuda únicamente cuando no haya operación Git pendiente ni cambios preparados y la relación con origin/main sea la esperada.

La validación de push y recepción debe hacerse primero con `python3 tests/test-skills-sync.py`, que utiliza remotos locales sintéticos. Una prueba real entre equipos necesita una modificación inocua acordada en el repositorio privado y verificar el commit recibido en cada equipo; no se debe confundir con una ejecución sin cambios.

Para validar el generador: `python3 tests/test-skills-launchagent.py`. Comprueba argumentos con espacios, intervalo, rechazo de sobrescritura y registro externo. La comprobación aislada en macOS pasó la invocación manual y `plutil -lint`. La carga inicial del agente sintético falló; posteriormente se instaló el agente real desde Terminal. El diagnóstico de permisos y la validación del agente real se describen a continuación.

Tras revisar e integrar los cambios locales y remotos del clon privado del Mac, se validó el sincronizador público sobre ese clon: push normal de los commits de integración y una segunda ejecución sin cambios, con el árbol limpio y alineado con `origin/main`. Esta comprobación manual se complementó con la instalación del agente desde Terminal por el usuario y el diagnóstico TCC descrito a continuación. El módulo original ya se ha recuperado; falta configurar y validar sus avisos en macOS.

### Diagnóstico de permisos de macOS comprobado

En la prueba real, launchd consiguió ejecutar el script pero Git fallaba con `Unable to read current working directory: Operation not permitted`. La concesión de acceso a los binarios Python no bastó. El registro de privacidad TCC identificó la aplicación responsable como Xcode (`com.apple.dt.Xcode`), que contenía el intérprete y Git. Tras conceder manualmente acceso total al disco a Xcode, una nueva ejecución del agente terminó correctamente. Ese permiso abarca Xcode y sus herramientas; debe decidirlo el usuario. No se deben conceder permisos sucesivos por conjetura: confirma la aplicación responsable en el registro del equipo.

Para consultar atribución y denegaciones desde Terminal:

```sh
/usr/bin/log show --last 2m --style compact --info \
  --predicate 'subsystem == "com.apple.TCC" AND (eventMessage CONTAINS[c] "python" OR eventMessage CONTAINS[c] "git")'
```

La aplicación responsable puede diferir del ejecutable final. El resultado depende de la instalación de Python/Git y no debe generalizarse a todas las máquinas. No publiques los registros completos: pueden contener rutas personales. El agente del Mac se configuró con el intérprete directo de Xcode y `WorkingDirectory=/private/tmp`; esos dos cambios solos no resolvieron el bloqueo. Se conserva el sincronizador público sin módulo Telegram.

La validación posterior confirmó dos ejecuciones reales correctas: la solicitada manualmente a launchd y la del siguiente intervalo natural de cinco minutos, sin nuevo kickstart. Ambas registraron `Already synchronized`; el agente devolvió código 0 y el clon permaneció limpio y alineado con el remoto. El agente queda cargado. La recuperación tras suspensión se validó posteriormente; el arranque tras reinicio e inicio de sesión se verificó posteriormente.

### Comprobación tras suspensión

Se contrastaron los eventos de `pmset -g log` con el registro del sincronizador. Tras una suspensión por cierre de tapa y la posterior reactivación, el agente ejecutó automáticamente un nuevo ciclo correcto en menos de cinco minutos, sin `kickstart`, recarga ni ejecución manual. El contador de launchd aumentó, el último código fue 0 y el clon permaneció limpio y alineado. Esto acredita la recuperación tras la suspensión observada, no la ejecución continua mientras el equipo duerme ni el inicio de sesión.

Para comprobar la lógica de los avisos sin enviar mensajes, ejecuta `python tests/test-skills-alerts.py` en Windows o `python3 tests/test-skills-alerts.py` en macOS/Linux.

### Comprobación tras reinicio

Tras reiniciar el Mac e iniciar sesión, sin ejecutar el sincronizador ni recargar el agente manualmente, launchd registró una primera ejecución correcta del módulo Telegram. Se comprobó `RunAtLoad=true`, código de salida 0, un nuevo `Already synchronized` posterior al reinicio, registros de errores y alertas vacíos y estado de alertas sin fallos pendientes. El clon permaneció limpio y alineado. El silencio de Telegram en una ejecución normal es el comportamiento esperado; los envíos reales de prueba de fallo y recuperación se habían validado antes del reinicio.
