# Changelog

## 1.4.1

- Migración condicionada de preferencias de espacio y retención mediante la API propia de Supervisor; las opciones antiguas de tareas no se reactivan.
- Expediente persistente de una operación, respaldo completo antes de intervenir, publicación sin reemplazar destinos inesperados y detección de interrupciones al iniciar.
- Revisión y confirmación explícitas para restituir el estado anterior o completar un mantenimiento verificable, conservando datos y reportes pendientes.
- Retención de respaldos únicamente tras operaciones exitosas y sobre copias previamente revisadas; se protegen las copias asociadas a recuperación.
- DEF-141-01: nueva comprobación del respaldo obligatorio durante el cierre y conservación del reporte no confirmado si se detecta una pérdida tardía.
- UX-141-01: resumen de recuperación y confirmación, alternativas adaptadas a la operación y expediente desplegable en Detalles técnicos.
- DEF-141-02: si falla la planificación requerida de recursos Lovelace, la recuperación indica el motivo, bloquea la continuación y permite restaurar el estado anterior solo si es verificable. Se conservan los expedientes de la revisión anterior.
- Catálogo 2026.12.30-1 con Mini Graph Card 0.14.1, Mushroom 5.5.1, Modern Circular Gauge 0.15.2 y Spook 6.2.1. Mushroom requiere Core 2026.9.0 y Spook requiere Core 2026.12.1.
- Expedientes de hasta 8 MiB para árboles grandes como Spook. Se conserva el formato de recuperación anterior y el límite de lectura de informes y metadatos de respaldo.

## 1.4.0

- Interfaz Ingress aprobada en laboratorio, incorporada al complemento oficial con el slug `ui_manager`.
- Consulta de las seis entradas del catálogo y copias conocidas, inventario local, diagnóstico y mantenimiento individual.
- Revisión y confirmación de eliminación y restauración con comprobación de estado y respaldo verificable.
- Cancelar o volver desde la revisión invalida la confirmación. Iniciar, actualizar o reiniciar deja la aplicación en espera.
- Actualización directa desde 1.3.0 con los componentes, reportes y respaldos existentes en /config; se ignoran las selecciones antiguas de acciones.
- Validación funcional comunicada por el propietario en HAOS amd64 con Core 2026.12.2, y validaciones automatizadas multi-arquitectura. Véase [VALIDACION.md](VALIDACION.md).

## 1.3.0

- Agregada selección de componentes conocidos para el inventario local, con detección de rutas y elección entre copias HACS y UI Manager.
- El reporte incluye repositorio, versión y huella aprobada del catálogo y resultado de comparación local.
- Conservado el inventario manual; los campos manuales no afectan a las selecciones conocidas.
- Agregada guía paso a paso y prompt para revisar resultados con ChatGPT.
- Corregida la descripción de Smart Entity Timer que mencionaba una versión anterior.

## 1.2.1

- Actualizado Smart Entity Timer a 1.0.3, SonoffLAN a 3.13.3 y Mushroom a 5.4.0; verificadas las huellas frente a las fuentes oficiales.
- Mini Graph Card 0.13.0 permanece sin cambios. Catálogo 2026.12.17-1.
- Sin cambios en la lógica de instalación y verificación.

## 1.2.0

- Actualizado Smart Entity Timer de `0.3.0` a `1.0.2`.
- Adoptada la nueva distribución todo en uno de Smart Entity Timer.
- Smart Entity Timer ahora incluye y registra automáticamente `custom:smart-entity-timer-card`.
- Eliminado Smart Entity Timer Card como componente independiente del catálogo.
- Eliminada la opción `smart_entity_timer_card` de la configuración y traducciones.
- Actualizada la huella de árbol aprobada de Smart Entity Timer a `316ae86335fd582c1d71883ba27484b8fdcad014aec8c257e73b7a4699756e81`.
- Actualizada la URL aprobada al tag `v1.0.2`.
- Actualizado `catalog_version` a `2026.08.14-1`.
- Documentada la limpieza única del recurso y carpeta de la tarjeta independiente usados por UI Manager 1.1.x.
- Conservado el mismo tipo Lovelace `custom:smart-entity-timer-card`, por lo que los dashboards existentes no requieren cambiar su YAML.
- Se mantiene Home Assistant `2026.7.0` como versión mínima para Smart Entity Timer.
- Smart Home UI Manager continúa en estado `stable`.

## 1.1.1

- Actualizada Smart Entity Timer Card de 0.2.2 a 0.3.0.
- Actualizada la URL del tag aprobado.
- Actualizada la huella SHA-256.
- Se mantiene Home Assistant 2026.7.0 como versión mínima.
- Sin cambios en la lógica de Smart Home UI Manager.

## 1.1.0

- Agregado Smart Entity Timer `0.3.0` como integración opcional, desactivada por defecto.
- Agregada Smart Entity Timer Card `0.2.2` como tarjeta opcional, desactivada por defecto.
- Configurado Home Assistant `2026.7.0` como mínimo para ambos componentes.
- Agregadas las huellas SHA-256 aprobadas obtenidas en laboratorio.
- La integración se descarga desde el tag inmutable `v0.3.0`; la tarjeta desde `dist/smart-entity-timer-card.js` del tag `v0.2.2`.
- Documentada la dependencia de la tarjeta respecto de Smart Entity Timer.
- Documentada la adopción desde HACS y la recomendación de no mantener dos gestores actualizando el mismo componente.
- Documentada la precaución especial para migraciones de Smart Entity Timer `0.2.x` a `0.3.0`.
- Conservada la aplicación en estado `stable`; los dos componentes nuevos permanecen desactivados por defecto para adopción controlada.

## 1.0.1

- Ampliada `DOCS.md` con un procedimiento breve y ejemplos para cada opción de configuración.
- Agregadas instrucciones completas para diagnóstico, mantenimiento, inventario SHA-256 y restauración.
- Documentada la equivalencia de rutas entre `/homeassistant` y `/config`.
- Agregada solución de errores frecuentes y una tabla central de rutas de reportes.
- Convertido `local_inventory_type` de texto libre a una lista seleccionable con `frontend` e `integration`.
- Mejoradas las descripciones en español e inglés de las opciones de inventario.
- Conservada sin cambios la lógica estable de instalación, actualización, reparación, respaldo y restauración de 1.0.0.

## 1.0.0

- Primera versión estable de Smart Home UI Manager.
- Promovida de `experimental` a `stable` después de validar actualización desde 0.7.0, instalación limpia, diagnóstico y mantenimiento normal.
- Validada en Home Assistant OS sobre arquitecturas `amd64` y `aarch64`.
- Validadas la compilación, publicación y verificación pública de las imágenes multi-arquitectura en GHCR.
- Confirmados cinco componentes administrados sin errores ni fallos de integridad.
- Conservada sin cambios funcionales la lógica aprobada en 0.8.0.
- Establecida como línea base para futuras versiones 1.x mediante versionado semántico.

## 0.8.0

- Agregada trazabilidad de versión, arquitectura, commit, fecha, repositorio e imagen ejecutada.
- Agregados metadatos OCI y variables internas de compilación a las imágenes.
- El diagnóstico previo valida que la trazabilidad de la imagen esté completa.
- Los reportes de diagnóstico y mantenimiento muestran la información de compilación.
- El workflow valida versión, imagen y entrada correspondiente en CHANGELOG.md.
- Agregada protección contra sobrescritura accidental de etiquetas ya publicadas.
- Agregada verificación pública de imágenes amd64, aarch64 y manifiesto multi-arquitectura.
- La verificación confirma plataformas, digests, etiquetas latest y metadatos OCI.
- Agregado resumen de publicación en GitHub Actions.
- Agregada documentación para publicar e instalar la aplicación en una instalación nueva de HAOS.

## 0.7.0

- Retirados los modos y archivos de pruebas controladas ya validados.
- Agregada distribución mediante imagen precompilada multi-arquitectura.
- Agregado workflow manual para construir `amd64` y `aarch64`.
- Agregada publicación en GitHub Container Registry.
- Agregada firma Cosign para imágenes y manifiesto multi-arquitectura.
- La instalación en Home Assistant ya no necesita compilar la imagen localmente.
- Conservados los modos operativos de diagnóstico, inventario, restauración y mantenimiento.

## 0.6.0

- Agregado diagnóstico previo antes del mantenimiento.
- El mantenimiento se bloquea si existen fallos críticos de catálogo, permisos, espacio o servicios internos.
- Agregado modo de solo diagnóstico sin modificación de componentes.
- Agregada prueba controlada y aislada del diagnóstico.
- Agregada retención de los últimos 20 reportes de diagnóstico.
- Agregada documentación README.md y DOCS.md.
- Agregadas traducciones en español e inglés para las opciones.
- Agregados icono y logotipo para la presentación en Home Assistant.

## 0.5.0

- Agregada comprobación de compatibilidad mínima con Home Assistant Core.
- La versión actual se obtiene mediante el proxy interno oficial de Home Assistant.
- Agregado el campo opcional `min_home_assistant` al catálogo `components.json`.
- Los componentes incompatibles se omiten antes de descargar o modificar archivos.
- Agregado el estado `INCOMPATIBLE` al reporte de mantenimiento.
- El reporte muestra la versión actual de Home Assistant, el mínimo requerido y el resultado de compatibilidad.
- SonoffLAN 3.12.2 requiere Home Assistant 2023.2.0 o posterior.
- Spook 5.0.0 requiere Home Assistant 2026.3.0 o posterior.
- Si no es posible consultar Home Assistant, los componentes con requisito mínimo no se modifican.
- Agregada una prueba controlada de solo lectura con un catálogo ficticio incompatible.
- La prueba confirma que el componente incompatible no se descarga ni se instala.

## 0.4.1

- Agregada la selección segura `latest_good` para restauraciones.
- `latest_good` omite automáticamente respaldos SUSPECT, UNKNOWN e INVALID.
- Los respaldos se clasifican como GOOD, SUSPECT o UNKNOWN.
- Los respaldos previos a una actualización se marcan como GOOD.
- Los respaldos creados antes de reparar una huella incorrecta se marcan como SUSPECT.
- Los respaldos previos a una restauración se clasifican comparando su SHA-256 con el catálogo aprobado.
- Agregado inventario de respaldos con fecha, versión, motivo, clasificación y SHA-256.
- El inventario se actualiza después de cada mantenimiento y restauración.
- Se conserva al menos el respaldo GOOD más reciente dentro del límite configurado.
- Agregada una prueba controlada y aislada para validar `latest_good` y la restauración.
- La prueba controlada no modifica integraciones reales.

## 0.4.0

- Agregada restauración manual de respaldos para integraciones personalizadas.
- La restauración funciona como un modo exclusivo y no ejecuta el mantenimiento normal.
- Se puede restaurar el respaldo más reciente o seleccionar uno por fecha.
- Antes de restaurar se crea un respaldo de seguridad de la integración actual.
- Agregados metadatos con versión y SHA-256 para respaldos nuevos.
- Los respaldos antiguos sin metadatos siguen siendo compatibles.
- Limitados los respaldos a un valor configurable entre 1 y 20 por integración.
- El valor predeterminado conserva los últimos 5 respaldos.
- Agregados reportes de restauración y retención de los últimos 20 reportes.
- Agregada validación para impedir inventario y restauración simultáneos.

## 0.3.0

- Agregado components.json como catálogo único de componentes.
- Versiones, URL, rutas de instalación y huellas SHA-256 se administran en un solo archivo.
- Agregado component_manager.py para procesar dinámicamente el catálogo.
- Eliminadas del run.sh las definiciones repetidas de componentes.
- El reporte de mantenimiento ahora obtiene nombres, opciones, rutas y huellas desde el catálogo.
- Agregada validación del esquema, campos obligatorios, URL HTTPS y huellas SHA-256.
- El mantenimiento se cancela si components.json es inválido.
- Se conserva el modo de inventario local de solo lectura.
- Se conserva el manejo independiente de errores y la reparación por integridad.

## 0.2.4

- Agregado modo de inventario local SHA-256 en solo lectura.
- Permite calcular la huella de tarjetas ya instaladas por HACS.
- Permite calcular la huella de integraciones ya instaladas por HACS.
- El modo de inventario no instala, actualiza, repara ni elimina componentes.
- Las rutas se limitan a la carpeta /config.
- Las integraciones se validan mediante manifest.json.
- Se generan reportes en /config/ui-manager/checksum-candidates.
- Se conservan los últimos 20 inventarios y latest.txt.
- El inventario local es exclusivo y omite el mantenimiento normal.

## 0.2.3

- Activada la validación SHA-256 para todos los componentes administrados.
- Fijadas las huellas aprobadas después de validarlas en dos instalaciones.
- Las descargas con contenido diferente se rechazan antes de instalarse.
- Los componentes instalados con huella incorrecta se reparan usando el paquete aprobado.
- Agregado el estado REPARADO al reporte de mantenimiento.
- El reporte muestra la huella aprobada, la instalada y el resultado de integridad.
- Retirado el código de la prueba controlada de fallo.

## 0.2.2

- Retirada la opción visible de prueba controlada de fallo.
- Agregado inventario SHA-256 de los componentes instalados.
- Las tarjetas utilizan la huella del archivo JavaScript.
- Las integraciones utilizan una huella determinista de su árbol de archivos.
- Se ignoran cachés de Python y archivos temporales.
- Las huellas todavía son informativas y no bloquean actualizaciones.

## 0.2.1

- Agregada una prueba controlada de fallo de descarga.
- La prueba utiliza una carpeta aislada y no modifica componentes reales.
- Cambiado el arranque a manual_only.
- La app no puede configurarse para iniciar automáticamente.
- Confirmado que los errores individuales no detienen el mantenimiento.

## 0.2.0

- Agregado manejo independiente de errores por componente.
- Un fallo ya no detiene el mantenimiento de los demás componentes.
- Agregado reporte de versiones anterior, objetivo y final.
- Agregados estados VERIFICADO, INSTALADO, ACTUALIZADO, OMITIDO y ERROR.
- Agregada validación de la versión interna de integraciones.
- Las descargas o paquetes inválidos conservan la versión anterior.
- El reporte se genera incluso cuando existen errores.

## 0.1.15

- Limitado el historial a los 20 reportes más recientes.
- latest.txt no se incluye dentro del límite.
- Los reportes históricos más antiguos se eliminan automáticamente.
- Agregado al registro el número de reportes eliminados.

## 0.1.14

- Agregados reportes de mantenimiento.
- El reporte muestra componentes activados, omitidos y versiones instaladas.
- El reporte indica si es necesario reiniciar Home Assistant Core.
- Se conserva un reporte con fecha y un archivo latest.txt.

## 0.1.13

- Corregido el reinicio continuo después del mantenimiento.
- Permitido desactivar manualmente el inicio al arrancar.
- La aplicación continúa ejecutándose una sola vez y se detiene al finalizar.

## 0.1.12

- La aplicación ahora funciona únicamente bajo ejecución manual.
- Eliminado el inicio automático con Home Assistant.
- La aplicación se detiene al finalizar el mantenimiento.
- Agregado un mensaje indicando si es necesario reiniciar Home Assistant Core.

## 0.1.11

- Agregadas opciones para activar o desactivar componentes.
- Cada instalación puede elegir las tarjetas e integraciones administradas.
- Desactivar un componente no elimina sus archivos existentes.
- Agregados mensajes de registro para componentes desactivados.

## 0.1.10

- Corregida la instalación de Spook.
- Ahora se utiliza el paquete oficial spook.zip.
- Agregado soporte para integraciones cuyos archivos están en la raíz del ZIP.
- Corregido el problema de versión interna 0.0.0 de Spook.
- Forzada una nueva compilación de la aplicación.

## 0.1.9

- Primer intento de corrección de la instalación de Spook.

## 0.1.8

- Agregado Spook 5.0.0.
- Instalación automática de la integración Spook.
- Agregados respaldo y restauración de versiones anteriores de Spook.

## 0.1.7

- Agregado SonoffLAN 3.12.2.
- Instalación automática de la integración SonoffLAN.
- Agregados respaldo y rollback para integraciones personalizadas.
- Agregada validación de archivos ZIP.

## 0.1.6

- Agregado Modern Circular Gauge 0.14.1.
- Instalación y registro automático de Modern Circular Gauge.

## 0.1.5

- Corregido el metadato de versión de la aplicación.
- Agregado el historial de cambios.

## 0.1.4

- Agregado Mushroom 5.2.2.
- Instalación y registro automático de Mushroom.

## 0.1.3

- Agregado el registro automático de recursos de los dashboards.

## 0.1.2

- Agregado Mini Graph Card 0.13.0.
- Instalación automática dentro de la carpeta de configuración.
