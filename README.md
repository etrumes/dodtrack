# DoDTrack

Repositorio: **https://github.com/etrumes/dodtrack**  
Demo en línea: **https://dodtrack.onrender.com**

Aplicación web académica de la **Corporación Unificada Nacional de Educación Superior (CUN)** para controlar la Definition of Done, los criterios de aceptación y las métricas por sprint.

**Programa:** Ingeniería de Sistemas  
**Curso:** Gerencia en Proyectos Informáticos  
**Semestre:** 10.º  
**Integrantes:** Edwin Alonso Trujillo Mesa y María Daniela Morales Gutiérrez  
**Docente:** María Eugenia Soler Huertas  
**Entrega:** segunda entrega ACA Final (diseño y prototipo — ver [docs/SEGUNDA_ENTREGA.md](docs/SEGUNDA_ENTREGA.md))

## Estructura

```
dodtrack/
  app/          API FastAPI y reglas de negocio
  web/          Interfaz HTML, CSS, JavaScript y recursos CUN
  tests/        Casos de aceptación
  docs/         Guía de despliegue
  data/         Base SQLite local
```

## Qué incluye

- Autenticación por rol con token de 8 horas
- Tablero distinto por rol
- Gestión de usuarios, proyectos, DoD, sprints e historias
- Verificación con evidencia, latencia registrada (≤ 2.000 ms en pruebas) y bloqueo de cierre en el servidor
- DoD de ocho ítems (seis obligatorios) mapeados a ISO/IEC 25010:2023
- Métricas de cumplimiento de la DoD y tasa de retrabajo por sprint (tablero y API)
- Reapertura de historias con registro de retrabajo (caso CA-08)
- Exportación del reporte por sprint en **JSON**, **CSV**, **Excel** y **PDF** (caso CA-10)
- Guion de **12 casos de aceptación** automatizados en `tests/test_acceptance.py`
- Persistencia en **SQLite** (`data/dodtrack.sqlite3`) o **PostgreSQL** (`DATABASE_URL`, p. ej. Render): historias, verificaciones DoD, métricas y exportación de informes leen la misma base
- Cuatro sprints demo precargados (cumplimiento DoD ~96 %, 75 %, 50 % y ~48 %); se migran una sola vez al desplegar y luego permanecen en la base
- **Historial de reportes** en el panel lateral (PO / Scrum Master / admin): copias guardadas al descargar o con **Guardar en historial**; el demo incluye cuatro reportes archivados (uno por sprint)

## Ejecutar en local

```powershell
cd "C:\Users\Edwin Trujillo\aula-datos\dodtrack"
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8787
```

Abre [http://127.0.0.1:8787](http://127.0.0.1:8787).

## Cuentas demo

| Rol | Nombre | Correo | Contraseña |
|---|---|---|---|
| Scrum Master (docente) | María Eugenia Soler Huertas | `scrum@dodtrack.local` | `scrum123` |
| Desarrollador | María Daniela Morales Gutiérrez | `dev@dodtrack.local` | `dev123` |
| Product Owner | Edwin Alonso Trujillo Mesa | `po@dodtrack.local` | `po123` |
| Administrador | Administrador del sistema | `admin@dodtrack.local` | `admin123` |

## Pruebas

```powershell
python -m pytest tests --cov=app --cov-report=term-missing
```

## Despliegue público

La guía para publicar un enlace compartible está en [docs/DEPLOY.md](docs/DEPLOY.md).
