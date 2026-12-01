# Administración, Seguridad y Respaldos — ShiftFlow

## 1. Variables críticas de producción
Antes de operar fuera de desarrollo local, configura un archivo `.env` seguro (nunca lo subas a Git):
- `APP_ENV=production` (deshabilita automáticamente la ejecución de `app.db.seed`).
- `APP_SECRET_KEY`: cadena aleatoria criptográfica de al menos 32 caracteres.
- `SESSION_COOKIE_SECURE=true` (requiere HTTPS delante mediante Nginx/Caddy/Traefik).
- `CORS_ORIGINS`: únicamente los orígenes autorizados de tu frontend o app Capacitor (`https://tu-dominio.com`, `capacitor://localhost`).
- `POSTGRES_PASSWORD`: contraseña robusta única para PostgreSQL.

## 2. Creación de usuarios y asignación de sucursales
El alta de usuarios en producción debe realizarse mediante script administrativo usando `hash_password` (Argon2id) y creando su registro en `memberships` con el rol adecuado (`admin`, `manager` o `reader`). Ejemplo dentro del contenedor backend:

```bash
docker compose exec backend python -c "
from app.db.session import SessionLocal
from app.db.models import User, Membership, Organization
from app.security.passwords import hash_password
from sqlalchemy import select

db = SessionLocal()
org = db.scalar(select(Organization))
u = User(email='nuevo.gerente@empresa.com', display_name='Nuevo Gerente', password_hash=hash_password('CLAVE_SEGURA_TEMPORAL'), active=True)
db.add(u); db.flush()
# Asignar branch_id específico o None si es admin de organización
db.add(Membership(user_id=u.id, organization_id=org.id, branch_id=None, role='admin'))
db.commit()
print('Usuario creado:', u.id)
"
```

## 3. Copias de seguridad y restauración (PostgreSQL)
Respaldo completo comprimido:
```bash
docker compose exec -T postgres pg_dump -U shiftflow -d shiftflow -Fc > backup_shiftflow_$(date +%Y%m%d).dump
```
Restauración en base limpia:
```bash
docker compose exec -T postgres pg_restore -U shiftflow -d shiftflow --clean --if-exists < backup_shiftflow_YYYYMMDD.dump
```
Ejecuta siempre `alembic upgrade head` tras restaurar o actualizar versión.

## 4. Limitaciones actuales del MVP
- **Monoorganización en UI:** El modelo de datos soporta múltiples `organizations`, pero la interfaz de creación de nuevas organizaciones y facturación SaaS quedan para fases posteriores al MVP.
- **Sin turno partido diario:** El modelo actual admite máximo una asignación `WORK` por colaborador y fecha.
- **Sin nómina ni biométrico:** Las horas justificadas y objetivos efectivos sirven exclusivamente para planificación operativa y no calculan salarios, primas dominicales ni horas extra legales.
- **Limitador de login en memoria:** Para despliegue multi-réplica en producción futura, mover `LoginRateLimiter` a un almacenamiento compartido (Redis o tabla en PostgreSQL).
