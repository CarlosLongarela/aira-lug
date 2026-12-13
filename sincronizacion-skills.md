# Sincronización de skills: Windows, macOS y VPS

Las skills se guardan en un repositorio **privado dedicado**, independiente del vault de Obsidian y del repositorio público AIRA-LUG. GitHub intercambia los commits; cada equipo usa su clon. El índice QMD del vault tiene su propio mantenimiento y no lo actualiza este sincronizador.

La instalación de macOS se ha validado con sincronización manual, intervalo automático, suspensión, reinicio e inicio de sesión y avisos reales de fallo/recuperación aceptados por Telegram. Windows y VPS quedaron operativos en su instalación anterior; esta sesión no los reinstaló ni volvió a ejecutar sus tareas. Los ejemplos siguientes son plantillas adaptables, no un inventario de rutas privadas ni una prueba de instalación en cualquier sistema.

## Requisitos y comportamiento

- Git en `PATH`, con soporte de `git rev-parse --path-format=absolute`, y Python 3.9 o posterior.
- Clon privado en `main`, remoto `origin` correcto e identidad Git configurada. El script está limitado a `main` y `origin/main`.
- Acceso SSH no interactivo desde **el entorno de la tarea**, no solo desde una terminal. No copiar claves entre equipos ni regenerarlas para resolver un fallo de la tarea.
- Carpeta estable para scripts, configuración privada, estado y registros, fuera del clon de skills y del repositorio público. Respaldarla al migrar; no dejar el agente apuntando a una carpeta temporal.
- En Hermes, declarar el clon en `skills.external_dirs` del perfil activo y de cada perfil que deba usarlo. No copiar las skills al directorio interno de built-ins.

[skills-sync.py](scripts/skills-sync.py) adquiere un bloqueo en el directorio Git común, comprueba rama y operaciones pendientes y consulta el remoto. Si hay archivos locales modificados, eliminados o nuevos no ignorados, los inspecciona, espera cinco segundos para detectar escrituras en curso y crea un commit. Hace fast-forward si solo hay commits remotos, o push normal si solo hay commits locales. Si ambas historias divergen, se detiene conservando los commits: no hace rebase, resolución automática ni force push.

Opera sobre **todo el clon**, no solo `SKILL.md`. Puede incluir referencias, scripts y otros archivos no ignorados. Bloquea algunos nombres/patrones de secretos, enlaces simbólicos, binarios y archivos de más de 10 MB, pero no detecta todos los secretos. Revisa lo que los agentes escriben. Si falla después de preparar archivos puede dejarlos preparados para revisión. El bloqueo coordina instancias del sincronizador, no editores ni otros procesos Git; cinco segundos estables no prueban que una edición haya terminado.

## Preparación común

Desde el clon privado, revisa `git status --short --branch`, `git remote -v` y `git branch -vv`. Actualiza referencias sin cambiar archivos:

```sh
git fetch --no-tags origin main
git rev-list --left-right --count HEAD...origin/main
```

La primera cifra son commits locales exclusivos; la segunda, remotos. Si hay cambios locales y commits remotos, integra conscientemente antes de automatizar: el script crea primero un commit local y puede detenerse por divergencia. No uses una primera ejecución automática para decidir cómo combinar ese trabajo.

Desde AIRA-LUG, ejecuta las pruebas aisladas (en Windows usa `python`):

```sh
python3 tests/test-skills-sync.py
python3 tests/test-skills-alerts.py
python3 tests/test-skills-alerts-cli.py
python3 tests/test-skills-launchagent.py
```

No usan GitHub ni credenciales: crean repositorios temporales. Cubren push, recepción fast-forward, bloqueo de nombre sensible, conservación de divergencias, umbral/deduplicación/recuperación de avisos y generación del LaunchAgent.

Copia `scripts/skills-sync.py` y, si usas avisos, `scripts/skills-sync-telegram.py` a la carpeta estable elegida. No reemplaces una instalación existente sin comparar versiones y guardar una copia privada. Los instaladores generales de AIRA-LUG **no crean estas tareas**.

## Telegram: configuración y prueba

[skills-sync-telegram.py](scripts/skills-sync-telegram.py) es el punto de entrada cuando se usan avisos: ejecuta el sincronizador como proceso hijo usando su mismo Python. Tras **dos ejecuciones consecutivas fallidas** intenta enviar un aviso; no lo repite mientras continúe el fallo y haya sido aceptado. Al recuperarse tras al menos dos fallos, intenta un mensaje de recuperación. Si no puede entregarlo, conserva el estado y reintenta en una ejecución posterior. La sincronización normal es silenciosa.

Guarda un JSON privado, fuera de ambos repositorios, con esta estructura y tus propios datos:

```json
{
  "bot_token": "TOKEN_DEL_BOT",
  "chat_id": "ID_NUMERICO_DEL_CHAT"
}
```

Crea el bot y abre el chat con él antes de probar. El módulo necesita un token de bot y un identificador numérico del chat; no adivines destinatarios ni pegues credenciales en incidencias. En macOS/Linux restringe el JSON y su carpeta al usuario (`chmod 600 archivo.json`, `chmod 700 carpeta`). En Windows usa la pestaña Seguridad para limitar el acceso al usuario de la tarea y a administradores autorizados. No incluyas secretos en los argumentos de procesos ni en los archivos de tareas/unidades.

La invocación común, con rutas absolutas adaptadas, es:

```sh
python3 /ruta/estable/skills-sync-telegram.py \
  --sync /ruta/estable/skills-sync.py --repo /ruta/clon-privado \
  --sync-log /ruta/privada/sync.log --alert-log /ruta/privada/alerts.log \
  --config /ruta/privada/telegram.json --state /ruta/privada/state.json \
  --device Mac
```

`--device` acepta `Windows`, `Mac` o `VPS`. Para VPS, `--container` y `--ssh-host` añaden instrucciones de acceso al aviso; son nombres de conexión, no claves. Usa un estado distinto por equipo. Los mensajes contienen la categoría del problema y **las rutas del clon y del registro**, pero no contenido de archivos ni la salida de Git. Esas rutas se envían a Telegram: usa un chat autorizado.

Para repetir la prueba real sin afectar las skills ni el estado de producción:

```sh
python3 tests/test-skills-alerts-cli.py --send --config /ruta/absoluta/privada/telegram.json
```

Ese comando envía dos mensajes etiquetados `[PRUEBA macOS]`, primero fallo y después recuperación, a través del módulo original y con repositorio/estado sintéticos. Comprueba el umbral de dos fallos, que un tercero no duplique el aviso y que una ejecución normal posterior no vuelva a avisar. Solo el adaptador de prueba antepone la etiqueta; el módulo instalado no cambia. Sin `--send` no se envía nada. Aceptación de la API no equivale a confirmación humana de recepción.

Un equipo apagado, un contenedor detenido o una tarea que no arranca **no pueden avisar por sí solos**. Telegram también puede fallar. Para detectar silencio completo se necesita vigilancia externa; este módulo no la proporciona.

## Windows: instalar y programar

Plantilla PowerShell para una instalación nueva. Cambia las tres primeras rutas; el clon privado y el JSON deben existir. Usa una carpeta estable propia, no el checkout público. Si ya existe la tarea, inspecciónala y respáldala antes de cambiarla; el ejemplo se niega a reemplazarla.

```powershell
$Aira = 'C:\ruta\aira-lug'
$Skills = 'C:\ruta\skills-privadas'
$Python = (Get-Command pythonw.exe -ErrorAction Stop).Source
$SyncHome = Join-Path $env:LOCALAPPDATA 'aira-skills-sync'
$TaskName = 'AIra Lug Skills Sync'
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    throw 'La tarea ya existe: revisa y guarda su configuración antes de modificarla.'
}
New-Item -ItemType Directory -Force $SyncHome | Out-Null
$Config = Join-Path $SyncHome 'telegram.json'
if (-not (Test-Path $Config)) { throw 'Crea el JSON privado y limita sus permisos antes de continuar.' }
foreach ($Name in @('skills-sync.py', 'skills-sync-telegram.py')) {
    $Target = Join-Path $SyncHome $Name
    if (Test-Path $Target) { throw "Ya existe $Target; compara las versiones." }
    Copy-Item (Join-Path $Aira "scripts\$Name") $Target
}
$Args = '"{0}" --sync "{1}" --repo "{2}" --sync-log "{3}" --alert-log "{4}" --config "{5}" --state "{6}" --device Windows' -f `
    (Join-Path $SyncHome 'skills-sync-telegram.py'), (Join-Path $SyncHome 'skills-sync.py'), `
    $Skills, (Join-Path $SyncHome 'sync.log'), (Join-Path $SyncHome 'alerts.log'), `
    $Config, (Join-Path $SyncHome 'state.json')
$PythonConsole = Join-Path (Split-Path $Python) 'python.exe'
# Prueba manual, esperando a que termine, con los mismos argumentos:
$Manual = Start-Process -FilePath $PythonConsole -ArgumentList $Args -Wait -PassThru -NoNewWindow
if ($Manual.ExitCode -ne 0) { throw 'La prueba manual falló: revisa los registros.' }
$Action = New-ScheduledTaskAction -Execute $Python -Argument $Args -WorkingDirectory $SyncHome
$User = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$Logon = New-ScheduledTaskTrigger -AtLogOn -User $User
$EveryFive = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$Principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger @($Logon, $EveryFive) -Principal $Principal -Settings $Settings
```

`python.exe` y `pythonw.exe` deben pertenecer a la misma instalación. La tarea usa `pythonw` y los procesos Git usan `CREATE_NO_WINDOW` para evitar consolas. Es una tarea de usuario con sesión iniciada; no demuestra ejecución sin sesión. Configura SSH para ese usuario y comprueba su disponibilidad al iniciar sesión, no solo cuando una terminal ya ha desbloqueado la clave.

```powershell
Start-ScheduledTask -TaskName 'AIra Lug Skills Sync'
Get-ScheduledTaskInfo -TaskName 'AIra Lug Skills Sync' |
    Select-Object LastRunTime, LastTaskResult, NextRunTime
Get-Content (Join-Path $SyncHome 'sync.log') -Tail 30
Get-Content (Join-Path $SyncHome 'alerts.log') -Tail 30
```

Comprueba una ejecución nueva correcta y después un intervalo natural sin `Start-ScheduledTask`. Un resultado antiguo `0` no basta. Repite tras reiniciar/iniciar sesión en tu instalación. En una actualización, conserva triggers, usuario y condiciones existentes si ya son adecuados; cambia solo la acción después de probarla.

## macOS: instalar y programar

El LaunchAgent es del usuario: arranca al iniciar sesión gráfica, no antes del login. Define tu clon y el Python real que usarás. `/usr/bin/python3` puede ser un lanzador de las herramientas de Apple; comprueba que existe y qué ejecuta. El Python elegido debe funcionar tanto manualmente como desde launchd.

Desde AIRA-LUG, para una instalación nueva con Telegram:

```sh
SKILLS_REPO="/ruta/absoluta/al/clon-privado"
PYTHON="/ruta/absoluta/al/python3"
SYNC_HOME="$HOME/Library/Application Support/aira-skills-sync"
SYNC_LOG="$HOME/Library/Logs/aira-skills-sync/sync.log"
SYNC_PLIST="$HOME/Library/LaunchAgents/eu.longarela.aira-skills-sync.plist"
umask 077
mkdir -p "$SYNC_HOME" "$(dirname "$SYNC_LOG")" "$(dirname "$SYNC_PLIST")"
# Antes de copiar, revisa cualquier instalación previa. cp -n no la actualiza.
cp -n scripts/skills-sync.py scripts/skills-sync-telegram.py "$SYNC_HOME/"
# Crea telegram.json en SYNC_HOME, rellena sus datos y limita permisos antes de seguir.
chmod 600 "$SYNC_HOME/telegram.json"
python3 scripts/skills-sync-launchagent.py \
  --python "$PYTHON" --script "$SYNC_HOME/skills-sync.py" \
  --repo "$SKILLS_REPO" --log "$SYNC_LOG" --output "$SYNC_PLIST" \
  --alerts "$SYNC_HOME/skills-sync-telegram.py" --config "$SYNC_HOME/telegram.json" \
  --state "$SYNC_HOME/state.json" --alert-log "$SYNC_HOME/alerts.log"
plutil -lint "$SYNC_PLIST"
```

El [generador](scripts/skills-sync-launchagent.py) se niega a reemplazar un plist existente. Mantiene configuración, estado y registros fuera del clon. Sin los cuatro argumentos de alertas genera una tarea que ejecuta solo el sincronizador. No hay que ejecutar ambos agentes: uno solo basta. Un JSON existente en otra carpeta privada estable también sirve; pasa su ruta a `--config` y consérvala tras reiniciar.

Prueba manualmente el mismo punto de entrada, argumentos y entorno que usará el agente:

```sh
PATH=/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin \
GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ControlMaster=no -o ControlPath=none' \
  "$PYTHON" "$SYNC_HOME/skills-sync-telegram.py" \
  --sync "$SYNC_HOME/skills-sync.py" --repo "$SKILLS_REPO" \
  --sync-log "$SYNC_LOG" --alert-log "$SYNC_HOME/alerts.log" \
  --config "$SYNC_HOME/telegram.json" --state "$SYNC_HOME/state.json" --device Mac
```

Solo tras revisar ese resultado:

```sh
launchctl bootstrap "gui/$(id -u)" "$SYNC_PLIST"
launchctl print "gui/$(id -u)/eu.longarela.aira-skills-sync"
tail -n 30 "$SYNC_LOG"
```

`RunAtLoad` solicita la primera ejecución al cargar; `StartInterval=300` solicita un ciclo cada cinco minutos. No garantiza una hora exacta ni ejecución durante suspensión. El generador fija `WorkingDirectory=/private/tmp`, rutas absolutas y SSH sin conexiones multiplexadas; esto evita depender del socket de una terminal, pero no configura claves ni reemplaza un agente SSH.

Comprueba un registro nuevo, `last exit code = 0`, un intervalo natural sin forzarlo y el estado de alertas `failures=0, alert_sent=false`. Después cierra/abre la tapa y verifica una ejecución posterior al despertar. Reinicia e inicia sesión y verifica una ejecución nueva **sin** `kickstart`, recarga ni ejecución manual. El Mac de esta instalación superó esas pruebas; cada instalación debe repetirlas.

### Permisos de privacidad de macOS

Si Git falla con `Unable to read current working directory: Operation not permitted`, la prueba manual desde Terminal puede seguir funcionando: no acredita permisos de launchd. Consulta desde Terminal el registro TCC después de un intento:

```sh
/usr/bin/log show --last 2m --style compact --info \
  --predicate 'subsystem == "com.apple.TCC" AND (eventMessage CONTAINS[c] "python" OR eventMessage CONTAINS[c] "git")'
```

En la instalación validada, el proceso final era Python dentro de Xcode, pero TCC atribuía la tarea al bundle `com.apple.dt.Xcode`. Dar acceso a python3.9 o Python.app no bastó. Tras autorizar **Xcode** en Ajustes del Sistema → Privacidad y seguridad → Acceso total al disco, el agente funcionó. Ese permiso abarca Xcode y sus herramientas y debe decidirlo el usuario. No generalices el destinatario: confirma la aplicación responsable de tu instalación. No publiques registros completos, que contienen rutas privadas; no cambies el clon ni desactives protecciones para ocultar el error.

Para recargar después de un permiso cambiado puede usarse `launchctl kickstart -k "gui/$(id -u)/eu.longarela.aira-skills-sync"`. Esa ejecución forzada no sustituye la comprobación de intervalo ni la de inicio de sesión.

## VPS Linux: temporizador del host y Hermes en Docker

El patrón validado previamente utiliza scripts y clon en almacenamiento persistente del contenedor. El host ejecuta systemd y llama a `docker exec --user hermes`. No instales otro sincronizador en paralelo dentro del contenedor. Conserva su configuración real si ya existe y revisa sus unidades antes de modificar nada.

Para una nueva instalación, adapta nombre del contenedor, Python, rutas internas, usuario y SSH. El ejemplo supone scripts en `/opt/data/skills-sync`, clon en `/opt/data/skills` y configuración/estado/registros en `/opt/data/skills-sync`, todos persistentes. Copia allí ambos scripts, prepara el JSON con permisos restrictivos y configura SSH para el usuario `hermes` dentro del contenedor. No guardes tokens ni claves en las unidades.

Primero prueba desde el host la misma orden de la unidad (sustituye `NOMBRE_CONTENEDOR`):

```sh
docker exec --user hermes --env 'GIT_SSH_COMMAND=ssh -o BatchMode=yes -o ControlMaster=no -o ControlPath=none' \
  NOMBRE_CONTENEDOR python3 /opt/data/skills-sync/skills-sync-telegram.py \
  --sync /opt/data/skills-sync/skills-sync.py --repo /opt/data/skills \
  --sync-log /opt/data/skills-sync/sync.log --alert-log /opt/data/skills-sync/alerts.log \
  --config /opt/data/skills-sync/telegram.json --state /opt/data/skills-sync/state.json --device VPS
```

Plantilla `/etc/systemd/system/aira-skills-sync.service` en el host, que debe crear un administrador tras revisar que no existe otra unidad:

```ini
[Unit]
Description=Sincronización privada de skills y avisos Telegram
Wants=network-online.target
After=network-online.target docker.service
Requires=docker.service

[Service]
Type=oneshot
ExecStart=/usr/bin/docker exec --user hermes --env "GIT_SSH_COMMAND=ssh -o BatchMode=yes -o ControlMaster=no -o ControlPath=none" NOMBRE_CONTENEDOR python3 /opt/data/skills-sync/skills-sync-telegram.py --sync /opt/data/skills-sync/skills-sync.py --repo /opt/data/skills --sync-log /opt/data/skills-sync/sync.log --alert-log /opt/data/skills-sync/alerts.log --config /opt/data/skills-sync/telegram.json --state /opt/data/skills-sync/state.json --device VPS
TimeoutStartSec=15min
```

Plantilla `/etc/systemd/system/aira-skills-sync.timer`:

```ini
[Unit]
Description=Sincronizar skills cada cinco minutos

[Timer]
OnBootSec=2min
OnUnitInactiveSec=5min
Unit=aira-skills-sync.service

[Install]
WantedBy=timers.target
```

Comprueba las unidades con `systemd-analyze verify` antes de activarlas. Las siguientes operaciones requieren privilegios de administración en el host:

```sh
systemd-analyze verify /etc/systemd/system/aira-skills-sync.service /etc/systemd/system/aira-skills-sync.timer
systemctl daemon-reload
systemctl start aira-skills-sync.service
systemctl enable --now aira-skills-sync.timer
systemctl status aira-skills-sync.timer
systemctl status aira-skills-sync.service
journalctl -u aira-skills-sync.service -n 50 --no-pager
```

Comprueba además los registros dentro del volumen y un intervalo natural. Un contenedor parado, renombrado, sin red o sin volumen puede impedir llegar al módulo Telegram; el host necesita vigilancia independiente si debe avisar también de esos fallos. Adapta selección de claves en SSH, sin incluirlas en los archivos públicos.

## Resolver divergencias y fallos

Pausa la tarea, conserva commits y una copia privada de archivos modificados/nuevos. Un `git diff` no incluye archivos nuevos. Examina `git log --left-right HEAD...origin/main`, los diffs de ambos lados y los solapamientos. Ensaya la integración en una rama o clon aislado y resuelve cada conflicto con conocimiento del contenido. Comprueba las skills resultantes y conserva el historial antes de un push normal. No uses reset, force push, stash automático ni mezclas a ciegas para desbloquear la tarea. Reanuda cuando no haya operación pendiente ni cambios preparados y la relación con origin/main sea la esperada.

Si hay `skills-sync.lock`, comprueba si otra ejecución sigue activa. Solo si no existe ninguna y el bloqueo quedó abandonado valora retirarlo del directorio Git común (`git rev-parse --git-common-dir`). No lo borres con un sincronizador activo.

Si la sincronización funciona y Telegram no, revisa el registro de avisos, formato y permisos del JSON, acceso HTTPS y el chat del bot. No regeneres credenciales ni publiques su contenido como primer paso. Si el estado de avisos es ilegible, la sincronización continúa sin avisos y queda constancia en su registro: conserva el archivo para diagnóstico. El estado usa un archivo temporal y sustitución; da permiso de escritura a su carpeta. No ejecutes simultáneamente varias instancias del módulo sobre el mismo estado.

Las pruebas aisladas demuestran envío/recepción por Git. En la instalación real del Mac se enviaron sus cambios integrados y se verificó la alineación con GitHub. No se repitió desde macOS una edición de ida y vuelta por Windows y VPS; tampoco se afirma una prueba de reinicio de esos sistemas en esta sesión.

## Reversión

Detén la programación antes de restaurar la acción anterior. Conserva scripts, plist/unidades/acción y registros previos en una copia privada. No borres el clon, commits, claves ni configuración de Hermes.

- Windows: `Disable-ScheduledTask -TaskName 'AIra Lug Skills Sync'`. Conserva la acción con `(Get-ScheduledTask -TaskName 'AIra Lug Skills Sync').Actions` o exporta la tarea antes de editar. Para restaurar, recupera su acción y habilita con `Enable-ScheduledTask`.
- macOS: `launchctl bootout "gui/$(id -u)/eu.longarela.aira-skills-sync"`; restaura el plist anterior y carga con `launchctl bootstrap "gui/$(id -u)" /ruta/al/plist`. No hagas bootstrap sobre un agente ya cargado.
- VPS, desde el host como administrador: `systemctl disable --now aira-skills-sync.timer`; comprueba si el servicio sigue activo y espera a que termine. Restaura la unidad anterior, `systemctl daemon-reload` y `systemctl enable --now aira-skills-sync.timer`.

Para retirar solo Telegram, cambia la acción para llamar a `skills-sync.py --repo ... --log ...` y prueba el mismo punto de entrada manual/programado. Conserva configuración y estado privados para poder volver atrás. Tras cualquier restauración vuelve a verificar registro nuevo y resultado.
