# Segunda entrega — DoDTrack (ACA Final)

Documento de referencia: *DoDTrack_Segunda Entrega_Proyecto* (26 de diciembre de 2026).  
Integrantes: Edwin Alonso Trujillo Mesa y María Daniela Morales Gutiérrez.  
Docente: María Eugenia Soler Huertas — CUN, Ingeniería de Sistemas, 10.º semestre.

Este prototipo implementa el alcance funcional del documento: autenticación por rol, proyectos y membresías, Definition of Done (ocho ítems, seis obligatorios) alineada a **ISO/IEC 25010:2023**, sprints e historias, criterios de aceptación, verificación con evidencia, **bloqueo de cierre**, registro de **retrabajo** (reaperturas), **tablero de métricas** por sprint y **exportación de reportes** con cumplimiento y tasa de retrabajo.

## Guion de casos de aceptación (Anexo A)

| Caso | Implementación en el prototipo | Prueba automática |
|------|--------------------------------|-------------------|
| CA-01 | Login y tablero por rol (`/api/auth/login`, `ROLE_BOARDS`) | `test_ca01_login_opens_role_board` |
| CA-02 | Contraseña incorrecta → 401 | `test_ca02_rejects_wrong_password` |
| CA-03 | Proyecto visible para SM, desarrollador y PO | `test_ca03_create_project_visible_to_three_roles` |
| CA-04 | DoD con 8 ítems, 6 obligatorios | `test_ca04_register_dod_eight_items_six_mandatory` |
| CA-05 | Sprint con cuatro historias | `test_ca05_create_sprint_and_four_stories` |
| CA-06 | Cierre bloqueado sin verificación | `test_ca06_close_blocked_without_verification` |
| CA-07 | Verificar obligatorios y cerrar | `test_ca07_verify_mandatory_and_close` |
| CA-08 | Reapertura y retrabajo | `test_ca08_reopen_creates_rework` (+ botón **Reabrir historia** en UI) |
| CA-09 | Métricas cumplimiento y retrabajo (SM y PO) | `test_ca09_metrics_show_compliance_and_rework` |
| CA-10 | Reporte con ambas métricas | `test_ca10_export_contains_both_metrics` (+ exportación en cabecera de sprint) |
| CA-11 | Desarrollador no define DoD | `test_ca11_developer_cannot_define_dod` |
| CA-12 | Verificación ≤ 2.000 ms | `test_ca12_verification_under_two_seconds` (+ indicador en UI) |

Ejecutar el guion completo:

```powershell
cd dodtrack
python -m pytest tests/test_acceptance.py -v
```

## Mapa DoD ↔ ISO/IEC 25010 (Anexo D)

Los ocho ítems del editor de DoD y del catálogo demo coinciden con el mapa del documento (característica de calidad y evidencia mínima registrada en verificación).

## Métricas (Anexo C)

- **Cumplimiento DoD por sprint:** promedio de cumplimiento de las historias (`cumplimientoDoD` en `/api/sprints/{id}/metrics` y en el tablero).
- **Tasa de retrabajo:** historias reabiertas / historias cerradas alguna vez × 100 (`tasaRetrabajo`).
- **Tiempo de verificación:** `latency_ms` en la respuesta de `POST /api/stories/{id}/verify`.

## Alcance excluido (según el documento)

Integración con Jira o Azure DevOps, ejecución automática de pruebas del producto del cliente, despliegue multiempresa y medición de valor ganado financiero no forman parte de este prototipo académico.

## Demostración

- Local: [README](../README.md) — puerto 8787.
- Público: [DEPLOY.md](DEPLOY.md) — https://dodtrack.onrender.com (cuentas demo en README).