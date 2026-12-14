# HomePlanner para Home Assistant

Integración para ver en Home Assistant los menús de HomePlanner (web de menús semanales, repositorio privado) y usar la lista de la compra, lo que hay en casa, las tareas del hogar y los calendarios.

## Qué crea

| Entidad | Qué muestra |
|---|---|
| `sensor` Comida / Cena de hoy | Nombre del plato (atributos: resumen, qué preparar antes, etiquetas, puntuación) |
| `sensor` Comida / Cena de mañana | Igual, para mañana |
| `sensor` Para preparar hoy (mañana) | Nº de tareas de preparación para mañana (atributo `texto` con el detalle) |
| `sensor` Compra pendiente | Artículos sin marcar |
| `sensor` Tareas pendientes / hechas hoy | Nº de tareas de casa (atributos `tareas`, `atrasadas`, `texto`) |
| `todo` Tareas de casa | Las tareas de hoy y las atrasadas: marcar, desmarcar, cambiar fecha y añadir puntuales. No se borran desde HA |
| `todo` En casa | El stock: añadir y borrar; marcar como completado = se ha acabado |
| `calendar` Tareas | Tareas de casa, con las periódicas proyectadas |
| `calendar` Agenda | Los calendarios importados en HomePlanner |
| `calendar` Menú | Todas las comidas (14:00) y cenas (21:00) de la semana como eventos |
| `todo` Lista de la compra | La lista de HomePlanner: añadir, marcar y borrar se sincroniza con la web |

Se actualiza cada 5 minutos (y al instante tras cambiar una lista desde Home Assistant).

Requiere que el servidor HomePlanner esté actualizado: actualízalo antes que la integración.

## Actualizar o cambiar la URL

- **Actualizar:** HACS → HomePlanner → ⋮ → *Volver a descargar* y reinicia Home Assistant. No hay que borrar la integración.
- **Cambiar URL o token:** Ajustes → Dispositivos y servicios → HomePlanner → ⋮ → **Reconfigurar**.

## Instalación con HACS

1. HACS → ⋮ → **Repositorios personalizados** → pega la URL de este repositorio, categoría **Integración** → Añadir.
2. Busca **HomePlanner** en HACS → Descargar → reinicia Home Assistant.
3. En HomePlanner: **Familia → Integración con Home Assistant → Generar token** (solo lo ven los administradores).
4. En Home Assistant: Ajustes → Dispositivos y servicios → **Añadir integración → HomePlanner**.
   - URL: la de tu HomePlanner. Si Home Assistant está en la misma red, usa la interna (`http://192.168.1.50:3000`).
   - Token: el que acabas de generar.

### Instalación manual

Copia la carpeta `custom_components/homeplanner` a `/config/custom_components/` y reinicia.

## Panel de ejemplo (Lovelace)

```yaml
type: vertical-stack
cards:
  - type: entities
    title: 🍽️ Hoy
    entities:
      - entity: sensor.homeplanner_comida_de_hoy
      - entity: sensor.homeplanner_cena_de_hoy
      - entity: sensor.homeplanner_para_preparar_hoy_manana
  - type: markdown
    title: 🕒 Preparar hoy para mañana
    content: >
      {{ state_attr('sensor.homeplanner_para_preparar_hoy_manana', 'texto') or 'Nada que preparar 🎉' }}
  - type: calendar
    entities:
      - calendar.homeplanner_menu
    initial_view: listWeek
  - type: todo-list
    entity: todo.homeplanner_lista_de_la_compra
  - type: todo-list
    entity: todo.homeplanner_tareas_de_casa
  - type: todo-list
    entity: todo.homeplanner_en_casa
```
(Los nombres de entidad pueden variar según el nombre de tu familia: compruébalos en Ajustes → Entidades.)

## Automatización: aviso si hay que preparar algo

```yaml
automation:
  - alias: HomePlanner - preparar para mañana
    trigger:
      - platform: time
        at: "20:00:00"
    condition:
      - condition: numeric_state
        entity_id: sensor.homeplanner_para_preparar_hoy_manana
        above: 0
    action:
      - service: notify.mobile_app_tu_movil
        data:
          title: "Mañana: déjalo preparado"
          message: "{{ state_attr('sensor.homeplanner_para_preparar_hoy_manana', 'texto') }}"
```

## Aviso de tareas pendientes

No hace falta ninguna automatización: el servidor HomePlanner avisa a las 18:00 a quien tenga configurado **Cuenta → Avisos en el móvil**, si quedan tareas de hoy.

## Seguridad

- El token da acceso a los menús, compra, stock, tareas y calendarios de **una familia** (no a cuentas ni contraseñas). Se puede revocar en HomePlanner.
- HomePlanner guarda solo el hash del token. Si lo pierdes, genera otro (el anterior deja de valer).
- Con HTTP en red local el token viaja sin cifrar dentro de tu LAN; si lo expones fuera, usa HTTPS.

## Logo

El icono y el logo están en `custom_components/homeplanner/brand/` (Home Assistant 2026.3+ los muestra en HACS y en la lista de integraciones).
