"""The job queue. The API puts jobs IN; the worker (in Docker) takes them OUT and runs them.

    API  --enqueue-->  Redis (queue "sync")  --worker picks up-->  runs the function
"""

from functools import lru_cache

from redis import Redis
from rq import Queue

from app.core.config import get_settings

QUEUE_NAME = "sync"


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url)


def get_queue() -> Queue:
    """FastAPI dependency (tests swap it for a queue backed by a fake Redis)."""
    return Queue(QUEUE_NAME, connection=get_redis())
