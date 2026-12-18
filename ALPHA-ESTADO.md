# Smart Home UI Manager 1.4.0-alpha.1

Pre-release de laboratorio basado en v1.3.0, con nombre y slug propios. El complemento local incluye una interfaz Ingress y seis componentes conocidos, consulta de copias, inventario SHA-256, instalación aprobada y diagnóstico. El retiro y la restauración requieren revisión, confirmación de un solo uso y respaldo comprobado.

El arranque solo sirve la interfaz. La alpha no tiene selección persistente de mantenimiento. Comparte /config con UI Manager y HACS; desactiva manualmente el componente en el estable si quieres evitar reinstalaciones externas. Los respaldos de integración son compatibles con los existentes cuando el dominio, manifest y metadatos son válidos. La restauración de tarjetas es manual.

La compilación CI aislada comprueba linux/amd64 y linux/arm64 (aarch64), catálogo y pruebas unitarias. Este flujo no publica imágenes en GHCR. El ZIP contiene el complemento local exacto de la etiqueta y se publica con un archivo SHA-256 tras completar la matriz. Las pruebas en HAOS real, la interacción con Ingress y Core, y el comportamiento con HACS siguen pendientes de laboratorio.

Consulta ui_manager_alpha/DOCS.md para instalar, probar, revisar el alcance de las operaciones y retirar la alpha.
