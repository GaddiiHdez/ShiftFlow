from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.db.session import engine

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def health_live() -> dict[str, str]:
    """Verifica que el proceso HTTP está activo."""
    return {"status": "ok"}


@router.get("/ready")
def health_ready(response: Response) -> dict[str, str]:
    """Verifica disponibilidad de la base de datos configurada sin exponer secretos."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "database": "error"}
