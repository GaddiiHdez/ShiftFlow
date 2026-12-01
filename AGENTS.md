# ShiftFlow — instrucciones permanentes del agente
Construye una aplicación web funcional, no solo una maqueta. Lee README.md, PROMPT_MAESTRO.md y todos los documentos en docs/ antes de implementar. fixtures/ contiene datos sintéticos para pruebas y un horario histórico deliberadamente inválido. No lo publiques como válido.

## Reglas innegociables
- Español de México en interfaz, código y API con identificadores en inglés. Zona horaria por sucursal, America/Mazatlan por defecto; fechas locales y minutos enteros.
- Stack: React + TypeScript + Vite + Tailwind + shadcn/ui; FastAPI + Python + SQLAlchemy + Alembic + PostgreSQL; OR-Tools CP-SAT; OpenPyXL; Docker Compose para desarrollo. Monolito modular. Versiones estables compatibles, fijadas en lockfiles; consulta documentación oficial al instalar.
- No sustituir CP-SAT por heurísticas, LLM, datos simulados o respuestas hardcodeadas. No declarar un horario válido sin validación independiente. No relajar reglas obligatorias silenciosamente.
- Seguridad: sin secretos en repositorio; autorización por sucursal en servidor; contraseñas con Argon2id; sesiones seguras; protección CSRF si cookies; no datos personales reales en demos ni logs. No desplegar ni contratar servicios sin autorización.
- Ejecuta pruebas, lint, typecheck, build y migraciones. Si una prueba falla, corrige o documenta el bloqueo real. Nunca inventes resultados. Mantén docs/IMPLEMENTATION_STATUS.md actualizado con decisiones, comandos ejecutados y resultados.
- No borres especificaciones ni fixtures. Los ejemplos no son normativa legal. Ante contradicción prioriza reglas explícitas, seguridad y validación; documenta supuestos y deja reglas configurables.
- Trabaja por incrementos completos; no solicites confirmación de decisiones técnicas reversibles. Sí solicita autorización antes de acciones destructivas, gastos, despliegues externos o cambios de política laboral.
