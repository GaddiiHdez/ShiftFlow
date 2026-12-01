# Arquitectura y API
## Estructura esperada
```
frontend/src/{app,features,components,lib,types}
backend/app/{api,domain,services,solver,validation,db,schemas,security,exports}
backend/tests/{unit,integration,solver}
backend/alembic/
frontend/tests/
e2e/
compose.yaml
.env.example
```
Separar funciones puras de dominio, repositorios y transporte HTTP. El solver recibe un snapshot inmutable serializable, no ORM ni llamadas HTTP. El validador independiente recibe snapshot y asignaciones, recomputa sin confiar en variables ni puntuación del solver. Persistir snapshot con cada versión para reproducibilidad. Pydantic tipado y OpenAPI; cliente TS generado o tipado y probado contra contrato. PostgreSQL local en Compose; Railway y Neon son opciones futuras no obligatorias.

## Modelo de datos
UUID PK, timestamps UTC, branch_id donde corresponda; FKs, unique, check y restricciones de integridad. Fechas de negocio en zona de sucursal. Migraciones reversibles cuando sea seguro.
| Entidad | Campos esenciales |
|---|---|
| organizations | id, name |
| users | id, email unique, password_hash, active |
| memberships | user_id, organization_id, branch_id nullable, role |
| branches | id, organization_id, name, timezone, locale |
| areas / positions / skills | id, branch_id, code, name, active; position.area_id |
| employees | id, branch_id, employee_code, display_name, position_id, active |
| employee_skills / employee_areas | employee_id, skill_id/area_id, valid_from/to |
| contracts | employee_id, type, weekly_minutes, workdays, rest_days, valid_from/to |
| shift_templates | branch_id, code, start_minute, end_minute, break_segments JSONB, approved, valid_from/to |
| operating_hours | branch_id, weekday or date override, start_minute, end_minute, area_id |
| availability | employee_id, weekday/date, start_minute, end_minute, available, validity |
| policies | branch_id, version, effective_from, config JSONB, approved_by |
| constraints | branch_id, type, scope, parameters JSONB, priority, weight, valid_from/to, enabled |
| coverage_requirements | branch_id, area_id, weekday/date, interval, minimum, desired |
| absences | employee_id, date_from/to, kind, approved, target_adjustment_minutes, justified_minutes, restricted_note |
| tasks | branch_id, name, area_id, skill_id, exclusive, duration_minutes, required_count, interval |
| schedules | branch_id, week_start, version, status, parent_id, input_snapshot JSONB, revision, published_at |
| schedule_assignments | schedule_id, employee_id, date, shift_template_id nullable, effective_area_id, start/end, breaks, status, locked |
| task_assignments | schedule_assignment_id, task_id, start/end |
| generation_jobs | branch_id, schedule_id, status, request_snapshot, diagnostics, solver_metrics, timestamps |
| audit_logs | branch_id, actor_id, action, object_type/id, safe_diff, timestamp |
No sobrescribir contrato por ausencia. Horario publicado inmutable; modificaciones crean borrador derivado. Unique (branch, week_start, version); máximo una versión publicada vigente por semana; historial conserva versiones sustituidas. Control optimista por revision/ETag. Prohibir doble asignación diaria y acceso cruzado a sucursales. Snapshot captura política, competencias, turnos, restricciones, ausencias y datos de límites de semana.

## API /api/v1
- POST /auth/login, /auth/logout; GET /auth/me. Sesión cookie HttpOnly, SameSite, Secure en producción, CSRF para mutaciones. Rate limit login; sin credenciales predeterminadas en producción.
- GET/POST /branches; GET/PATCH /branches/{id}. CRUD análogo de employees, positions, areas, skills, contracts, shift-templates, availability, rules, coverage, absences, tasks bajo /branches/{id}/. Filtros y paginación; eliminar lógicamente entidades referenciadas.
- POST /branches/{id}/imports/employees/preview y /commit: validar CSV, tamaño limitado, confirmar cambios; errores por fila.
- POST /branches/{id}/schedules {week_start}; GET /branches/{id}/schedules?week_start=...; GET /schedules/{id}.
- POST /schedules/{id}/generate {mode: full|partial, expected_revision, time_limit_seconds}; 202 job_id. GET /jobs/{id}, POST /jobs/{id}/cancel. Un worker persistente con claim transaccional y lease, sin requerir Redis para MVP; recuperar jobs interrumpidos. Solver con límite y StopSearch cuando proceda. Aplicar resultado solo si revisión coincide; de lo contrario conservar como candidato no aplicado.
- PATCH /schedules/{id}/assignments/{id} y POST /schedules/{id}/swap; incluir expected_revision. Permitir borradores inválidos con errores visibles; rechazar entradas estructuralmente inválidas.
- POST /schedules/{id}/validate; GET /schedules/{id}/coverage; CRUD /schedules/{id}/task-assignments; POST /schedules/{id}/publish (valida dentro de transacción); POST /schedules/{id}/clone; GET /schedules/{id}/export.xlsx.
- GET /health/live y /health/ready (sin secretos).

Formato de diagnóstico: {code, severity: error|warning, rule_id, employee_ids, area_id, date, interval, message, suggestions}. Respuesta de validación: {valid, errors, warnings, metrics, revision}. Errores HTTP 401/403/404/409/422/429 según caso. No filtrar notas restringidas a lectores. Renderizar mensajes del servidor como texto, no HTML. Los cambios de reglas invalidan borradores dependientes o requieren regeneración explícita; publicados conservan snapshot.
