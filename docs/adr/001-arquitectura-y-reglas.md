# ADR-001: Arquitectura Mobile-First + Capacitor, Backend Python 3.12 y Aclaraciones Matemáticas

**Fecha:** 2026-12-01  
**Estado:** Aceptado

## 1. Cliente móvil: React + TypeScript + Tailwind + shadcn/ui (Mobile-First) + Capacitor
- **Decisión:** Construir el frontend como una aplicación **Mobile-First** (navegación inferior, vistas diarias por franjas, edición en *bottom sheets*, caché local de lectura) empaquetable como **APK Android con Capacitor**, manteniendo compatibilidad con navegador web para administración/SaaS.
- **Motivo:** Mantiene el 100% del stack del proyecto, evita compilar OR-Tools para Android NDK (no soportado oficialmente por Google), permite un flujo ágil en celular desde el día 1 y deja listo el camino multi-plataforma (Android, iOS, Web).

## 2. Backend y Motor de Optimización en Docker (Python 3.12 + PostgreSQL 16)
- **Decisión:** Ejecutar FastAPI, SQLAlchemy, Alembic y Google OR-Tools CP-SAT en un contenedor Python 3.12 junto con PostgreSQL 16 en `compose.yaml`.
- **Motivo:** El entorno local cuenta con Python 3.14.6, donde paquetes nativos como `ortools` pueden carecer de *wheels* precompilados en Windows. Docker garantiza reproducibilidad y paridad con producción.

## 3. Aclaraciones matemáticas sobre `docs/02-reglas-y-solver.md` y `fixtures/`
1. **Clasificación de `16:00–23:00` (`T01`):** Con periodo nocturno `20:00–06:00` y umbral `night_threshold_minutes = 210`, el intervalo `16:00–23:00` tiene `180` minutos nocturnos (`< 210`), por lo que su clasificación derivada por intervalos es **`mixed`** (`420 min <= 450`), no `night`. Se respeta la fórmula por intervalos y `shift_mix` soportará conteo tanto por clasificación como por banda de duración (`480/450/420`).
2. **Escenario histórico (`T25`):** Se mantiene `fixtures/historical_schedule.json` intacto. El validador reportará los conflictos reales presentes en el archivo (huecos `16:00–17:00` en `MGR`/`GEN` el viernes y `MGR` el sábado; conflicto de tarea `DOUGH` exclusiva en martes/miércoles con un solo general de apertura; solapamiento *soft* `G04`/`M01`) sin emitir falsos positivos. El caso específico de "miércoles sin gerente de apertura" se cubrirá con un test unitario dedicado.
3. **Escenario `demo.json` como caso `INFEASIBLE`:** `demo.json` es estructuralmente inviable en `MGR` viernes y sábado (2 gerentes disponibles con capacidad máxima de `900 min` para cubrir `960 min` continuos `08:00–24:00`). Se usará como caso de prueba de diagnóstico `INFEASIBLE` y se incluirá un escenario demo factible adicional en el *seed* para pruebas positivas de extremo a extremo.
