from typing import Any
from app.services.db_service import db_service


class NotificationService:
    def notify(
        self,
        title: str,
        message: str,
        severity: str = "info",
        category: str = "system",
        employee_id: str | None = None,
        target_role: str | None = None,
        link_path: str | None = None,
    ) -> dict[str, Any]:
        return db_service.create_notification(
            title=title,
            message=message,
            severity=severity,
            category=category,
            employee_id=employee_id,
            target_role=target_role,
            link_path=link_path,
        )


notification_service = NotificationService()
