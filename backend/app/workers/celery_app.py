from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "translation_system",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    task_time_limit=60 * 30,  # 30 min hard limit per task
    worker_prefetch_multiplier=1,
)
