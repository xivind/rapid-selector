"""The checks on a timer, and Run now. A check never runs twice at once, and a failing one is logged, not raised."""

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.errors import Problem, Refused
from app.services import checks
from app.services.context import CheckContext
from app.storage.models import CheckRun

log = logging.getLogger(__name__)
TRIGGERS = {
    "status": IntervalTrigger(minutes=15, timezone="UTC"),
    "prices": IntervalTrigger(minutes=60, timezone="UTC"),
    "reconcile": CronTrigger(hour=6, minute=0, timezone="UTC"),
}
_running: set[str] = set()  # checks under way; the event loop runs one thing at a time, so a set is enough


def _check(name: str):
    return {"status": checks.run_status, "prices": checks.run_prices, "reconcile": checks.run_reconcile}[name]


def _summary(name: str, run: CheckRun) -> str:
    if run.ok:
        return "ok"
    if run.error:
        return run.error
    n = len(checks._run_warnings(name, run))
    return f"{n} warning{'s' if n != 1 else ''}"


async def run_job_now(ctx: CheckContext, name: str) -> CheckRun:
    if name in _running:
        raise Refused([Problem("", f"{checks.LABELS[name]} is already running.")])
    _running.add(name)
    try:
        run = await _check(name)(ctx)
    finally:
        _running.discard(name)
    log.info("%s checked: %s", name, _summary(name, run))
    return run


def _job(ctx: CheckContext, name: str):
    async def job() -> None:
        if name in _running:
            log.info("%s skipped: already running", name)
            return
        try:
            await run_job_now(ctx, name)
        except Exception as e:  # noqa: BLE001 (a job must never stop the scheduler)
            log.error("%s check failed: %s: %s", name, type(e).__name__, e)

    return job


def build_scheduler(ctx: CheckContext) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    for name, trigger in TRIGGERS.items():
        scheduler.add_job(_job(ctx, name), trigger, id=name, replace_existing=True, misfire_grace_time=300,
                          max_instances=1, coalesce=True)
    return scheduler
