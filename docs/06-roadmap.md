# Plan de implementación
## Fase 0 — preparación
Inspeccionar herramientas locales, elegir versiones compatibles, crear estructura, lockfiles, Docker Compose, .env.example y .gitignore. Registrar ADRs. No instalar globalmente ni modificar archivos fuera del workspace sin autorización.
## Fase 1 — base funcional
PostgreSQL, Alembic, modelos, auth, roles, aislamiento sucursal, CRUD de plantilla/turnos/competencias y seed sintético. Frontend con navegación y formularios conectados. Pruebas de seguridad y persistencia.
## Fase 2 — dominio y optimización
Implementar tiempos, políticas, reglas tipadas, cobertura, pausas, objetivos efectivos; validador independiente con unit tests; CP-SAT y diagnóstico. Job persistente, límites de tiempo, cancelación, snapshots. Probar caso positivo, imposible y horario histórico. No continuar si se producen falsos válidos.
## Fase 3 — planificación
UI semanal, edición, errores vinculados, bloqueos, regeneración parcial, tareas, historial y publicación. Flujo completo API/BD. Excel exportable y seguro. Pruebas E2E.
## Fase 4 — entrega
Revisar accesibilidad, responsive, rendimiento, seguridad, documentación y migraciones. Ejecutar comandos de docs/05-pruebas.md. Documentar instalación Windows mediante Docker Desktop/WSL2 si disponible y Linux; alternativa local Python venv y Node con Postgres. README de ejecución con URLs reales, comandos seed y creación de usuario local. Incluir manual breve de gerente, limitaciones y evidencia. No desplegar automáticamente.
## Posterior al MVP
Asistente IA de reglas, portal de empleados, solicitudes, notificaciones, PDF/imagen, demanda por ventas, múltiples organizaciones comerciales, asistencia y nómina. Cada módulo requiere alcance y pruebas nuevos; no bloquear MVP por estas ideas.
