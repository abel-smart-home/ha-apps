# Validación de Smart Home UI Manager

## Evidencia histórica de 1.4.1-alpha.1

La revisión de laboratorio `2fcdfc8aaf3714fb77843ca2438f0c5dc3b90bd5` incluye las correcciones DEF-141-01, UX-141-01 y DEF-141-02. Su matriz cerró 73/73, incluida la confirmación del propietario de las doce comprobaciones F13 en Raspberry Pi 5. Las comprobaciones nativas de la alpha y su revisión de publicación se conservan en sus ejecuciones de CI. [CI de la alpha](https://github.com/abel-smart-home/ha-apps/actions/runs/51173012690) · [Publicación de la alpha](https://github.com/abel-smart-home/ha-apps/actions/runs/51175228997)

El candidato de catálogo `85607aab2d99640354d3074fe51b4e8dbb78d863` validó las tres tarjetas actualizadas en HAOS 18.4 con Core 2026.12.4. Sus suites Linux dieron 85/85 en amd64 nativo y aarch64 emulado. Estas evidencias se atribuyen a esos commits. La CI estable comprueba el código consolidado en ambos runners nativos.

## Validación histórica de laboratorio de 1.4.0

El propietario del repositorio autorizó el cierre de la fase experimental y confirmó que la validación funcional del candidato ha sido satisfactoria en HAOS **amd64, Home Assistant Core 2026.12.2**. No se dispone de un registro individual de cada prueba física, por lo que se conserva la confirmación tal como se comunicó.

### Candidato validado

- Rama experimental: `alpha/ui-manager-1.4.0`.
- Tag experimental: `v1.4.0-alpha.1`.
- Commit exacto: [435666df4a7d380832aec047c4c65a67f5cee65f](https://github.com/abel-smart-home/ha-apps/commit/435666df4a7d380832aec047c4c65a67f5cee65f).
- SHA-256 del ZIP experimental publicado: `bdefcc689b664cb6dbe8b9510e914e17f715fae52c517ae15590bc87475fa733`.
- [Flujo CI del candidato](https://github.com/abel-smart-home/ha-apps/actions/runs/50196098888): compilaciones para amd64 y aarch64, 16 pruebas automatizadas correctas y catálogo/runtime verificados en ambas imágenes. GitHub publicó el pre-release y el ZIP; se verificó localmente el SHA-256 del archivo descargado.

### Consolidación estable de 1.4.0

Se traslada la interfaz aprobada y el mismo catálogo al complemento oficial `ui_manager`. Se conserva el montaje /config y se mantienen los datos anteriores. La selección de acciones es explícita; las opciones antiguas de ejecución se ignoran. Se añade la invalidación del token al cancelar o volver desde la revisión.

Las pruebas automatizadas de migración simulan opciones de 1.3.0 y archivos de componentes, reportes y respaldos existentes, comprueban que el inicio/reinicio no los modifica, que las confirmaciones se invalidan y que la instalación individual no hereda selecciones antiguas.

La compilación y verificación pública se realizan con el [workflow estable](https://github.com/abel-smart-home/ha-apps/actions/workflows/build-ui-manager.yaml). La validación física del candidato fue en amd64; la verificación de aarch64 y del comportamiento de migración de la versión consolidada es automatizada.
