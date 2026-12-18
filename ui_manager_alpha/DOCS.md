# Smart Home UI Manager ALPHA 1.4.0-alpha.1

Esta aplicación administra únicamente los seis componentes del catálogo: Mini Graph Card, Mushroom, Modern Circular Gauge, SonoffLAN, Spook y Smart Entity Timer (incluida su tarjeta dentro de la integración).

## Instalar y retirar en HAOS

1. Haz una copia completa de HAOS en el laboratorio desde Ajustes > Sistema > Copias de seguridad. Detén el complemento estable si está ejecutando mantenimiento y desactiva su selección para componentes que quieras retirar.
2. Descarga el ZIP de la alpha y su archivo .sha256 en el pre-release. En PowerShell, ejecuta `Get-FileHash -Algorithm SHA256 .\ui-manager-alpha-1.4.0-alpha.1.zip` y compara el valor con el archivo .sha256.
3. Extrae la carpeta completa `ui_manager_alpha` del ZIP en la carpeta `addons` de HAOS (por ejemplo, mediante Samba o Terminal/SSH con acceso a complementos locales). Debe quedar `/addons/ui_manager_alpha/config.yaml`, junto con Dockerfile y archivos Python. No copies la carpeta estable.
4. En HAOS, Ajustes > Complementos > Tienda de complementos, abre el menú de tres puntos y pulsa Comprobar actualizaciones. Busca Smart Home UI Manager ALPHA en Complementos locales. Instálalo. Supervisor construirá la imagen local para la arquitectura de HAOS y necesitará acceso a Internet.
5. Inicia y pulsa Abrir interfaz web. Ingress utiliza la autenticación de HA y la interfaz está reservada a administradores. La aplicación queda en espera y no inicia tareas por sí sola.
6. Para retirarla, detén y desinstala exclusivamente Smart Home UI Manager ALPHA. Elimina después la carpeta local `/addons/ui_manager_alpha` si ya no la necesitas. Los datos de /config permanecen; revisa los componentes que hayas instalado, eliminado o restaurado. No borres /config/ui-manager.

## Consultar e instalar

En la interfaz, cada componente aparece con nombre, tipo, versión aprobada, estado de la copia, ruta y repositorio aprobado. En tarjetas hay una copia habitual de HACS y otra en la ruta UI Manager. Una integración tiene una carpeta compartida; su administrador no se puede asegurar por la ruta. La versión de una integración proviene de manifest.json. La versión de una tarjeta queda como desconocida, incluso si coincide su huella. El resultado de comparación usa SHA-256 del archivo JS o del árbol de archivos de integración, y no certifica el origen.

Pulsa Revisar instalación / actualización en la copia UI Manager o compartida. Confirma solo tras comprobar el destino. Se instala el componente elegido usando el catálogo, diagnóstico previo, compatibilidad y verificación de versión y huella del instalador existente. La descarga nunca elige automáticamente la última versión. Un reinicio de la aplicación solo vuelve a abrir la interfaz, sin selección permanente ni ejecución automática. Si cambia una integración, reinicia Core.

## Laboratorio

En la copia que deseas revisar, pulsa Inventario SHA-256. Si hay dos copias, se muestran separadas. El JS o árbol se lee sin modificarlo. El reporte incluye la versión detectada, la aprobada, la ruta, la comparación y el repositorio del catálogo. El botón de inventario manual admite excepciones dentro de www o custom_components; la versión indicada por el usuario se conserva como dato declarado.

Guarda el reporte de /config/ui-manager/alpha-reports y compártelo junto con la URL de origen, versión/tag y procedimiento de instalación. Ejemplo de mensaje para ChatGPT: «Revisa este inventario de laboratorio. Contrasta el repositorio original, tag y archivo exacto; distingue coincidencias y datos no verificados. Propón el cambio de catálogo para revisión manual». La aprobación se realiza fuera de HAOS mediante revisión del catálogo en GitHub y una nueva versión del complemento. El inventario nunca altera el catálogo ni distribuye la huella.

## Eliminar

1. Si el componente se administra con HACS, revisa HACS y sus registros. En una integración, antes de retirar archivos puedes eliminar las entradas de configuración desde Ajustes > Dispositivos y servicios si ese es tu objetivo. Esto puede eliminar entidades y dispositivos. Si necesitas conservar esas entradas, déjalas y realiza solo el retiro de archivos.
2. Pulsa Revisar eliminación bajo la copia concreta. Comprueba los archivos y efectos, posibles referencias y recursos. Las referencias son búsqueda textual limitada y no se eliminan automáticamente.
3. Confirma una vez. La revisión caduca después de diez minutos y se invalida si cambia el estado revisado. Se verifica el respaldo antes de retirar el archivo o árbol. Para la tarjeta administrada por UI Manager, intenta retirar un único recurso exacto mediante Core y verificarlo. Los recursos ambiguos, YAML o los administrados por HACS requieren revisión manual. La copia del recurso conocido queda registrada junto al archivo respaldado.
4. Consulta el resultado y el reporte. Comprueba HACS y Ajustes > Paneles > Recursos y elimina manualmente referencias pendientes. Reinicia Core para integraciones; recarga el navegador para tarjetas. La alpha no tiene mantenimiento persistente, por lo que no reinstalará automáticamente. En el estable debes desmarcar manualmente el componente; HACS conserva su propia selección y mantenimiento.

## Restaurar

Bajo una integración se listan los respaldos verificables, con el más reciente primero. Se muestra fecha, versión, clasificación, ruta y origen cuando consta; el origen antiguo puede ser desconocido. Las copias legacy sin metadatos se identifican como UNKNOWN o según clasificación existente, y se validan por dominio, manifest y huella calculada. Revisa el respaldo seleccionado, la lista de archivos que se reemplazarán y confirma. Se crea un respaldo de seguridad si había archivos. Reinicia Core. La restauración recupera archivos de integración y no recupera configuración de entradas, dispositivos, entidades o credenciales.

Si eliminaste una tarjeta, el JS y el reporte del recurso quedan en /config/ui-manager/alpha-card-backups; la recuperación de tarjetas es manual, mediante copia del JS y gestión del recurso desde HA. No borres las carpetas de respaldo.

## Archivos compartidos y límites

La alpha y el estable tienen slug y configuración propios. Comparten /config/www, /config/custom_components y /config/ui-manager, incluidos los respaldos de integración y los reportes de diagnóstico/mantenimiento de la versión estable. La alpha crea sus reportes en /config/ui-manager/alpha-reports y respaldos de tarjetas en /config/ui-manager/alpha-card-backups. Los registros de HA (recursos, entradas, entidades, dispositivos) son también compartidos. No ejecutes el estable, HACS ni otras modificaciones de archivos simultáneamente con una operación alpha. Los respaldos de eliminación/restauración no se purgan desde esas operaciones; el mantenimiento heredado puede aplicar su límite de 5 respaldos por integración.

La interfaz no administra dispositivos, ni busca componentes ajenos al catálogo. No edita directamente los registros internos. El diagnóstico de referencias puede omitir archivos incluidos de YAML, paneles o referencias dinámicas. Las comprobaciones de estado y enlaces reducen el riesgo, pero no constituyen bloqueo de otros procesos externos. Las operaciones son seriales dentro de la alpha. Si falla una operación, revisa el reporte y cualquier ruta temporal indicada antes de repetirla; no elimines archivos temporales de recuperación sin comprobar los respaldos.

## Plan de prueba de laboratorio

- Inicia y reinicia la alpha sin pulsar acciones: los componentes deben permanecer iguales.
- Consulta Mushroom y una integración; contrasta versiones, rutas y copia HACS/UI Manager.
- Genera inventario de dos copias de una tarjeta y de Smart Entity Timer. Compara SHA-256 y comparte reportes.
- Instala o actualiza un componente de prueba. Verifica catálogo, resultado de la comprobación de compatibilidad y recursos. Reinicia Core si procede.
- Revisa eliminación y cancela: el archivo debe permanecer. Confirma después de revisar, comprueba el respaldo y que no se reinstale al reiniciar la alpha. Examina referencias y recursos pendientes.
- Restaura una integración desde un respaldo anterior y comprueba la versión tras reiniciar Core.
- Comparte arquitectura, versión de HA Core y Supervisor, logs, reportes y cualquier comportamiento inesperado. Las pruebas físicas siguen pendientes.
