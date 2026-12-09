from datetime import datetime, timedelta, timezone
import os
from celery import Celery
from sqlalchemy import select
from .main import Complaint, SessionLocal, Status, Priority, Update

celery_app = Celery('civicflow', broker=os.getenv('REDIS_URL', 'redis://localhost:6379/0'))
celery_app.conf.beat_schedule = {
    'escalate-overdue-reports-hourly': {'task': 'app.tasks.escalate_overdue', 'schedule': 3600.0},
}

@celery_app.task(name='app.tasks.escalate_overdue')
def escalate_overdue():
    cutoff = datetime.now(timezone.utc) - timedelta(hours=48)
    with SessionLocal() as db:
        cases = db.scalars(select(Complaint).where(Complaint.created_at < cutoff, Complaint.status.notin_([Status.resolved, Status.closed]), Complaint.priority != Priority.critical)).all()
        for case in cases:
            case.priority = Priority.critical
            case.updated_at = datetime.now(timezone.utc)
            db.add(Update(complaint_id=case.id, message='SLA breach: report escalated for immediate attention.'))
        db.commit()
        return {'escalated': len(cases)}
