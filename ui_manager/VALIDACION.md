# Validación de laboratorio de 1.4.0

El propietario del repositorio autorizó el cierre de la fase experimental y confirmó que la validación funcional del candidato ha sido satisfactoria en HAOS **amd64, Home Assistant Core 2026.12.2**. No se dispone de un registro individual de cada prueba física, por lo que se conserva la confirmación tal como se comunicó.

## Candidato validado

- Rama experimental: `alpha/ui-manager-1.4.0`.
- Tag experimental: `v1.4.0-alpha.1`.
- Commit exacto: [435666df4a7d380832aec047c4c65a67f5cee65f](https://github.com/abel-smart-home/ha-apps/commit/435666df4a7d380832aec047c4c65a67f5cee65f).
- SHA-256 del ZIP experimental publicado: `bdefcc689b664cb6dbe8b9510e914e17f715fae52c517ae15590bc87475fa733`.
- [Flujo CI del candidato](https://github.com/abel-smart-home/ha-apps/actions/runs/50196098888): compilaciones para amd64 y aarch64, 16 pruebas automatizadas correctas y catálogo/runtime verificados en ambas imágenes. GitHub publicó el pre-release y el ZIP; se verificó localmente el SHA-256 del archivo descargado.

## Consolidación estable

Se traslada la interfaz aprobada y el mismo catálogo al complemento oficial `ui_manager`. Se conserva el montaje /config y se mantienen los datos anteriores. La selección de acciones es explícita; las opciones antiguas de ejecución se ignoran. Se añade la invalidación del token al cancelar o volver desde la revisión.

Las pruebas automatizadas de migración simulan opciones de 1.3.0 y archivos de componentes, reportes y respaldos existentes, comprueban que el inicio/reinicio no los modifica, que las confirmaciones se invalidan y que la instalación individual no hereda selecciones antiguas.

La compilación y verificación pública se realizan con el [workflow estable](https://github.com/abel-smart-home/ha-apps/actions/workflows/build-ui-manager.yaml). La validación física del candidato fue en amd64; la verificación de aarch64 y del comportamiento de migración de la versión consolidada es automatizada.
