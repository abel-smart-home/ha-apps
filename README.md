# Smart Home UI Manager

Versión estable 1.4.1 para Home Assistant OS.

Instala, actualiza, consulta e inventaría seis componentes conocidos desde su catálogo aprobado. Ofrece eliminación y restauración con revisión y confirmación, mediante una interfaz integrada en Home Assistant.

- Mini Graph Card, Mushroom y Modern Circular Gauge.
- SonoffLAN, Spook y Smart Entity Timer, que incluye su propia tarjeta.

El complemento comienza en espera. Cada intervención necesita una acción explícita en la interfaz. La versión instalada detectada y la versión aprobada aparecen por separado. El inventario de laboratorio permite obtener huellas sin modificar los componentes.

## Instalación o actualización

Añade el repositorio [Abel Smart Home Apps](https://github.com/abel-smart-home/ha-apps) a la tienda de complementos de HAOS, instala Smart Home UI Manager, inícialo y pulsa Abrir interfaz web.

Si ya tienes 1.4.0 o 1.3.0, pulsa Actualizar en el complemento oficial `ui_manager`. Los componentes, respaldos y reportes permanecen en sus rutas de `/config`. Si utilizaste la alpha, comprueba sus operaciones pendientes y retira la copia local antes de iniciar la versión oficial.

Consulta [la documentación completa](ui_manager/DOCS.md) para todos los procedimientos y [la validación de laboratorio](ui_manager/VALIDACION.md) para conocer la evidencia del candidato.

## Distribución

Las imágenes precompiladas para amd64 y aarch64 se publican en `ghcr.io/abel-smart-home/smart-home-ui-manager`. GitHub Actions verifica la publicación, plataformas, etiquetas, metadatos y ejecución de ambas arquitecturas.

El archivo [components.json](ui_manager/components.json) contiene las versiones, URLs fijas, requisitos y huellas aprobadas. La tarjeta integrada de Smart Entity Timer se gestiona dentro de su integración.
