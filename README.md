# Smart Home UI Manager

Herramienta estable de mantenimiento manual para instalaciones de Home Assistant OS.

**Estado de la versión:** `1.2.0 stable`.

Permite instalar, actualizar, verificar y reparar tarjetas de interfaz e integraciones personalizadas previamente aprobadas, sin instalar HACS en los equipos de clientes.

## Funciones principales

- Catálogo central de versiones, URLs y huellas SHA-256.
- Validación de compatibilidad con Home Assistant Core.
- Diagnóstico previo de permisos, espacio, catálogo y servicios internos.
- Instalación y reparación de componentes seleccionados.
- Registro automático de recursos de dashboard para tarjetas administradas por UI Manager.
- Respaldos y restauración segura de integraciones.
- Inventario local de huellas SHA-256.
- Selector cerrado para elegir inventario `frontend` o `integration`.
- Manual integrado con procedimientos de actualización y equivalencias de rutas.
- Reportes históricos de mantenimiento y diagnóstico.
- Imagen precompilada multi-arquitectura para `amd64` y `aarch64`.
- Trazabilidad de versión, arquitectura, commit, fecha e imagen ejecutada.
- Verificación pública posterior a cada publicación en GHCR.

La aplicación funciona bajo ejecución manual, realiza la tarea seleccionada y se detiene.

## Ruta de configuración dentro de la aplicación

Smart Home UI Manager accede a la configuración mediante:

```text
/config
```

Aunque otras herramientas muestren `/homeassistant`, las rutas introducidas en esta aplicación deben comenzar con `/config`.

## Smart Entity Timer todo en uno

Smart Home UI Manager `1.2.0` adopta **Smart Entity Timer 1.0.2** como integración todo en uno.

Smart Entity Timer incluye dentro de la propia integración:

- La lógica de temporizadores.
- La configuración de entidades.
- La tarjeta `custom:smart-entity-timer-card`.
- El archivo JavaScript del frontend.
- El registro automático del recurso Lovelace.

Por lo tanto, **Smart Entity Timer Card ya no se administra como componente independiente**.

La integración se instala en:

```text
/config/custom_components/smart_entity_timer
```

y sirve su tarjeta desde una ruta administrada por la propia integración:

```text
/smart_entity_timer_static/smart-entity-timer-card.js?v=<VERSION>
```

Los dashboards existentes que usan:

```yaml
type: custom:smart-entity-timer-card
```

continúan usando el mismo tipo de tarjeta.

Smart Entity Timer permanece desactivado por defecto en UI Manager para permitir adopción controlada y requiere Home Assistant `2026.7.0` o posterior.

Las versiones, URLs, requisitos y huellas SHA-256 aprobadas se mantienen en `ui_manager/components.json`, que actúa como fuente de verdad del catálogo.

## Migración desde UI Manager 1.1.x

Las instalaciones que utilizaron Smart Entity Timer Card como componente separado deben realizar una limpieza única:

1. Eliminar de **Ajustes → Paneles → Recursos** el recurso antiguo que apunte a:

```text
/local/ui-components/smart-entity-timer-card/smart-entity-timer-card.js
```

2. Eliminar la carpeta antigua:

```text
/config/www/ui-components/smart-entity-timer-card/
```

3. Si la tarjeta también estaba instalada mediante HACS, retirar el recurso independiente de HACS y desinstalar ese repositorio de tarjeta.

4. Ejecutar Smart Home UI Manager `1.2.0` con:

```yaml
smart_entity_timer: true
```

5. Reiniciar Home Assistant Core.

La integración registrará su propia tarjeta al iniciar.

## Distribución

La imagen multi-arquitectura se publica en:

```text
ghcr.io/abel-smart-home/smart-home-ui-manager
```

GitHub Actions construye las imágenes `amd64` y `aarch64`, publica el manifiesto genérico y comprueba que las referencias públicas contengan los metadatos esperados.

Consulta [`ui_manager/DOCS.md`](ui_manager/DOCS.md) para conocer cada opción, inventario SHA-256, actualización de componentes, diagnóstico, restauración, migración y solución de errores frecuentes.
