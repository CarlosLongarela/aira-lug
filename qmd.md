# QMD: configuración y pruebas

Esta guía complementa el [README de AIra Lug](README.md). QMD crea un índice local de los documentos Markdown para que los agentes puedan consultarlos mediante MCP. El vault es la fuente de verdad; el índice se mantiene en cada equipo.

## Modos de conexión

- **STDIO:** cada cliente inicia su propio proceso `qmd mcp`.
- **HTTP local compartido:** varios clientes pueden usar un único proceso QMD. Por ejemplo:

  ```sh
  qmd mcp --http --host 127.0.0.1 --port 8181
  ```

  Configura el cliente como HTTP transmitible con `http://127.0.0.1:8181/mcp`, sin encabezados ni autenticación. El ejemplo se limita al propio equipo: no lo expongas a la red o a Internet sin controles de acceso adecuados.

Comprueba el servidor en [http://127.0.0.1:8181/health](http://127.0.0.1:8181/health): la respuesta debe incluir `"status":"ok"`. Es una comprobación de disponibilidad, no de calidad de búsqueda ni de actualización del índice. Ejecuta `qmd status` y prueba una consulta desde el cliente.

El comando HTTP anterior se ejecuta en primer plano: al cerrar la terminal se detiene. Para mantenerlo disponible, configura el arranque en segundo plano para tu usuario y sistema operativo. El instalador actual del proyecto no lo configura. Si el servidor se detiene, inicia de nuevo el servicio o tarea que hayas configurado; si no existe, usa el comando anterior y revisa cualquier error. No arranques dos procesos en el mismo puerto. En Windows se ha probado un inicio sin consola al iniciar sesión; queda pendiente verificar el reinicio completo. En macOS y Linux esta configuración aún no se ha validado.

## Actualización del índice

Los hooks del vault ejecutan `scripts/qmd-refresh` tras determinados eventos de Git. El script ejecuta `qmd update`, `qmd embed` y `qmd status`; los cambios todavía no confirmados no disparan los hooks. Se necesita una reconciliación de respaldo para esos cambios y para recuperarse de errores. Consulta la sección de hooks y reconciliación del README.

Los refrescos del mismo repositorio y sus worktrees comparten un bloqueo; una ejecución concurrente espera hasta 300 segundos. Este bloqueo no coordina repositorios distintos ni procesos QMD lanzados al margen del script. Si queda un bloqueo tras un cierre forzoso, comprueba primero que no hay una actualización activa; la ubicación se obtiene con `git rev-parse --git-common-dir`.

## Pruebas de rendimiento

Mediciones realizadas en noviembre de 2026 en Windows, con QMD 2.9.0 y GPU NVIDIA. El índice contenía aproximadamente 644 documentos; los modelos usados fueron Qwen3-Embedding-0.6B Q8, Qwen3-Reranker-0.6B Q8 y qmd-query-expansion-1.7B Q4. Los tiempos dependen del equipo, la consulta, la caché y la carga.

![Comparativa de tiempos de búsqueda QMD: CLI Vulkan, CLI CUDA y MCP HTTP CUDA](assets/qmd-benchmarks.svg)

| Modalidad | CLI Vulkan, ms | CLI CUDA, ms | MCP CUDA, ms |
| --- | ---: | ---: | ---: |
| Híbrida estándar | 2659,76 | 2300,20 | 202,03 |
| Híbrida, 20 candidatos | 2569,29 | 2234,81 | 187,44 |
| Híbrida, 10 candidatos | 2616,41 | 2217,69 | 184,62 |
| Híbrida sin reranking | 2660,47 | 2236,66 | 197,40 |
| Estructurada, 10 candidatos | 2477,74 | 2053,40 | 54,46 |
| Estructurada sin reranking | 2416,49 | 2078,56 | 59,77 |

La columna Vulkan procede de **una sola ejecución** de la segunda tanda CLI. CUDA y MCP son **medias de tres ejecuciones** tras un calentamiento. Las pruebas CLI arrancan un proceso por consulta; MCP usa un servidor ya activo y consultas repetidas. Son pruebas exploratorias con muestras pequeñas y entornos de ejecución diferentes, no un ensayo controlado ni una medición de calidad de resultados. La diferencia no puede atribuirse exclusivamente a un componente.

En la misma prueba MCP, la búsqueda solo léxica promedió **19,99 ms** y la solo semántica **49,50 ms**; tampoco son equivalentes funcionalmente a una búsqueda híbrida. En seis consultas distintas, la primera tardó entre **249,67 y 2101,67 ms**, y la repetida entre **33,10 y 52,37 ms**. Estos datos muestran variabilidad y no establecen una garantía de latencia.

Otras mediciones puntuales: `qmd update` sin cambios tardó **0,554 s** y `qmd embed` sin trabajo pendiente **0,193 s**. Con CUDA se regeneraron 3459 fragmentos de 643 documentos en **82,1 s**. No se dispone de una medición equivalente de reconstrucción con Vulkan en esta serie, así que no se presenta como una comparación directa.

## CUDA y Vulkan

En la prueba, Vulkan funcionaba inicialmente. Tras instalar CUDA Toolkit 13.1, QMD detectó CUDA en la GPU NVIDIA y se obtuvieron las mediciones anteriores; una reconstrucción de embeddings seguida de `qmd doctor` reprodujo las tres muestras comprobadas. Esto describe aquella instalación y versión, no garantiza que CUDA esté disponible en otros equipos o después de cambios de entorno.

Si `qmd doctor` avisa de diferencias de vectores, investiga el backend, los modelos y el entorno antes de ejecutar una regeneración completa. `qmd embed -f` reconstruye los vectores y puede ser costoso; no lo ejecutes automáticamente por una advertencia sin valorar sus consecuencias.

## Estado y límites

- En Windows se comprobó la indexación tras crear y eliminar notas desde Obsidian Git y recibir una nota remota. Faltan pruebas reales de todos los hooks y de los otros sistemas.
- La automatización de escritura y sincronización de Hermes aún debe probarse con un repositorio y remoto de prueba antes de usarla de forma autónoma.
- La disponibilidad de `/health` no demuestra que el servidor se reinicie por sí solo tras un fallo o tras reiniciar el equipo.
