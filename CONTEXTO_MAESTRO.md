# CONTEXTO_MAESTRO — ShiftFlow

> Documento maestro de referencia técnica y operativa para nuevas sesiones de IA o restauración del entorno tras formatear la PC.
> **Política de seguridad:** este archivo **no contiene** contraseñas, tokens, API keys, correos personales ni valores de `.env`. Todos los datos provienen del estado real del repositorio y del proyecto en Railway.

---

## 1. Resumen Ejecutivo

- **Propósito:** **ShiftFlow** es una aplicación **Mobile-First** (web + APK Android con Capacitor) respaldada por un backend modular en FastAPI/PostgreSQL y un motor matemático **Google OR-Tools CP-SAT** con validación independiente. Resuelve la elaboración semanal de horarios laborales en sucursales (caso de referencia: restaurantes de comida rápida), cumpliendo simultáneamente contratos, jornadas (diurna, mixta y nocturna), descansos interjornada, cobertura mínima continua por área, incompatibilidades, ausencias/permisos y tareas exclusivas (ej. elaboración de masa).
- **Dominio:** Planificación y optimización de turnos y horarios laborales multisucursal (monoorganización en UI). Zona horaria por sucursal (`America/Mazatlan` por defecto), fechas locales y minutos enteros.
- **Versión actual:**
  - Frontend (`frontend/package.json`): **`1.0.0`**
  - Android (`frontend/android/app/build.gradle`): `applicationId "com.shiftflow.app"`, `versionName "1.0.0"`, `versionCode 1`
  - Backend API (`backend/app/main.py`): `version="0.1.0"` *(discrepancia menor documentada en pendientes)*
- **Rama activa:** `main` (sincronizada con `origin/main`)
- **Commit actual:** `6da44b0` — `feat(superadmin): org/branch customization, user role management, and hidden server settings`
- **Tags:** Ninguno (`git tag -l` vacío)
- **Stash:** Vacío (`git stash list` vacío)
- **Remoto:** `origin` → `https://github.com/GaddiiHdez/ShiftFlow.git`

### Últimos commits
| Hash | Mensaje |
|---|---|
| `6da44b0` | `feat(superadmin): org/branch customization, user role management, and hidden server settings` |
| `6bc6987` | `feat(mobile): soporte nativo HTTPS y verificacion de servidor Railway` |
| `11c93df` | `chore(deploy): preparar backend para despliegue en Railway` |
| `f263b9d` | `feat(mobile): autenticacion Bearer movil y servidor configurable por Wi-Fi` |
| `c8f86a4` | `chore(android): configurar version 1.0.0 y cleartext local para APK` |
| `a03cd73` | `feat: ShiftFlow MVP completo (FastAPI + OR-Tools CP-SAT + React Mobile-First + Capacitor Android)` |

---

## 2. Stack Tecnológico y Arquitectura

### Diagrama de arquitectura

```text
+-----------------------------------+        HTTPS / JSON        +-----------------------------------+
|  Cliente Mobile-First / Android   | -------------------------> |       Backend FastAPI (/api/v1)   |
|  React 18 + TS + Vite + Tailwind  |  Bearer (móvil) o Cookie   |  Python 3.12 + SQLAlchemy 2 +     |
|  Capacitor 6 (com.shiftflow.app)  |  HttpOnly + X-CSRF-Token   |  Alembic + Argon2id + OpenPyXL    |
+-----------------------------------+                            +-----------------+-----------------+
                                                                                   |
                                                                 +-----------------+-----------------+
                                                                 |                 |                 |
                                                                 v                 v                 v
                                                        +---------------+  +---------------+  +---------------+
                                                        | PostgreSQL    |  | OR-Tools      |  | Validador     |
                                                        | (16 local /   |  | CP-SAT 9.11   |  | independiente |
                                                        |  18 Railway)  |  | + UNSAT core  |  | (event sweep) |
                                                        +---------------+  +---------------+  +---------------+
```

### Stack y versiones principales

| Capa | Tecnología / Paquetes clave |
|---|---|
| **Frontend** (`frontend/`) | React `18.3.1`, TypeScript `5.7.2`, Vite `6.0.6`, Tailwind CSS `3.4.17`, `lucide-react` `0.468.0`, `clsx`, `tailwind-merge`, Vitest `2.1.8`, Testing Library, ESLint `9.17.0` |
| **Móvil** (`frontend/android/`) | Capacitor `@capacitor/core` / `@capacitor/android` / `@capacitor/cli` `^6.2.0` (`androidScheme: 'https'`, `cleartext: true`) |
| **Backend** (`backend/`) | Python `3.12`, FastAPI `0.115.6`, Uvicorn `0.32.1`, SQLAlchemy `2.0.36`, `psycopg[binary]` `3.2.3`, Alembic `1.14.0`, Pydantic `2.10.3`, `pydantic-settings` `2.7.0`, `email-validator` `2.2.0` |
| **Optimización** | Google OR-Tools CP-SAT `9.11.4210` (separado en `app/solver/`, recibe `PlanningSnapshot` inmutable sin ORM/HTTP) |
| **Seguridad** | `argon2-cffi` `23.1.0` (Argon2id), sesiones persistentes en BD (`user_sessions`), protección CSRF en cookies, rate limit en memoria |
| **Exportación** | `openpyxl` `3.1.5` (4 hojas + sanitización contra inyección de fórmulas) |
| **Calidad backend** | `pytest` `8.3.4`, `httpx` `0.28.1`, `ruff` `0.8.4` (`line-length = 100`, `target-version = "py312"`) |
| **E2E** (`e2e/`) | `@playwright/test` `^1.49.1` |
| **Infraestructura local** | Docker Compose (`compose.yaml`): `postgres:16-alpine` (puerto host `5433`) + `backend` (puerto `8000`) |

### Esquema de base de datos (25 tablas, 3 migraciones)

- **Migraciones Alembic (`backend/alembic/versions/`):**
  1. `0001_initial_schema.py` — esquema inicial Fase 1
  2. `0002_planning_and_solver.py` — planificación, reglas, horarios y jobs de generación
  3. `0003_organization_customization.py` — `organizations.subtitle` y `organizations.brand_color`
- **Tablas ORM (`backend/app/db/models.py`):**
  - Identidad y multi-sucursal: `organizations`, `users`, `user_sessions`, `branches`, `memberships`
  - Catálogos y personal: `areas`, `positions`, `skills`, `employees`, `employee_skills`, `employee_areas`, `contracts`, `availability`, `shift_templates`
  - Configuración y auditoría: `policies`, `audit_logs`, `operating_hours`, `coverage_requirements`, `absences`, `constraints`, `tasks`
  - Planificación y solver: `schedules`, `schedule_assignments`, `task_assignments`, `generation_jobs`

### Estructura de carpetas

```text
ShiftFlow/
├── AGENTS.md                        # Reglas permanentes del agente
├── CONTEXTO_MAESTRO.md              # Este documento maestro
├── PROMPT_MAESTRO.md                # Especificación original del MVP
├── README.md                        # Guía general y arranque rápido
├── compose.yaml                     # PostgreSQL 16 (puerto 5433) + Backend FastAPI (8000)
├── .env.example                     # Plantilla de variables de entorno (sin secretos)
├── .gitattributes / .gitignore
├── backend/
│   ├── Dockerfile                   # Imagen Python 3.12-slim + libpq5 + /app/start.sh
│   ├── railway.toml                 # Config declarativa de Railway (builder/healthcheck)
│   ├── start.sh                     # Ejecuta alembic upgrade head + uvicorn en $PORT
│   ├── requirements.txt             # Dependencias Python fijadas
│   ├── pyproject.toml               # Config de pytest y ruff
│   ├── alembic/                     # Migraciones 0001, 0002, 0003
│   ├── app/
│   │   ├── api/                     # admin, auth, branches, catalog, employees, health, imports, planning_config, schedules, shift_templates
│   │   ├── db/                      # base, models, session, seed, bootstrap
│   │   ├── domain/                  # fixtures, intervals, rules, shifts, snapshot
│   │   ├── exports/                 # excel_export.py
│   │   ├── schemas/                 # admin, auth, branch, employee, planning, shift_template
│   │   ├── security/                # auth, passwords (Argon2id), rate_limit
│   │   ├── services/                # audit, job_worker, snapshot_builder
│   │   ├── solver/                  # cp_sat_solver, precheck
│   │   ├── validation/              # validator (independiente)
│   │   ├── config.py                # Settings + normalización de DATABASE_URL
│   │   └── main.py                  # Instancia FastAPI y montaje de routers en /api/v1
│   └── tests/                       # 9 archivos (unit/, solver/, integration/)
├── frontend/
│   ├── package.json / package-lock.json
│   ├── capacitor.config.ts          # com.shiftflow.app (androidScheme: https, cleartext: true)
│   ├── android/                     # Proyecto Android nativo (Gradle)
│   ├── src/
│   │   ├── app/                     # App.tsx, AuthContext.tsx
│   │   ├── features/                # absences, auth, coverage, dashboard, employees, history, planner, rules, settings, shifts, tasks
│   │   ├── lib/                     # api.ts, utils.ts
│   │   └── types/                   # api.ts
│   └── tests/                       # app.test.tsx, planner.test.tsx, setup.ts
├── e2e/                             # Playwright (shiftflow.spec.ts)
├── fixtures/                        # demo.json, historical_schedule.json (inválido a propósito)
├── docs/                            # 01..06 specs, adr/001, MANUAL_GERENTE, ADMIN_Y_RESPALDOS, IMPLEMENTATION_STATUS, openapi.json
└── releases/                        # [IGNORADO EN GIT] APK compilado ShiftFlow-v1.0.0.apk
```

---

## 3. Producción / Despliegue (Railway)

Verificado mediante inspección directa de **Railway MCP** el `2026-12-22`:

- **Proyecto:** `Shiftflow` (`06781fd3-8ff2-44b0-9a70-acbc5db8f440`)
- **Workspace:** `SEDER Sistemas`
- **Entorno:** `production` (`8d2f4384-fc35-4b50-a01a-0b1c088ddf00`)
- **Cambios pendientes (staged):** Ninguno
- **Variables compartidas:** Ninguna
- **Buckets:** Ninguno

### Servicios desplegados

| Servicio | ID | Estado actual | Origen / Imagen | Región / Réplicas | Recursos / Config |
|---|---|---|---|---|---|
| **ShiftFlow** | `7fc23011-8dd8-4acd-94c3-db533e20e4ce` | `SLEEPING` | `GaddiiHdez/ShiftFlow@main`, `rootDirectory: /backend` | `sfo` / `1` | Builder `RAILPACK` (`V3`), Runtime `V2`, `4 CPU`, `4000000000` bytes RAM, **`sleepApplication: true`** |
| **Postgres** | `16b4a3bd-250f-44f6-b473-f8f440ec8594e` | `SLEEPING` | `ghcr.io/railwayapp-templates/postgres-ssl:18` | `sfo` / `1` | PostgreSQL 18 (en local se usa PostgreSQL 16-alpine) |

- **Último deployment `ShiftFlow`:** `d7c04fc9-2bd8-4e09-9adb-b727dc0e49f8` (`2026-12-05T17:38:09.350Z`)
- **Último deployment `Postgres`:** `7144acda-2990-4261-8947-85cb6bd6597f` (`2026-12-05T17:39:27.542Z`)
- **Dominio público (`ShiftFlow`):** `https://shiftflow-backend.up.railway.app` (puerto destino `8080`, endpoint privado `shiftflow`)
- **TCP proxies en `ShiftFlow`:** Ninguno
- **Tracing en `ShiftFlow`:** Desactivado
- **Volumen persistente:** `postgres-volume-4GXg` (`8c6c192b-d8e2-43ef-b9cb-70543d27791e`) · **`5000 MB`** · región `sfo` · montado en `Postgres` en `/var/lib/postgresql/data`
- **Configuración de ahorro:** `sleepApplication: true` en `ShiftFlow`; ambos servicios aparecen en estado `[SLEEPING]` cuando no tienen tráfico (esperar *cold start* en la primera petición tras inactividad).
- **Nota sobre `builder`:** aunque existe `backend/railway.toml` con `builder = "DOCKERFILE"`, la configuración viva reportada por Railway para `ShiftFlow` muestra `"builder": "RAILPACK"` (`V3`). Conviene tenerlo presente si cambias dependencias del sistema o `start.sh`.

### Nombres de variables de entorno requeridas (sin valores)

- **Definidas en Railway — servicio `ShiftFlow` (7):**
  - `APP_ENV`
  - `APP_SECRET_KEY`
  - `CORS_ORIGINS`
  - `DATABASE_URL` *(referencia privada al servicio `Postgres`; `app/config.py` normaliza `postgres://` y `postgresql://` → `postgresql+psycopg://`)*
  - `SESSION_COOKIE_SECURE`
  - `SOLVER_DEFAULT_TIME_LIMIT_SECONDS`
  - `SOLVER_DEFAULT_WORKERS`
- **Variables de desarrollo local (`.env.example`):**
  - PostgreSQL local: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_PORT`
  - Backend: `DATABASE_URL`, `APP_ENV`, `APP_SECRET_KEY`, `CORS_ORIGINS`, `SESSION_COOKIE_SECURE`, `SOLVER_DEFAULT_TIME_LIMIT_SECONDS`, `SOLVER_DEFAULT_WORKERS`
  - Frontend Vite: `VITE_API_BASE_URL`
- **Variables temporales de inicialización (`backend/app/db/bootstrap.py`, solo para bootstrap único):**
  - `BOOTSTRAP_ORG_NAME`, `BOOTSTRAP_BRANCH_NAME`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` (mín. 8 caracteres), `BOOTSTRAP_TIMEZONE` (opcional, default `America/Mazatlan`)

### Frontend / APK en producción
- El frontend web **no** está desplegado en Railway; se compila y empaqueta como APK Android con Capacitor apuntando a `https://shiftflow-backend.up.railway.app/api/v1`.
- El APK generado localmente está en `releases/ShiftFlow-v1.0.0.apk` (ignorado en Git).

---

## 4. Seguridad y Roles (RBAC)

- **Hashing de contraseñas:** Argon2id (`argon2-cffi`, `Type.ID`).
- **Autenticación dual:**
  - Web: cookie `shiftflow_session` (`HttpOnly`, `SameSite=Lax`, `Secure` según `SESSION_COOKIE_SECURE`) + cookie/header `shiftflow_csrf` / `X-CSRF-Token` obligatorio en `POST`, `PUT`, `PATCH`, `DELETE`.
  - Móvil (Capacitor): cuando el cliente envía `X-Client-Type: mobile` en `/auth/login`, recibe `session_token` y se autentica vía `Authorization: Bearer <token>`.
- **Aislamiento y autorización:** validados siempre en servidor (`require_branch_access`, `require_superadmin`).
- **Rate limiting de login:** en memoria (`app/security/rate_limit.py`; no compartido entre réplicas).
- **Seed protegido:** `app.db.seed` no debe usarse en producción (`APP_ENV=production`).
- **Protección anti-autobloqueo:** el superadmin no puede desactivar su propia cuenta ni quitarse su propio rol global vía `PATCH /admin/users/{user_id}`.
- **Exportación Excel segura:** sanitización contra inyección de fórmulas (`=`, `+`, `-`, `@`).

### Matriz de roles (`memberships.role` ∈ `{'admin', 'manager', 'reader'}`)

| Rol efectivo | Cómo se representa en BD | Alcance y permisos principales |
|---|---|---|
| **Superadmin** *(Admin global de organización)* | `role = 'admin'`, `branch_id = NULL` | Control total de la organización: personalizar empresa (`GET/PATCH /organization`), crear/editar/activar/desactivar sucursales, gestionar usuarios y roles (`GET/POST/PATCH /admin/users`), editar políticas y catálogos, configurar el endpoint de servidor Railway en la UI móvil (`Configuración → Empresa y sucursales → Servidor de backend (avanzado)`), acceso `admin` a todas las sucursales. |
| **Administrador de sucursal** | `role = 'admin'`, `branch_id = <uuid>` | Administración completa dentro de su(s) sucursal(es): editar datos de sucursal, crear nuevas versiones de política laboral (`PATCH /branches/{id}/policy`), catálogos, personal, horarios y publicación. No accede a `/organization` ni `/admin/users`. |
| **Gerente** | `role = 'manager'`, `branch_id = <uuid>` | Operación de su(s) sucursal(es): CRUD de áreas/puestos/habilidades, empleados, plantillas de turno, cobertura, ausencias, reglas, actividades, importación CSV, generación/edición/validación/publicación/clonación/exportación de horarios. |
| **Lector** | `role = 'reader'`, `branch_id = <uuid>` | Solo lectura sobre su(s) sucursal(es) autorizadas (consulta de catálogos, políticas y horarios). |

---

## 5. Estado Actual

Fases 0–4 del MVP completadas e incremento posterior de Railway + móvil + Superadmin desplegado en `main` (`6da44b0`).

### Funcionalidades implementadas
- **Autenticación y sesión:** login/logout/`me`, cookies `HttpOnly` + CSRF en web, `Bearer` en APK Android.
- **Superadmin y personalización (`6da44b0`):**
  - Migración `0003_organization_customization` (`subtitle`, `brand_color` en `organizations`).
  - Endpoints `GET/PATCH /api/v1/organization` y `GET/POST/PATCH /api/v1/admin/users`.
  - Panel de **Empresa y sucursales** (nombre, subtítulo, color de marca, CRUD de sucursales y zona horaria).
  - Panel de **Usuarios y roles** (alta/edición, activación/desactivación, restablecimiento de contraseña mín. 8 caracteres, asignación de superadmin o roles por sucursal).
  - Configurador de URL de servidor Railway oculto de `LoginView` y movido únicamente a **Configuración → Empresa y sucursales → Servidor de backend (avanzado)** para superadmin.
  - Personalización dinámica de nombre/subtítulo/color de la empresa en sidebar y drawer móvil.
- **Operación de sucursal:**
  - Catálogos (`areas`, `positions`, `skills`), política laboral versionada (`PATCH /branches/{id}/policy`).
  - Colaboradores, contratos, habilidades, áreas elegibles, disponibilidad e importación CSV (`preview`/`commit`).
  - Plantillas de turno con validación de jornada (diurna/mixta/nocturna) y pausas.
  - Cobertura requerida, horarios operativos, ausencias/incidencias, reglas/restricciones y tareas exclusivas (`tasks`).
- **Optimización y horarios:**
  - Generación de horarios con OR-Tools CP-SAT (`POST .../generate`) vía jobs persistentes (`generation_jobs`) con cancelación (`/jobs/{id}/cancel`).
  - Pre-validador y diagnóstico de inviabilidad (`UNSAT core`).
  - Validador independiente (`POST /schedules/{id}/validate`).
  - Edición manual (`PATCH/PUT assignments`, `swap`, `task-assignments`), clonación, publicación transaccional (mantiene índice único parcial `uq_schedule_one_published_per_week`) e historial.
  - Exportación a Excel (`.xlsx`, 4 hojas).
- **UI Mobile-First / Android APK:** 11 módulos en `frontend/src/features/` (`absences`, `auth`, `coverage`, `dashboard`, `employees`, `history`, `planner`, `rules`, `settings`, `shifts`, `tasks`) + proyecto Android Capacitor listo y compilado en `releases/ShiftFlow-v1.0.0.apk`.

### Última validación registrada (`docs/IMPLEMENTATION_STATUS.md` + `6da44b0`)
- Backend (Docker): `alembic upgrade head` (`0003_organization_customization`), `ruff format --check app tests` (`61 files already formatted`), `ruff check app tests` (`All checks passed!`), `pytest` (`19 passed`).
- Frontend: `lint` (0 errores, 0 warnings), `typecheck` (exit 0), `test` (`5 passed`), `build` (exit 0).
- Android: `npx.cmd cap sync android` (`Sync finished in 0.146s`), `.\gradlew.bat assembleDebug` (`BUILD SUCCESSFUL in 13s`).
- E2E (Playwright móvil `390x844`, ejecutado en Fase 4): `1 passed (8.3s)`.
- Producción Railway: login `POST /api/v1/auth/login` verificado con `is_superadmin: true`; endpoints `/api/v1/organization`, `/api/v1/admin/users`, `/api/v1/admin/users/{user_id}` confirmados en `/openapi.json`.

---

## 6. Pendientes y Próximos Pasos

1. **Seguridad urgente en Railway (`Postgres`):**
   - No se pudo consultar `list-tcp-proxies` en el servicio `Postgres` por error del MCP (`Not found in this project`). Confirmar manualmente en el dashboard de Railway (`Postgres → Settings → Networking`) que el **TCP Proxy público** usado durante el `bootstrap` inicial esté **eliminado/cerrado**.
   - Por buena práctica, rotar la contraseña interna de `Postgres` en Railway si el proxy estuvo abierto y la cadena de conexión se expuso en logs/conversación (luego verificar que `ShiftFlow` siga resolviendo `${{Postgres.DATABASE_URL}}` y responda `/api/v1/health/ready`).
2. **Validación en dispositivo físico:** probar el APK `releases/ShiftFlow-v1.0.0.apk` en teléfono Android contra Railway (`cold start` incluido por `sleepApplication: true`), validar personalización de empresa, alta de sucursales/usuarios y flujo completo de generación/publicación de horarios.
3. **Alinear versión del backend y builder de Railway:**
   - Actualizar `version="0.1.0"` en `backend/app/main.py` a `"1.0.0"` para coincidir con frontend/APK.
   - Revisar si conviene forzar `DOCKERFILE` en lugar de `RAILPACK` en la configuración del servicio `ShiftFlow` de Railway, o alinear `backend/railway.toml`.
4. **Actualizar `docs/openapi.json`:** regenerar el esquema OpenAPI exportado tras añadir los endpoints `/organization` y `/admin/users`.
5. **Deuda técnica / limitaciones conocidas del MVP (`docs/ADMIN_Y_RESPALDOS.md`):**
   - **Rate limiter en memoria:** migrar `LoginRateLimiter` a Redis o tabla PostgreSQL si se escala a múltiples réplicas.
   - **Firma de release Android:** actualmente el APK se compila como `debug` (no existe `.keystore` ni `.jks` de release). Para distribución estable futura, generar keystore propio y respaldarlo fuera de Git.
   - **PostgreSQL 16 vs 18:** desarrollo local usa `postgres:16-alpine` y Railway usa `postgres-ssl:18`; considerar alinear versión mayor en `compose.yaml` si aparecen diferencias de comportamiento.
   - **Monoorganización en UI:** la BD soporta múltiples organizaciones, pero la UI opera sobre una sola organización (sin facturación SaaS).
   - **Reglas operativas:** sin turno partido diario (máx. 1 asignación `WORK` por colaborador/fecha), sin cálculo de nómina/biométrico.
   - **Documentación desactualizada menor:** `docs/ADMIN_Y_RESPALDOS.md` aún menciona el botón de servidor Wi-Fi en la pantalla de Login (ya fue movido al apartado de Superadmin en `6da44b0`).
6. **Pruebas E2E tras cambios de Superadmin:** volver a correr `e2e/tests/shiftflow.spec.ts` para validar que el flujo E2E sigue en verde con la UI actualizada.

---

## 7. Archivos Locales / Sensibles NO Versionados

Resultado verificado de `git status --ignored -s`:

| Ruta | Estado | ¿Respaldar antes de formatear? | Motivo |
|---|---|---|---|
| `releases/ShiftFlow-v1.0.0.apk` | Ignorado (`*.apk`) | **Opcional (SÍ si quieres conservar el binario listo)** | APK debug de `3.9 MB` compilado el `2026-12-01` apuntando a Railway. Regenerable con `npm run build` + `cap sync` + `gradlew assembleDebug`. |
| `frontend/.env.production.example` | Ignorado (`.env.*` en `.gitignore`) | **No crítico (pero conviene incluirlo o ajustar `.gitignore`)** | Solo tiene un ejemplo sin secretos (`https://tu-servicio.up.railway.app/api/v1`). *Ojo:* `.gitignore` lo ignora por la regla `.env.*` (solo excepciona `!.env.example`). |
| `frontend/android/local.properties` | Ignorado | **NO** | Ruta local al Android SDK; se regenera al abrir Android Studio. |
| `frontend/node_modules/`, `e2e/node_modules/` | Ignorado | **NO** | Regenerables con `npm.cmd install`. |
| `frontend/dist/`, `frontend/android/app/build/`, `frontend/android/.gradle/`, `frontend/android/app/src/main/assets/`, `frontend/android/app/src/main/res/xml/config.xml`, `frontend/android/capacitor-cordova-android-plugins/` | Ignorado | **NO** | Artefactos de compilación / Capacitor sync. |
| `backend/.pytest_cache/`, `backend/.ruff_cache/`, `e2e/test-results/` | Ignorado | **NO** | Cachés y salidas de pruebas. |
| `.env` | No existe actualmente en raíz | **N/A** | Solo existe `.env.example`. Si creas uno local tras formatear, **no** lo subas a Git. |
| Keystores (`*.keystore`, `*.jks`) | No existen en el repo | **N/A** | No hay llave de firma release todavía. |

> **Qué SÍ respaldar externamente (fuera de Git) antes de formatear:** tus credenciales de acceso a **GitHub**, **Railway** y tu cuenta **superadmin** en producción (en un gestor de contraseñas), y opcionalmente `releases/ShiftFlow-v1.0.0.apk`.

---

## 8. Restauración y Verificación Rápida

### Requisitos del entorno
- **Windows:** Git, Docker Desktop (WSL2), Node.js 20+/24+, y opcionalmente Android Studio / JDK 17+ + Android SDK para compilar el APK.
- **Linux/macOS:** Git, Docker Engine + Compose v2, Node.js 20+.

> **Particularidad de Windows PowerShell 5.1:**
> - Usar `npm.cmd` y `npx.cmd` si `ExecutionPolicy` bloquea `npm.ps1`.
> - No usar `&&` para encadenar comandos en PowerShell 5.1; usar comandos separados o `;` verificando `$LASTEXITCODE`.
> - `compose.yaml` expone PostgreSQL en el puerto **`5433`** en el host (para evitar conflictos con un PostgreSQL local en `5432`).

### 1. Clonar e iniciar backend + PostgreSQL
```powershell
git clone https://github.com/GaddiiHdez/ShiftFlow.git
cd ShiftFlow
Copy-Item .env.example .env
docker compose up -d --build
docker compose exec -T backend alembic upgrade head
docker compose exec -T backend python -m app.db.seed
```
Verificar:
- `http://localhost:8000/api/v1/health/ready` → `{"status":"ready","database":"ok"}`
- `http://localhost:8000/docs`

### 2. Instalar, verificar y compilar frontend
```powershell
cd frontend
npm.cmd install
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run test
```
Build apuntando a producción en Railway:
```powershell
$env:VITE_API_BASE_URL='https://shiftflow-backend.up.railway.app/api/v1'
npm.cmd run build
```

### 3. Pruebas y lint del backend (Docker)
```powershell
docker compose exec -T backend ruff format --check app tests
docker compose exec -T backend ruff check app tests
docker compose exec -T backend pytest
```

### 4. Sincronizar y compilar APK Android
```powershell
cd frontend
npx.cmd cap sync android
cd android
.\gradlew.bat assembleDebug
```
El APK resultante queda en `frontend/android/app/build/outputs/apk/debug/app-debug.apk`.

### 5. Pruebas E2E (Playwright)
```powershell
cd e2e
npm.cmd install
npx.cmd playwright install chromium
npx.cmd playwright test --reporter=list
```

---

## 9. Reglas Esenciales para el Agente

Resumen de `AGENTS.md` y convenciones observadas:

- **Idioma:** español de México en interfaz, comunicación y documentación; identificadores en inglés en código y API.
- **Convenciones de commits:** Conventional Commits (`feat(...)`, `chore(...)`, `fix(...)`) observadas en el historial de `main`.
- **Fechas y zona horaria:** zona horaria por sucursal (`America/Mazatlan` por defecto), fechas locales y minutos enteros.
- **Dominio / optimización:**
  - **Nunca** sustituir OR-Tools CP-SAT por heurísticas, LLM o datos simulados.
  - **Nunca** declarar un horario válido sin validación independiente (`app/validation/validator.py`).
  - **Nunca** relajar reglas obligatorias silenciosamente.
  - No borrar especificaciones ni `fixtures/` (`historical_schedule.json` es deliberadamente inválido: no publicarlo como válido).
- **Seguridad y despliegues:**
  - Sin secretos, contraseñas ni datos personales reales en el repositorio, demos o logs.
  - Autorización por sucursal/organización siempre en servidor; Argon2id; CSRF en mutaciones con cookie.
  - Pedir autorización explícita antes de acciones destructivas, gastos, despliegues externos o cambios de política laboral.
- **Calidad y documentación:**
  - Ejecutar pruebas, lint, typecheck, build y migraciones; no inventar resultados.
  - Mantener `docs/IMPLEMENTATION_STATUS.md` actualizado con decisiones, comandos y resultados.
- **Trampas conocidas del entorno:**
  - **PowerShell 5.1:** sin `&&`, sin `rg` garantizado (usar `Select-String`), y usar `npm.cmd`/`npx.cmd` por `ExecutionPolicy`.
  - **Capacitor CLI:** `npx.cmd cap sync android` debe ejecutarse con `cwd` en `frontend/` (ignora `--prefix`).
  - **Railway `PORT`:** Railway inyecta `PORT=8080` en tiempo de ejecución; el puerto destino de `shiftflow-backend.up.railway.app` debe coincidir con `8080` (poner `8000` provoca `502`).
  - **Railway `DATABASE_URL`:** debe usar referencia `${{Postgres.DATABASE_URL}}` (evitar autorreferencia `${{DATABASE_URL}}` o la URL local de `.env.example`).
  - **Railway `builder`:** el servicio vivo usa `RAILPACK` (`V3`) aunque `backend/railway.toml` especifica `DOCKERFILE`.
  - **Railway `sleepApplication: true`:** el primer request tras inactividad puede tardar unos segundos en despertar `ShiftFlow` y `Postgres`.
  - **Tests backend:** al limpiar usuarios en tests de integración con SQLAlchemy, usar `DELETE` SQL (`db.execute(delete(User)...)`) para disparar `ON DELETE CASCADE` sobre `user_sessions` (el borrado ORM falla por `user_id NOT NULL`).
  - **`.gitignore`:** `.env.*` ignora incluso `frontend/.env.production.example`.
