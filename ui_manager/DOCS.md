# Smart Home UI Manager 1.4.1

## Preferencias

En Configuración del complemento se muestran únicamente el espacio libre mínimo (200 MB por defecto, 50–5000) y el límite de respaldos de integración (5 por defecto, 1–20). Al actualizar desde 1.2.0, 1.3.0 o 1.4.0 con opciones antiguas persistidas, el esquema recupera las preferencias numéricas. El inicio manual consulta las opciones propias en Supervisor y retira las claves históricas reconocidas solo si los valores son válidos, coinciden con el fichero efectivo y la configuración se vuelve a verificar. No ejecuta tareas ni elimina respaldos durante este proceso.

Si la depuración queda pendiente, revisa la configuración y conserva los valores originales; no restablezcas predeterminados sin haberlos anotado y aceptado. Las opciones inválidas pueden impedir el arranque y deben corregirse en Configuración de Home Assistant. Si ya restableciste 1.4.0, introduce de nuevo las preferencias personalizadas que conozcas. Tras un error incierto, la aplicación vuelve a consultar antes de informar del resultado, sin repetir el POST a ciegas. Supervisor no ofrece una escritura condicional atómica para esta API: evita editar simultáneamente las opciones durante la migración. Las preferencias actuales se vuelven a consultar al revisar y confirmar mantenimiento.

Administra únicamente los seis componentes conocidos del catálogo: Mini Graph Card, Mushroom, Modern Circular Gauge, SonoffLAN, Spook y Smart Entity Timer (incluida su tarjeta dentro de la integración).

El catálogo fija Mini Graph Card 0.14.1, Mushroom 5.5.1, Modern Circular Gauge 0.15.2, SonoffLAN 3.13.3, Spook 6.2.1 y Smart Entity Timer 1.0.3. Mushroom requiere Core 2026.9.0 o posterior. UI Manager descarga el `mushroom.js` autónomo de la instalación manual. Marketplace dispone de un ZIP con módulos separados, por lo que su `mushroom.js` puede tener una huella distinta aunque la versión sea la misma. El inventario compara bytes y el catálogo mantiene separadas las rutas.

Spook 6.2.1 requiere Core 2026.12.1 o posterior. Tras agregar o actualizar sus archivos, reinicia Core. En una instalación nueva, añade Spook desde Ajustes > Dispositivos y servicios. En una actualización se conserva la entrada existente. Revisa en la documentación de Spook los cambios de descubrimiento y de herramientas de IA al pasar desde la versión 5. [Guía oficial de actualización](https://spook.boo/updating#from-spook-5-to-6)

## Instalar o actualizar el complemento oficial

1. En HAOS abre Ajustes > Complementos > Tienda de complementos. En el menú de tres puntos, pulsa Repositorios y añade `https://github.com/abel-smart-home/ha-apps` si aún no está agregado.
2. Busca Smart Home UI Manager, instala la versión 1.4.1 o pulsa Actualizar si ya tienes 1.4.0 o 1.3.0. Supervisor conserva el complemento oficial `ui_manager` y descarga la imagen para amd64 o aarch64.
3. Inicia y pulsa Abrir interfaz web. Ingress utiliza la autenticación de Home Assistant y está reservado a administradores.
4. Iniciar, reiniciar, instalar o actualizar la aplicación nunca desencadena mantenimiento. Las opciones persistentes de acción de 1.3.0 se ignoran. Las preferencias numéricas anteriores de espacio mínimo y retención de respaldos se respetan si siguen disponibles (valores predeterminados de 200 MB y 5 respaldos).

Los componentes, respaldos y reportes anteriores permanecen en sus ubicaciones existentes de /config. No hay migración de archivos al iniciar. Si otras herramientas muestran /homeassistant, dentro del complemento la ruta es /config.

## Consultar e instalar

En la interfaz, cada componente aparece con nombre, tipo, versión aprobada, estado de la copia, ruta y repositorio aprobado. En tarjetas hay una copia habitual de HACS y otra en la ruta UI Manager. Una integración tiene una carpeta compartida; su administrador no se puede asegurar por la ruta. La versión de una integración proviene de manifest.json. La versión de una tarjeta queda como desconocida, incluso si coincide su huella. La comparación usa SHA-256 del archivo JS o del árbol de archivos de integración, y no certifica el origen.

Pulsa Revisar instalación / actualización en la copia UI Manager o compartida. Confirma solo tras comprobar el destino. Se instala el componente elegido usando el catálogo, diagnóstico previo, compatibilidad y verificación de versión y huella. La descarga utiliza la versión fija del catálogo. Si cambia una integración, reinicia Core.

La confirmación caduca después de diez minutos, se consume al confirmar o cancelar y queda invalidada al reiniciar la aplicación. Cancelar y Volver a los componentes invalidan la revisión. Si el estado cambia antes de confirmar, vuelve a revisar.

## Operación interrumpida

Si se interrumpe el mantenimiento, al iniciar se muestra Operación pendiente. La app conserva el expediente de `/config/ui-manager/operations/pending.json`, los archivos temporales identificados, los respaldos y la evidencia disponible. Mientras la operación está pendiente se bloquean nuevas modificaciones y el diagnóstico que escribe reportes. El inicio solo detecta e informa del estado.

La escritura del expediente es atómica y mantiene las huellas completas, con un límite de 8 MiB. Los informes y metadatos de respaldo conservan su límite de 256 KiB. La recuperación puede leer los expedientes de las revisiones previas con su catálogo conocido e identidad verificada. Termina o revierte cualquier operación pendiente antes de bajar de versión.

1. Pulsa Revisar recuperación. Comprueba el componente, la operación original y el estado de la instalación, copia anterior, respaldo y recursos Lovelace. Abre Detalles técnicos para consultar el expediente, las huellas y los estados observados. Si hay diferencias externas, conserva los datos y revisa el aviso mostrado.
2. Si las verificaciones permiten recuperar el estado anterior, elige Restaurar estado anterior. Si es posible completar el trabajo, aparece Completar instalación, Completar actualización, Completar eliminación o Completar restauración, según la operación original. Cada alternativa explica sus consecuencias.
3. Revisa y confirma el resultado elegido. Cada interrupción adicional exige otra revisión y confirmación. Cancelar y reiniciar invalidan la autorización, no el expediente.
4. Comprueba el reporte final y los pasos de Core/HACS indicados. Los respaldos relacionados se conservan mientras sean necesarios. La retención se revisa antes de una instalación/actualización y se ejecuta después de su éxito, nunca al migrar o diagnosticar.

Una operación original solo se cierra como completada si su respaldo obligatorio sigue íntegro. Si desaparece o pierde integridad durante el cierre, se mantiene el expediente pendiente. Un reporte que ya se hubiera publicado y coincida exactamente con el expediente se conserva como archivo de evidencia con sufijo `.no-confirmado`. Si el identificador sigue pendiente, el reporte no acredita el éxito. Restaurar el estado anterior verificado puede completarse aun cuando el respaldo nuevo no llegara a publicarse.

Si un recurso Lovelace carece de identificador (por ejemplo, un recurso definido en YAML), o falla una planificación requerida, la recuperación muestra el motivo y omite la alternativa de completar la operación. Restaura el estado anterior si la revisión ofrece esa opción; si detecta un conflicto o no puede verificar los objetos, conserva el expediente y sigue el procedimiento manual. UI Manager no modifica YAML ni `.storage`. Los recursos ambiguos o no comprobados durante una eliminación que admite revisión manual conservan su tratamiento anterior.

El desistimiento, la restauración y el cierre son operaciones explícitas. La recuperación de una tarjeta interrumpida usa los archivos anterior y de respaldo verificados; la restauración ordinaria de tarjetas históricas sigue siendo manual. Las llamadas Lovelace se verifican individualmente. Un timeout se contrasta consultando de nuevo. Core no ofrece una transacción conjunta con el filesystem y puede cambiar recursos concurrentemente; evita otras modificaciones durante la operación.

### Resolución manual de expedientes no verificables

Si el journal es ilegible, hay un respaldo inválido, aparecen restos de 1.4.0 sin expediente o se detecta un cambio externo, no reinstales ni bajes de versión para eludir el bloqueo. Detén UI Manager y cualquier mantenimiento externo de la copia afectada, y crea antes una copia de seguridad de HAOS y de `/config/ui-manager/operations`, los respaldos, el reporte si existe y los temporales de ese componente. Conserva también los temporales de escrituras del journal, si existen.

Identifica la ruta canónica mediante el catálogo y compara su SHA-256 íntegro con una copia verificable. Para integraciones comprueba dominio, `manifest.json`, metadatos y archivos; el hash del catálogo no incluye todos los archivos de recuperación. Para tarjeta comprueba JS, marcador y recurso de HA. Una carpeta sin metadatos o un staging parcial no basta como respaldo de emergencia. Si no se puede acreditar una copia, usa una copia completa de HAOS o solicita revisión técnica; mantén el journal y los restos.

En caso de que la resolución administrativa haya restituido archivos verificables, reabre la interfaz y comprueba si la revisión permite cerrar la operación. Los expedientes corruptos o las rutas históricas no atribuibles requieren revisión manual: identifica y conserva los archivos/registro exactos en una copia de evidencia antes de retirar del área activa únicamente el expediente o los temporales ya resueltos con autorización explícita. Adjunta las huellas, rutas y acciones realizadas. No borres otras copias ni edites directamente `.storage` o los datos internos de HACS/Supervisor. Si se desconoce el resultado, mantén el bloqueo.

### Coexistencia en laboratorio

Para probar una actualización de Supervisor, conserva el mismo slug en una VM dedicada. Una instalación local con otro slug tiene preferencias propias y puede compartir los respaldos, reportes y componentes de `/config`. Detén las demás copias del complemento antes de ejecutar mantenimiento. El bloqueo de UI Manager es cooperante. HACS y Core pueden hacer cambios concurrentes, por lo que el complemento vuelve a verificar los estados observados antes de actuar.

## Laboratorio e inventario SHA-256

En la copia que deseas revisar, pulsa Inventario SHA-256. Si hay dos copias, se muestran separadas. El JS o árbol se lee sin modificarlo. El reporte incluye la versión detectada, la aprobada, la ruta, la comparación y el repositorio del catálogo. El botón de inventario manual admite excepciones dentro de www o custom_components; la versión indicada por el usuario se conserva como dato declarado.

Guarda el reporte de /config/ui-manager/operation-reports y compártelo junto con la URL de origen, versión/tag y procedimiento de instalación. Ejemplo de mensaje para ChatGPT:

> Revisa este inventario de laboratorio. Contrasta el repositorio original, tag, archivo exacto y el SHA-256. Distingue coincidencias y datos no verificados. Propón el cambio de catálogo para revisión manual antes de distribuir la versión.

La aprobación se realiza con una revisión del catálogo en GitHub, y posteriormente una nueva versión del complemento. El inventario nunca altera el catálogo ni distribuye la huella.

## Eliminar

1. Si el componente se administra con HACS, revisa HACS y sus registros. Para una integración, puedes quitar las entradas de configuración desde Ajustes > Dispositivos y servicios si ese es tu objetivo. Esto puede eliminar entidades y dispositivos. Si necesitas conservar esas entradas, déjalas y realiza solo el retiro de archivos.
2. Pulsa Revisar eliminación bajo la copia concreta. Comprueba los archivos y efectos, posibles referencias y recursos. Las referencias son búsqueda textual limitada y no se eliminan automáticamente.
3. Confirma una vez. Se verifica el respaldo antes de retirar el archivo o árbol. Para la tarjeta administrada por UI Manager, la aplicación intenta retirar un único recurso exacto mediante Core y verificarlo. Los recursos ambiguos, YAML o los administrados por HACS requieren revisión manual. La copia del recurso conocido queda registrada junto al archivo respaldado.
4. Consulta el resultado y el reporte. Comprueba HACS y Ajustes > Paneles > Recursos y elimina manualmente las referencias pendientes. Reinicia Core para integraciones; recarga el navegador para tarjetas. UI Manager no reinstala automáticamente. HACS conserva su propia selección y mantenimiento.

## Restaurar

Bajo una integración se listan los respaldos verificables, con el más reciente primero. Se muestra fecha, versión, clasificación, ruta y origen cuando consta; el origen antiguo puede ser desconocido. Las copias legacy sin metadatos se identifican como UNKNOWN o según clasificación existente, y se validan por dominio, manifest y huella calculada.

Revisa el respaldo seleccionado, la lista de archivos que se reemplazarán y confirma. Se crea un respaldo de seguridad si había archivos. Reinicia Core. La restauración recupera archivos de integración y no recupera configuración de entradas, dispositivos, entidades o credenciales.

Si eliminaste una tarjeta, el JS y el reporte del recurso quedan en /config/ui-manager/card-backups; la recuperación de tarjetas es manual, mediante copia del JS y gestión del recurso desde HA. No borres las carpetas de respaldo.

## Datos y limitaciones

El complemento utiliza /config/www, /config/custom_components y /config/ui-manager, incluidos los respaldos de integración y los reportes de diagnóstico/mantenimiento anteriores. Los reportes nuevos de consulta, inventario, eliminación y restauración se guardan en /config/ui-manager/operation-reports, y los respaldos de tarjetas en /config/ui-manager/card-backups.

- Los respaldos de eliminación/restauración no se purgan durante esas operaciones; el mantenimiento de integraciones puede aplicar el límite de respaldos configurado.
- La búsqueda de referencias es informativa. Puede omitir archivos incluidos de YAML, paneles o referencias dinámicas.
- No se editan registros internos de Home Assistant ni se administran dispositivos.
- Las comprobaciones de estado y enlaces reducen el riesgo, pero no bloquean modificaciones de otros procesos externos. Evita utilizar HACS u otra operación de archivos al mismo tiempo.
- Si falla una operación, revisa el reporte y cualquier ruta temporal indicada antes de repetirla.

## Retirar la alpha y migrar

1. Haz una copia de seguridad de la configuración de HAOS y resuelve cualquier operación pendiente desde la alpha.
2. Detén y desinstala únicamente Smart Home UI Manager ALPHA (slug local `ui_manager_alpha`). Elimina la carpeta `/addons/ui_manager_alpha` si ya no la necesitas. No elimines /config/ui-manager.
3. Actualiza el complemento oficial Smart Home UI Manager a 1.4.1, o instálalo desde el repositorio oficial.
4. Inicia el complemento y abre su interfaz. Comprueba las versiones y rutas antes de ejecutar ninguna operación.

Los archivos compartidos permanecen disponibles, incluidos los respaldos de integraciones y los reportes/respaldos de tarjetas históricos de /config/ui-manager/alpha-reports y /config/ui-manager/alpha-card-backups. Se conservan sin renombrarse ni moverse.

Consulta [la validación del candidato](VALIDACION.md).
