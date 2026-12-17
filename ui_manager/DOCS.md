# Documentación de Smart Home UI Manager

## Propósito

Smart Home UI Manager es una herramienta manual de mantenimiento para Home Assistant OS. Instala, valida, actualiza, repara, diagnostica, inventaría y restaura componentes personalizados aprobados por el instalador.

La aplicación está pensada para ejecutarse durante mantenimiento y detenerse al terminar.

> **Fuente de verdad:** las versiones, URLs, SHA-256, rutas y requisitos mínimos aprobados están en `ui_manager/components.json`.

---

# Ajustes recomendados

Mantén normalmente:

- **Iniciar al arrancar:** desactivado.
- **Watchdog:** desactivado.
- **Actualización automática:** desactivada.

Actualiza Smart Home UI Manager mientras esté detenido. Guarda la configuración y presiona **Iniciar** una sola vez.

---

# Regla principal de rutas

Dentro de Smart Home UI Manager, la configuración de Home Assistant está montada en:

```text
/config
```

| Ruta vista en otras herramientas | Ruta dentro de UI Manager |
|---|---|
| `/homeassistant/www/...` | `/config/www/...` |
| `/homeassistant/custom_components/...` | `/config/custom_components/...` |
| `/homeassistant/configuration.yaml` | `/config/configuration.yaml` |

---

# Modos de operación

Los modos especiales son exclusivos.

| Opción | Operación |
|---|---|
| `local_inventory_enabled: true` | Solo calcula SHA-256 |
| `restore_backup_enabled: true` | Solo restaura un respaldo |
| `diagnostic_only_enabled: true` | Solo ejecuta diagnóstico |
| Los tres en `false` | Mantenimiento normal |

Después de utilizar un modo especial, vuelve a desactivarlo.

---

# Diagnóstico

Configuración:

```yaml
diagnostic_only_enabled: true
local_inventory_enabled: false
restore_backup_enabled: false
```

Reporte:

```text
/config/ui-manager/diagnostics/latest.txt
```

Cuando termine:

```yaml
diagnostic_only_enabled: false
```

Úsalo después de instalar o actualizar UI Manager, antes de mantenimiento importante o cuando cambie Home Assistant OS/Core.

---

# Espacio libre mínimo

Valor recomendado:

```yaml
minimum_free_space_mb: 200
```

Rango:

```text
50 a 5000 MB
```

Si no hay espacio suficiente, UI Manager se detiene antes de modificar componentes.

---

# Inventario local SHA-256

## Selección sencilla de componentes conocidos (1.3.0)

1. En **Configuración**, activa **Inventario local SHA-256**. Desactiva **Solo diagnóstico** y **Restaurar respaldo**.
2. En **Componente para inventariar**, selecciona `mushroom`, `mini_graph_card`, `modern_circular_gauge`, `sonofflan`, `spook` o `smart_entity_timer`.
3. Para una tarjeta, deja **Origen de la tarjeta** en `automatico`. Si hay copias de HACS y UI Manager, el inventario se detiene y te pide seleccionar `hacs` o `ui_manager`. Si eliges un origen que no existe, informa el error; no sustituye otra copia.
4. Guarda e inicia la aplicación. El inventario lee los archivos y se detiene. No instala ni actualiza componentes.
5. Abre `/config/ui-manager/checksum-candidates/latest.txt`. Comprueba la fecha: si hubo un error antes de generar el reporte, `latest.txt` puede ser de una ejecución anterior. El registro muestra el error.
6. Al terminar, desactiva el inventario antes de ejecutar mantenimiento normal.

La selección conocida obtiene del catálogo el nombre, tipo, ruta administrada, repositorio, versión aprobada y huella aprobada. La ruta de HACS es conocida por componente y se comprueba si existe. Las integraciones comparten `/config/custom_components/<dominio>`; el selector de origen solo cambia la ruta de las tarjetas.

La versión indicada, nombre, tipo y ruta manuales se ignoran al seleccionar un componente conocido: si quedaron datos de una búsqueda anterior, no se presentan como datos de la nueva. Para inventariar otro componente, selecciona `manual` y llena esos campos como se explica abajo.

**Interpretación:** «Versión aprobada en catálogo» es la versión que administra UI Manager; no implica que sea la más reciente en GitHub. La versión detectada de integración se lee de `manifest.json`; la de un JS puede no estar disponible. Una huella diferente solo indica contenido diferente: puede ser otra versión o una modificación. La comparación local no consulta GitHub y no demuestra por sí sola que se trate de una actualización oficial.

## Compartir resultados con ChatGPT

Copia el reporte completo y pégalo después de este texto. Si conoces la versión que acabas de instalar en HACS, escríbela también; si no, indica «desconocida».

```text
Ayúdame a revisar este inventario de Smart Home UI Manager.
Componente y versión que creo haber instalado en HACS: [nombre y versión, o desconocida].
Compara la versión y huella local con el catálogo aprobado y con la publicación oficial del creador en GitHub. Comprueba la URL, el tag, la estructura y el SHA-256 del archivo o árbol según corresponda. Distingue lo comprobado de lo que falta verificar; no confundas la huella de un ZIP con la de la carpeta instalada. Indica si hay una versión candidata y qué pasos faltan antes de actualizar el catálogo. No modifiques el repositorio ni mi instalación sin que te lo pida.

Reporte:
[pega aquí el contenido completo de latest.txt]
```

Puedes repetirlo para otros componentes y compartir todos sus reportes juntos. Revisa el contenido antes de compartirlo; las rutas pueden revelar nombres de archivos de tu instalación.

Activa:

```yaml
local_inventory_enabled: true
```

Reporte:

```text
/config/ui-manager/checksum-candidates/latest.txt
```

Al terminar:

```yaml
local_inventory_enabled: false
```

## Tipo `frontend`

Se utiliza para un archivo individual, normalmente JavaScript.

Ejemplo con Mushroom:

```yaml
local_inventory_enabled: true
local_inventory_type: frontend
local_inventory_name: Mushroom
local_inventory_version: 5.2.2
local_inventory_path: /config/www/community/lovelace-mushroom/mushroom.js
```

La huella corresponde al archivo instalado.

## Tipo `integration`

Se utiliza para una carpeta de integración que contiene `manifest.json`.

Ejemplo con Smart Entity Timer 1.0.2:

```yaml
local_inventory_enabled: true
local_inventory_type: integration
local_inventory_name: Smart Entity Timer
local_inventory_version: 1.0.2
local_inventory_path: /config/custom_components/smart_entity_timer
```

La huella corresponde al árbol completo de archivos instalado.

Para Smart Entity Timer 1.0.2, esa huella incluye también el frontend integrado dentro de:

```text
/config/custom_components/smart_entity_timer/www/
```

La huella aprobada para el catálogo 1.2.0 es:

```text
316ae86335fd582c1d71883ba27484b8fdcad014aec8c257e73b7a4699756e81
```

> Para integraciones, no compares la huella del árbol instalado con la huella del ZIP descargado. Son conceptos diferentes.

---

# Cómo obtener la URL correcta de un componente

No todos los proyectos publican sus archivos de la misma forma.

Regla principal:

> Usa una URL fija asociada a una versión o tag. No uses `main`, `master` o `latest`.

## Caso A: asset de GitHub Release

Ejemplo: Mushroom.

Patrón:

```text
https://github.com/ORGANIZACION/REPOSITORIO/releases/download/TAG/ARCHIVO
```

Ejemplo:

```text
https://github.com/piitaya/lovelace-mushroom/releases/download/v5.2.2/mushroom.js
```

Procedimiento:

1. Abre el repositorio.
2. Entra a **Releases**.
3. Abre la versión exacta.
4. Confirma que el asset exista.
5. Copia su enlace de descarga.
6. Si GitHub publica un `digest` SHA-256, compáralo con el inventario local.

## Caso B: archivo dentro de un tag

Patrón:

```text
https://raw.githubusercontent.com/ORGANIZACION/REPOSITORIO/refs/tags/TAG/RUTA/ARCHIVO
```

Procedimiento:

1. Abre el repositorio.
2. Selecciona el tag exacto.
3. Navega hasta el archivo.
4. Pulsa **Raw**.
5. Copia la URL.
6. Confirma que la ruta no haya cambiado.

## Caso C: ZIP automático de un tag

Usado por integraciones cuyo repositorio contiene:

```text
custom_components/<dominio>/
```

Patrón:

```text
https://github.com/ORGANIZACION/REPOSITORIO/archive/refs/tags/TAG.zip
```

Smart Entity Timer 1.0.2 usa:

```text
https://github.com/abel-smart-timer/smart-entity-timer/archive/refs/tags/v1.0.2.zip
```

Para una integración:

- `version` debe coincidir con `manifest.json`.
- `integration_id` debe coincidir con el dominio instalado.
- `source_folder` debe identificar la carpeta correcta.
- `sha256` debe ser la huella del árbol instalado.

## Caso D: ZIP adjunto a una release

Patrón:

```text
https://github.com/ORGANIZACION/REPOSITORIO/releases/download/TAG/PAQUETE.zip
```

Úsalo cuando el proyecto publique un paquete oficial compatible y verifiques su estructura.

---

# URLs que no debes usar

Evita:

```text
.../main/...
.../master/...
.../latest/...
```

La relación aprobada debe ser:

```text
versión fija
+
URL fija
+
SHA-256 aprobada
```

---

# Actualizar manualmente un componente existente

Para una actualización rutinaria:

1. Prueba la nueva versión en HACS/laboratorio.
2. Lee las notas de release.
3. Confirma la versión real instalada.
4. Obtén la SHA-256 con inventario local.
5. Obtén una URL fija del tag o release.
6. Actualiza en `components.json`:
   - `version`
   - `url`
   - `sha256`
   - `catalog_version`
7. Si cambió el requisito, actualiza `min_home_assistant`.
8. Incrementa la versión de UI Manager.
9. Actualiza `CHANGELOG.md`.
10. Ejecuta build sin publicar.
11. Publica la imagen.
12. Prueba primero en laboratorio.

Detén el procedimiento rutinario si cambia:

- el nombre del archivo;
- la carpeta;
- la estructura del ZIP;
- el dominio de la integración;
- una dependencia obligatoria;
- la versión mínima de Home Assistant;
- el mecanismo de instalación;
- una migración estructural.

---

# Smart Entity Timer 1.0.2: integración + tarjeta

Desde Smart Entity Timer 1.x, UI Manager administra **un único componente**:

```text
smart_entity_timer
```

No existe una opción independiente `smart_entity_timer_card` en UI Manager 1.2.0.

La estructura instalada es conceptualmente:

```text
/config/custom_components/smart_entity_timer/
├── manifest.json
├── frontend.py
├── ...
└── www/
    └── smart-entity-timer-card.js
```

La integración sirve y registra automáticamente la tarjeta como recurso Lovelace.

Ruta del frontend:

```text
/smart_entity_timer_static/smart-entity-timer-card.js?v=1.0.2
```

Tipo de tarjeta de dashboard:

```yaml
type: custom:smart-entity-timer-card
```

El YAML de los dashboards no necesita cambiar por haber integrado la tarjeta dentro de la integración.

Configuración de UI Manager:

```yaml
smart_entity_timer: true
```

Después de instalar, actualizar o reparar Smart Entity Timer, reinicia Home Assistant Core.

---

# Migración desde UI Manager 1.1.x

UI Manager 1.1.x podía administrar por separado:

```text
smart_entity_timer
smart_entity_timer_card
```

UI Manager 1.2.0 elimina el segundo componente.

## Limpieza única necesaria

Antes o durante la transición a Smart Entity Timer 1.0.2:

1. Ve a:

```text
Ajustes → Paneles → Recursos
```

2. Elimina el recurso antiguo si apunta a:

```text
/local/ui-components/smart-entity-timer-card/smart-entity-timer-card.js
```

También elimina cualquier recurso independiente de HACS que cargue la tarjeta antigua.

3. Elimina la carpeta:

```text
/config/www/ui-components/smart-entity-timer-card/
```

4. Si HACS instaló la tarjeta separada, desinstálala y elimina su carpeta independiente bajo:

```text
/config/www/community/
```

5. Ejecuta UI Manager 1.2.0 con:

```yaml
smart_entity_timer: true
```

6. Reinicia Home Assistant Core.

7. Comprueba que Home Assistant haya registrado:

```text
/smart_entity_timer_static/smart-entity-timer-card.js?v=1.0.2
```

8. Recarga completamente el navegador o reinicia la Companion App.

> UI Manager no elimina automáticamente componentes que desaparecen del catálogo. La limpieza de la tarjeta independiente es una migración única.

---

# Restauración de integraciones

Activa:

```yaml
restore_backup_enabled: true
restore_component: smart_entity_timer
restore_backup: latest_good
```

IDs de integración actualmente administrables:

```text
sonofflan
spook
smart_entity_timer
```

Valor recomendado:

```yaml
restore_backup: latest_good
```

Reporte:

```text
/config/ui-manager/restore-reports/latest.txt
```

Después de restaurar una integración, reinicia Home Assistant Core.

---

# Retención de respaldos

Valor recomendado:

```yaml
max_integration_backups: 5
```

Rango:

```text
1 a 20
```

Los respaldos se crean antes de actualizar, reparar o restaurar una integración existente.

---

# Componentes administrados

## Frontend

```text
Mini Graph Card
Mushroom
Modern Circular Gauge
```

## Integraciones

```text
SonoffLAN
Spook
Smart Entity Timer
```

Smart Entity Timer incluye su propia tarjeta y no aparece como frontend independiente.

---

# Adopción desde HACS

HACS puede seguir utilizándose en laboratorios para:

- probar nuevas versiones;
- validar compatibilidad;
- calcular SHA-256;
- detectar cambios antes de modificar el catálogo.

Evita que HACS y UI Manager actualicen simultáneamente el mismo componente en un equipo de cliente.

Para Smart Entity Timer, HACS y UI Manager utilizan:

```text
/config/custom_components/smart_entity_timer
```

Una vez adoptado por UI Manager, evita actualizar esa misma integración mediante HACS en ese equipo.

---

# Mantenimiento normal

Usa:

```yaml
diagnostic_only_enabled: false
local_inventory_enabled: false
restore_backup_enabled: false
```

UI Manager:

1. Ejecuta diagnóstico.
2. Valida `components.json`.
3. Comprueba Home Assistant Core.
4. Omite componentes incompatibles.
5. Instala componentes ausentes.
6. Actualiza versiones anteriores.
7. Repara huellas incorrectas.
8. Registra recursos de frontend administrados.
9. Genera respaldos de integraciones cuando corresponde.
10. Genera el reporte.
11. Actualiza inventarios.
12. Se detiene.

Reporte:

```text
/config/ui-manager/reports/latest.txt
```

---

# Reportes

| Reporte | Ruta |
|---|---|
| Mantenimiento | `/config/ui-manager/reports/latest.txt` |
| Diagnóstico | `/config/ui-manager/diagnostics/latest.txt` |
| Inventario SHA-256 | `/config/ui-manager/checksum-candidates/latest.txt` |
| Restauración | `/config/ui-manager/restore-reports/latest.txt` |
| Inventario de respaldos | `/config/ui-manager/backups/inventory/latest.txt` |

---

# Solución rápida de problemas

## `/homeassistant` no existe

Usa la ruta equivalente bajo:

```text
/config
```

## La integración no contiene `manifest.json`

La ruta de inventario debe apuntar a la carpeta concreta de la integración.

Ejemplo:

```text
/config/custom_components/smart_entity_timer
```

## SHA-256 diferente

No apruebes la actualización hasta comprobar:

- versión correcta;
- tag correcto;
- URL fija correcta;
- artefacto oficial;
- ausencia de modificaciones locales;
- segunda comprobación cuando sea posible.

## La tarjeta aparece dos veces o existe un error de custom element

Comprueba **Ajustes → Paneles → Recursos**.

Para Smart Entity Timer 1.0.2 debe quedar activo el recurso de la integración:

```text
/smart_entity_timer_static/smart-entity-timer-card.js?v=1.0.2
```

Elimina recursos antiguos independientes de `/local/ui-components/...` o HACS.

## Cuándo reiniciar Home Assistant Core

Reinicia después de instalar, actualizar, reparar o restaurar una integración. Para frontend independiente normalmente basta con recargar el navegador.

---

# Publicar una nueva versión de UI Manager

1. Actualiza los archivos del repositorio.
2. Incrementa `version` en `ui_manager/config.yaml`.
3. Incrementa `catalog_version` cuando cambie `components.json`.
4. Actualiza `CHANGELOG.md`.
5. Ejecuta GitHub Actions con:

```text
publish=false
allow_overwrite=false
```

6. Confirma:
   - Validate and initialize
   - Build amd64
   - Build aarch64

7. Ejecuta:

```text
publish=true
allow_overwrite=false
```

8. Confirma:
   - Validate and initialize
   - Build amd64
   - Build aarch64
   - Publish multi-architecture manifest
   - Verify public publication

9. Actualiza primero una instalación de laboratorio.
10. Ejecuta diagnóstico y mantenimiento.
11. Crea el GitHub Release.
12. Distribuye gradualmente.

Nunca sobrescribas una versión publicada.

---

# Componentes de terceros

Las tarjetas e integraciones administradas conservan sus propias licencias y autores.

Smart Home UI Manager descarga publicaciones fijas configuradas en `components.json` y verifica su contenido mediante SHA-256.
