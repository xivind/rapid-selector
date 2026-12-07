import asyncio
import logging
from datetime import timedelta

import pytest
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app import scheduler
from app.errors import Refused
from app.services import checks

pytestmark = pytest.mark.anyio


def test_three_jobs_with_their_triggers(ctx):
    s = scheduler.build_scheduler(ctx)
    jobs = {j.id: j for j in s.get_jobs()}
    assert set(jobs) == {"status", "prices", "reconcile"}
    assert isinstance(jobs["status"].trigger, IntervalTrigger)
    assert jobs["status"].trigger.interval == timedelta(minutes=15)
    assert jobs["prices"].trigger.interval == timedelta(minutes=60)
    cron = jobs["reconcile"].trigger
    assert isinstance(cron, CronTrigger) and str(cron.timezone) == "UTC"
    assert {f.name: str(f) for f in cron.fields}["hour"] == "6" and {f.name: str(f) for f in cron.fields}["minute"] == "0"
    for j in jobs.values():
        assert (j.misfire_grace_time, j.max_instances, j.coalesce) == (300, 1, True)
    assert str(s.timezone) == "UTC"


async def test_a_failing_check_logs_one_error_and_goes_on(ctx, seeded, monkeypatch, caplog):
    async def broken(ctx):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(checks, "run_status", broken)
    job = {j.id: j for j in scheduler.build_scheduler(ctx).get_jobs()}["status"]
    caplog.set_level(logging.INFO)
    await job.func()
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert [r.getMessage() for r in errors] == ["status check failed: RuntimeError: database is locked"]


async def test_a_job_logs_its_summary(ctx, seeded, caplog):
    caplog.set_level(logging.INFO)
    job = {j.id: j for j in scheduler.build_scheduler(ctx).get_jobs()}["prices"]
    await job.func()
    assert "prices checked: ok" in caplog.text


async def test_summary_texts(ctx, seeded, fake_openrouter, fake_litellm, caplog):
    caplog.set_level(logging.INFO)
    fake_openrouter.drift_price("moonshotai/kimi-k3", "deepinfra/mxfp4", prompt="0.000003")
    await scheduler.run_job_now(ctx, "prices")
    fake_litellm.down = True
    await scheduler.run_job_now(ctx, "status")
    assert "prices checked: 1 warning" in caplog.text
    assert "status checked: gateway unreachable: ConnectError" in caplog.text


async def test_run_now_refuses_a_second_concurrent_run(ctx, seeded, monkeypatch):
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(ctx):
        started.set()
        await release.wait()
        return await original(ctx)

    original = checks.run_status
    monkeypatch.setattr(checks, "run_status", slow)
    first = asyncio.create_task(scheduler.run_job_now(ctx, "status"))
    await started.wait()
    with pytest.raises(Refused) as e:
        await scheduler.run_job_now(ctx, "status")
    assert [p.message for p in e.value.problems] == ["The status check is already running."]
    release.set()
    assert (await first).check == "status"


async def test_scheduled_run_skips_while_one_runs(ctx, seeded, monkeypatch, caplog):
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(ctx):
        started.set()
        await release.wait()
        return await original(ctx)

    original = checks.run_reconcile
    monkeypatch.setattr(checks, "run_reconcile", slow)
    job = {j.id: j for j in scheduler.build_scheduler(ctx).get_jobs()}["reconcile"]
    first = asyncio.create_task(scheduler.run_job_now(ctx, "reconcile"))
    await started.wait()
    caplog.set_level(logging.INFO)
    await job.func()
    assert "reconcile skipped: already running" in caplog.text
    release.set()
    await first
