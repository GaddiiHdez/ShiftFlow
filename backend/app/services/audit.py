import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import AuditLog


def record_audit(
    db: Session,
    *,
    branch_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    action: str,
    object_type: str,
    object_id: str,
    safe_diff: dict[str, Any] | None = None,
) -> None:
    """Registra un evento de auditoría sin incluir datos personales ni secretos."""
    db.add(
        AuditLog(
            branch_id=branch_id,
            actor_id=actor_id,
            action=action,
            object_type=object_type,
            object_id=object_id,
            safe_diff=safe_diff or {},
        )
    )
