# Estado de implementación (actualizar por el agente)
Estado inicial: solo especificaciones; ninguna aplicación implementada ni pruebas ejecutadas.

| Fase | Estado | Evidencia / comandos / resultados |
|---|---|---|
| 0 | Completada | Estructura creada (`backend/`, `frontend/`, `compose.yaml`, `.env.example`, `.gitignore`, `docs/adr/001-arquitectura-y-reglas.md`). Frontend: `npm.cmd install`, `lint`, `typecheck`, `test` (1/1 passed), `build` (OK). Backend Docker: `docker compose build backend`, `pytest` (1 passed), `ruff check` (`All checks passed!`). |
| 1 | Completada | PostgreSQL 16 en puerto `5433` (`healthy`), migración `0001_initial_schema`, `seed` idempotente (18 colaboradores + 12 turnos + 2 sucursales + 3 usuarios). Backend: `pytest` (6 passed), `ruff check` (`All checks passed!`), `/api/v1/health/ready` OK. Frontend: `lint`, `typecheck`, `test` (`2 passed`), `build` OK. |
| 2 | Completada | Migración `0002_planning_and_solver` aplicada, `seed` actualizado con escenario factible en `Sucursal Norte` y reglas/cobertura/masa en `Sucursal Demo`. Validador independiente (`app/validation/validator.py`), solver CP-SAT + UNSAT core (`app/solver/cp_sat_solver.py`), worker persistente (`app/services/job_worker.py`). `ruff check` (`All checks passed!`), `pytest` (`16 passed`). |
| 3 | Completada | APIs de edición (`PATCH/PUT assignments`, `swap`, `task-assignments`, `coverage`), publicación transaccional (`publish`), clonación (`clone`), importación CSV (`preview`/`commit`) y exportador seguro OpenPyXL (`app/exports/excel_export.py`, 4 hojas + sanitización `=1+1`). UI Mobile-First conectada (`PlannerView`, `CoverageView`, `RulesView`, `AbsencesView`, `TasksView`, `HistoryView`). Backend: `ruff check` (`All checks passed!`), `pytest` (`17 passed`). |
| 4 | Completada | Documentación completa (`README.md`, `docs/openapi.json`, `docs/MANUAL_GERENTE.md`, `docs/ADMIN_Y_RESPALDOS.md`), proyecto Capacitor Android (`npx.cmd cap add android` y `npx.cmd cap sync android` OK), prueba Playwright E2E móvil (`T26`: `1 passed (8.3s)` contra backend Docker real) y puertas de calidad finales en verde. |

## Decisiones y supuestos
- **2026-12-01 (ADR-001):** Cliente **Mobile-First** con React + TypeScript + Tailwind CSS + Capacitor APK conectado a backend modular Python 3.12 (FastAPI + SQLAlchemy 2 + Alembic + OR-Tools CP-SAT + PostgreSQL 16). Ver [docs/adr/001-arquitectura-y-reglas.md](adr/001-arquitectura-y-reglas.md).
- **2026-12-01:** Aclaraciones matemáticas en `T01` (`16:00–23:00` = `mixed` 420 min bajo umbral `210 min`), `T25` (validación real de `historical_schedule.json` sin falsos positivos) y `demo.json` como caso `INFEASIBLE` + escenario factible en seed (`Sucursal Norte`).
- **2026-12-01 (Fase 1):** Puerto PostgreSQL del host ajustado a `5433` en `compose.yaml` y `.env.example`. Validación de correo en `LoginRequest` permite dominios locales/intranet (`.local`).
- **2026-12-01 (Fase 2):** `ruff format` aplica ancho de 100 columnas; `E501`/`B008` ignorados en `ruff check` para mensajes en español y `Depends(...)`. `auto_process` en `/generate` soporta despacho asíncrono y pruebas deterministas.
- **2026-12-01 (Fase 3):** `POST /schedules/{id}/publish` marca primero como `superseded` las versiones publicadas previas antes de promover el nuevo horario dentro de la misma transacción, garantizando el índice único parcial `uq_schedule_one_published_per_week`.
- **2026-12-01 (Railway):** Normalización de `DATABASE_URL` (`postgres://` / `postgresql://` -> `postgresql+psycopg://`) en `app/config.py`, `backend/start.sh` con `alembic upgrade head` + `$PORT` + `--proxy-headers`, `backend/railway.toml` y `app/db/bootstrap.py` para inicialización segura en producción.
- **2026-12-01 (Superadmin y personalización):** Migración `0003_organization_customization` (`organizations.subtitle`, `organizations.brand_color`), endpoints `GET/PATCH /organization` y `GET/POST/PATCH /admin/users` protegidos con `require_superadmin` + CSRF, gestión de sucursales/políticas/catálogos desde UI y traslado de configuración de servidor Railway fuera de `LoginView` hacia la pestaña de Superadmin. `ruff check` (`All checks passed!`), `pytest` (`19 passed`), frontend `lint`/`typecheck`/`test` (`5 passed`)/`build` OK.

## Bloqueos y riesgos
- **PowerShell `ExecutionPolicy`:** `npm` (vía `npm.ps1`) está bloqueado en PowerShell; usar `npm.cmd` y `npx.cmd`.

## Validación de entrega
- **Backend (Docker):**
  - `docker compose exec -T backend ruff check app tests` -> `All checks passed!`.
  - `docker compose exec -T backend pytest` -> `17 passed in 4.87s` (`test_health.py`, `test_shifts.py`, `test_validator.py`, `test_cp_sat_solver.py`, `test_auth_and_isolation.py`, `test_jobs_and_schedules.py`, `test_phase3_workflow.py`).
- **Frontend & Capacitor:**
  - `npm.cmd run lint` -> exit 0.
  - `npm.cmd run typecheck` -> exit 0.
  - `npm.cmd run test` -> `3 passed (3)` (`tests/app.test.tsx`, `tests/planner.test.tsx`).
  - `npm.cmd run build` -> exit 0 (`dist/`).
  - `npx.cmd cap sync android` -> `Sync finished in 0.13s`.
- **E2E (Playwright Chromium móvil `390x844`):**
  - `npx.cmd playwright test --reporter=list` -> `1 passed (8.3s)` (`e2e/tests/shiftflow.spec.ts`).

## Actualizaciones dentro de Android (2026-12-03)
- ShiftFlow 1.1.0 (código 2) consulta GitHub Releases al abrir o volver a la app. Solo ofrece APK estables de mayor código; al aceptar, descarga a caché privada, verifica el tamaño, SHA-256, identificador, código y firma, y entrega el archivo a la interfaz de instalación de Android.
- Verificación aislada: `npm run build`, `npx cap sync android`, Gradle `:app:testDebugUnitTest :app:assembleDebug` (7 pruebas aprobadas; 6 del actualizador) y `apksigner verify` para el APK de prueba. No se probó la instalación en un teléfono ni se publicó un APK de distribución.
