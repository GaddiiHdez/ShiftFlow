# ShiftFlow — Planificación y Optimización Inteligente de Horarios Laborales

**ShiftFlow** es una aplicación **Mobile-First** (empaquetable en APK Android con Capacitor y compatible con navegador web) respaldada por un servidor modular en **Python / FastAPI / PostgreSQL** y un motor matemático de programación por restricciones (**Google OR-Tools CP-SAT**) con validación independiente.

Nació para resolver la elaboración semanal de horarios en restaurantes de comida rápida (con sucursal piloto de referencia), garantizando el cumplimiento simultáneo de contratos, jornadas (diurna, mixta y nocturna), descansos mínimos interjornada, cobertura mínima continua por área, incompatibilidades entre colaboradores, ausencias/permisos y asignación de actividades exclusivas (como elaboración de masa).

---

## Arquitectura y Stack Tecnológico

- **Cliente Mobile-First / Android APK (`frontend/`):** React 18 + TypeScript + Vite + Tailwind CSS + Lucide + Capacitor Android (`com.shiftflow.app`), diseño responsivo pensado primero para celular (*bottom navigation*, vista diaria táctil, *bottom-sheet* editor, caché local de lectura) y usable en escritorio.
- **Backend y Motor de Optimización (`backend/`):** Python 3.12 + FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL 16 + **Google OR-Tools CP-SAT (`9.11.4210`)** + Argon2id + OpenPyXL.
- **Separación estricta Dominio / Solver / Validador:**
  - El solver recibe un *snapshot* inmutable serializable (`PlanningSnapshot`) sin ORM ni HTTP.
  - Todo horario generado o editado manualmente pasa por un **validador independiente** (`app/validation/validator.py`) que recomputa intervalos reales, pausas, fronteras entre semanas y cobertura mediante *Event-Point Sweep* antes de permitir la publicación.
  - Si un escenario es inviable (`INFEASIBLE`), un pre-validador y la pasada diagnóstica con *assumption literals* de CP-SAT (`SufficientAssumptionsForInfeasibility`) explican los conflictos reales sin inventar soluciones.

---

## Estructura del Proyecto

```text
ShiftFlow/
├── AGENTS.md                   # Reglas persistentes del proyecto
├── PROMPT_MAESTRO.md           # Especificación de implementación
├── compose.yaml                # Orquestación PostgreSQL 16 + Backend FastAPI
├── .env.example                # Variables de entorno de ejemplo (sin secretos)
├── backend/
│   ├── Dockerfile              # Imagen Python 3.12-slim
│   ├── requirements.txt        # Dependencias fijadas
│   ├── pyproject.toml          # Configuración pytest y ruff
│   ├── alembic/                # Migraciones reversibles (0001, 0002)
│   ├── app/
│   │   ├── api/                # Endpoints FastAPI (/api/v1)
│   │   ├── domain/             # Reglas puras de turnos, intervalos, reglas tipadas y snapshot
│   │   ├── solver/             # Pre-validador + Motor OR-Tools CP-SAT + UNSAT diagnostics
│   │   ├── validation/         # Validador independiente de horarios
│   │   ├── services/           # Snapshot builder, worker persistente con SKIP LOCKED, auditoría
│   │   ├── exports/            # Exportador seguro a Excel (.xlsx) con OpenPyXL
│   │   ├── security/           # Argon2id, sesiones HttpOnly, CSRF, rate limit, RBAC por sucursal
│   │   └── db/                 # Modelos ORM SQLAlchemy, sesión y seed idempotente
│   └── tests/                  # Pruebas unitarias, solver CP-SAT e integración PostgreSQL
├── frontend/
│   ├── capacitor.config.ts     # Configuración Capacitor Android
│   ├── android/                # Proyecto Android nativo generado por Capacitor
│   ├── src/                    # App Mobile-First en React + TS + Tailwind
│   └── tests/                  # Pruebas Vitest + Testing Library
├── e2e/                        # Pruebas Playwright E2E de extremo a extremo
├── fixtures/                   # Datos sintéticos de prueba y horario histórico inválido
└── docs/                       # Especificaciones, ADRs, OpenAPI y manuales
```

---

## Instalación y Arranque Rápido

### Requisitos previos
- **Windows:** Docker Desktop (con WSL2 habilitado), Node.js 20+ / 24+, Git y (opcional para compilar APK) Android Studio / JDK 17+.
- **Linux:** Docker Engine + Docker Compose v2, Node.js 20+, Git.

> **Nota para Windows PowerShell:** Si la política de ejecución bloquea `npm.ps1`, utiliza `npm.cmd` y `npx.cmd`.  
> **Puerto PostgreSQL:** `compose.yaml` expone PostgreSQL en el puerto `5433` por defecto (`POSTGRES_PORT=5433`) para evitar colisiones si ya existe un PostgreSQL local en el puerto `5432`.

### 1. Levantar Backend + PostgreSQL con Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
```

Aplicar migraciones y cargar el *seed* sintético idempotente:

```bash
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.db.seed
```

Verifica que el backend está listo:
- Salud: `http://localhost:8000/api/v1/health/ready` → `{"status":"ready","database":"ok"}`
- Documentación OpenAPI interactiva: `http://localhost:8000/docs` (esquema exportado en [docs/openapi.json](docs/openapi.json))

### 2. Levantar Frontend Mobile-First (Desarrollo)

```bash
cd frontend
npm.cmd install   # en Linux: npm install
npm.cmd run dev   # en Linux: npm run dev
```

Abre en el navegador: `http://localhost:5173`

### 3. Alternativa local sin Docker (Python 3.12 + PostgreSQL local)

1. Crea una base de datos `shiftflow` en tu PostgreSQL local y ajusta `DATABASE_URL` en `.env`.
2. Crea un entorno virtual con **Python 3.12** (recomendado por compatibilidad de binarios de `ortools`):
   ```bash
   cd backend
   python3.12 -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   alembic upgrade head
   python -m app.db.seed
   uvicorn app.main:app --reload --port 8000
   ```

---

## Usuarios Demo Locales (solo desarrollo)

El script `python -m app.db.seed` está **bloqueado cuando `APP_ENV=production`** y crea de forma idempotente dos sucursales aisladas:
- **`Sucursal Demo`**: contiene la plantilla sintética de 18 colaboradores, 12 plantillas de turno, reglas estrictas y el escenario de prueba de inviabilidad explicable (`INFEASIBLE` en `MGR` viernes y sábado).
- **`Sucursal Norte`**: escenario positivo completo de 7 colaboradores de tiempo completo con descansos escalonados, listo para generar horarios `OPTIMAL`, editar, publicar y exportar Excel.

Credenciales locales de prueba (contraseña `ShiftFlowDemo123!`):
- `admin@shiftflow.local` — Administrador de organización (acceso a ambas sucursales).
- `gerente@shiftflow.local` — Gerente únicamente de `Sucursal Demo`.
- `lector@shiftflow.local` — Lector únicamente de `Sucursal Demo` (solo consulta horarios publicados).

---

## Compilación de APK Android con Capacitor

El proyecto Android ya está enlazado en `frontend/android/`. Para actualizar los assets compilados y abrir o compilar el APK:

```bash
cd frontend
npm.cmd run build
npx.cmd cap sync android
```

- Con **Android Studio**: `npx.cmd cap open android` → *Build > Build Bundle(s) / APK(s) > Build APK(s)*.
- Por línea de comandos (con Android SDK/JDK configurado):
  ```bash
  cd frontend/android
  ./gradlew assembleDebug
  ```
- **Nota para pruebas en teléfono físico contra tu PC local:** configura `VITE_API_BASE_URL` apuntando a la IP local de tu servidor (ej. `http://192.168.1.X:8000/api/v1`) e incluye ese origen en `CORS_ORIGINS`.

---

## Pruebas y Puertas de Calidad

### Backend (Docker)
```bash
docker compose exec -T backend ruff check app tests
docker compose exec -T backend pytest
```

### Frontend
```bash
cd frontend
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
```

### Pruebas End-to-End (Playwright)
```bash
cd e2e
npm.cmd install
npx.cmd playwright install chromium
npx.cmd playwright test
```

---

## Índice de Especificación y Manuales

- [AGENTS.md](AGENTS.md) — Reglas permanentes de ingeniería y seguridad.
- [PROMPT_MAESTRO.md](PROMPT_MAESTRO.md) — Misión original del MVP.
- [docs/01-producto.md](docs/01-producto.md) — Visión y requisitos funcionales/no funcionales.
- [docs/02-reglas-y-solver.md](docs/02-reglas-y-solver.md) — Modelo matemático CP-SAT y reglas.
- [docs/03-arquitectura-api.md](docs/03-arquitectura-api.md) — Arquitectura, entidades y contratos API.
- [docs/04-ux.md](docs/04-ux.md) — Diseño UX/UI y flujos.
- [docs/05-pruebas.md](docs/05-pruebas.md) — Matriz de pruebas (`T01`–`T28`).
- [docs/06-roadmap.md](docs/06-roadmap.md) — Fases de entrega.
- [docs/adr/001-arquitectura-y-reglas.md](docs/adr/001-arquitectura-y-reglas.md) — Decisiones de arquitectura y aclaraciones matemáticas.
- [docs/MANUAL_GERENTE.md](docs/MANUAL_GERENTE.md) — Guía rápida de operación semanal.
- [docs/ADMIN_Y_RESPALDOS.md](docs/ADMIN_Y_RESPALDOS.md) — Administración, seguridad y copias de seguridad.
- [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) — Registro verificado de avance y pruebas.

> **Aviso:** Los parámetros incluidos en `fixtures/demo.json` (jornadas 480/450/420 min, descanso interjornada de 8 horas, duración de masa) son parámetros sintéticos de prueba y no constituyen asesoría jurídica ni certificación operativa. Revisa las políticas laborales aplicables antes de operar en producción.
