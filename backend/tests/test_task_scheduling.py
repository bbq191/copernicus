import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from copernicus.config import Settings
from copernicus.error_handlers import register_error_handlers
from copernicus.exceptions import QueueFullError, TaskBusyError, TaskNotFoundError
from copernicus.routers.task import limited_router as task_limited_router
from copernicus.routers.task import router as task_router
from copernicus.schemas.task import TaskStatus
from copernicus.services.persistence import PersistenceService
from copernicus.services.task_store import TaskInfo, TaskStore


def _store(tmp_path, *, max_active=2, evaluator=None) -> TaskStore:
    return TaskStore(
        MagicMock(),
        PersistenceService(tmp_path),
        Settings(task_max_active=max_active),
        evaluator=evaluator,
    )


def _fill(store: TaskStore, n: int, *, status=TaskStatus.PROCESSING_ASR, eval_only=False):
    for i in range(n):
        tid = f"{len(store._tasks):032x}"
        t = TaskInfo(tid, eval_only=eval_only)
        t.status = status
        store._tasks[tid] = t


class TestCapacity:
    def test_rejects_when_active_media_tasks_reach_limit(self, tmp_path):
        store = _store(tmp_path, max_active=2)
        _fill(store, 2)
        with pytest.raises(QueueFullError):
            store.ensure_capacity()

    def test_finished_tasks_do_not_count(self, tmp_path):
        store = _store(tmp_path, max_active=2)
        _fill(store, 5, status=TaskStatus.COMPLETED)
        _fill(store, 5, status=TaskStatus.FAILED)
        store.ensure_capacity()

    def test_llm_only_tasks_do_not_count(self, tmp_path):
        store = _store(tmp_path, max_active=1)
        _fill(store, 5, status=TaskStatus.EVALUATING, eval_only=True)
        store.ensure_capacity()

    def test_zero_means_unlimited(self, tmp_path):
        store = _store(tmp_path, max_active=0)
        _fill(store, 50)
        store.ensure_capacity()

    async def test_submit_rejected_before_creating_task(self, tmp_path):
        store = _store(tmp_path, max_active=1)
        _fill(store, 1)
        before = len(store._tasks)
        source = tmp_path / "in.part"
        source.write_bytes(b"audio")
        with pytest.raises(QueueFullError):
            await store.submit_transcript(source, "a.wav")
        assert len(store._tasks) == before
        assert source.exists()  # 被拒绝时上传文件原样保留，由调用方清理

    def test_router_maps_queue_full_to_429(self, tmp_path):
        store = _store(tmp_path, max_active=1)
        _fill(store, 1)
        app = FastAPI()
        app.state.task_store = store
        app.include_router(task_router)
        app.include_router(task_limited_router)
        register_error_handlers(app)

        r = TestClient(app).post(
            "/api/v1/tasks/transcript",
            files={"file": ("a.wav", b"audio-bytes", "audio/wav")},
        )

        assert r.status_code == 429


class TestCancel:
    async def _start_slow_evaluation(self, store, evaluator) -> str:
        started = asyncio.Event()

        async def slow(*args, **kwargs):
            started.set()
            await asyncio.sleep(30)

        evaluator.evaluate = AsyncMock(side_effect=slow)
        task_id = store.submit_text_evaluation("一些文本")
        await asyncio.wait_for(started.wait(), 2)
        return task_id

    async def test_cancel_llm_stage_marks_failed_and_frees_handle(self, tmp_path):
        evaluator = MagicMock()
        store = _store(tmp_path, evaluator=evaluator)
        task_id = await self._start_slow_evaluation(store, evaluator)
        handle = store._handles[task_id]

        store.cancel_task(task_id)
        await asyncio.gather(handle, return_exceptions=True)

        task = store.get(task_id)
        assert task.status == TaskStatus.FAILED
        assert "取消" in task.error
        assert task_id not in store._handles

    async def test_asr_stage_cannot_be_cancelled(self, tmp_path):
        store = _store(tmp_path)
        tid = "a" * 32
        task = TaskInfo(tid)
        task.status = TaskStatus.PROCESSING_ASR
        store._tasks[tid] = task
        store._handles[tid] = MagicMock()

        with pytest.raises(TaskBusyError):
            store.cancel_task(tid)
        store._handles[tid].cancel.assert_not_called()

    async def test_task_queued_for_asr_can_be_cancelled(self, tmp_path):
        store = _store(tmp_path)
        tid = "c" * 32
        task = TaskInfo(tid)
        task.status = TaskStatus.QUEUED_ASR
        store._tasks[tid] = task
        store._handles[tid] = MagicMock()

        store.cancel_task(tid)
        store._handles[tid].cancel.assert_called_once()

    def test_cancel_unknown_task(self, tmp_path):
        with pytest.raises(TaskNotFoundError):
            _store(tmp_path).cancel_task("f" * 32)

    def test_cancel_finished_task_rejected(self, tmp_path):
        store = _store(tmp_path)
        tid = "b" * 32
        done = TaskInfo(tid)
        done.status = TaskStatus.COMPLETED
        store._tasks[tid] = done
        with pytest.raises(TaskBusyError):
            store.cancel_task(tid)

    async def test_cancel_all_stops_background_work(self, tmp_path):
        evaluator = MagicMock()
        store = _store(tmp_path, evaluator=evaluator)
        task_id = await self._start_slow_evaluation(store, evaluator)

        await store.cancel_all()

        assert store.get(task_id).status == TaskStatus.FAILED
        assert store._handles == {}


class TestTaskMetrics:
    async def test_completed_and_failed_tasks_are_counted(self, tmp_path):
        from copernicus import metrics

        store = _store(tmp_path)
        before = {o: _finished(o) for o in ("completed", "failed")}

        async with store._task_lifecycle(_register(store, "d" * 32), "ok"):
            pass
        with pytest.raises(AssertionError):  # 失败被生命周期吞掉，不会向外抛出
            async with store._task_lifecycle(_register(store, "e" * 32), "boom"):
                raise RuntimeError("boom")
            raise AssertionError

        assert _finished("completed") == before["completed"] + 1
        assert _finished("failed") == before["failed"] + 1
        assert any("copernicus_task_duration_seconds_count" in line for line in metrics.task_duration.samples())


class TestTaskIdLogging:
    async def test_logs_emitted_during_a_task_carry_its_task_id(self, tmp_path, caplog):
        import logging

        from copernicus.task_context import install_log_record_factory

        install_log_record_factory()
        store = _store(tmp_path)
        tid = _register(store, "f" * 32)

        async def body():
            logging.getLogger("probe").info("deep inside the task")

        with caplog.at_level(logging.INFO, logger="probe"):
            await store._run_with_timeout(tid, body())

        records = [r for r in caplog.records if r.name == "probe"]
        assert records and records[0].task_id == tid

    async def test_context_is_reset_after_the_task_finishes(self, tmp_path):
        from copernicus.task_context import get_task_id

        store = _store(tmp_path)
        tid = _register(store, "e" * 32)

        async def body():
            pass

        await store._run_with_timeout(tid, body())
        assert get_task_id() == "-"


class TestQueuePositionField:
    def test_reports_position_only_while_queued_for_asr(self, tmp_path):
        model_manager = MagicMock()
        model_manager.queue_position.return_value = 3
        store = TaskStore(
            MagicMock(), PersistenceService(tmp_path), Settings(), model_manager=model_manager,
        )
        tid = _register(store, "a" * 32)
        store._tasks[tid].status = TaskStatus.QUEUED_ASR

        assert store.queue_position(tid) == 3
        model_manager.queue_position.assert_called_once_with("asr", tid)

    def test_none_when_not_queued(self, tmp_path):
        model_manager = MagicMock()
        store = TaskStore(MagicMock(), PersistenceService(tmp_path), Settings(), model_manager=model_manager)
        tid = _register(store, "b" * 32)
        store._tasks[tid].status = TaskStatus.PROCESSING_ASR

        assert store.queue_position(tid) is None
        model_manager.queue_position.assert_not_called()

    def test_none_for_unknown_task(self, tmp_path):
        store = TaskStore(MagicMock(), PersistenceService(tmp_path), Settings())
        assert store.queue_position("c" * 32) is None

    def test_router_includes_the_field(self, tmp_path):
        model_manager = MagicMock()
        model_manager.queue_position.return_value = 2
        store = TaskStore(MagicMock(), PersistenceService(tmp_path), Settings(), model_manager=model_manager)
        tid = _register(store, "d" * 32)
        store._tasks[tid].status = TaskStatus.QUEUED_ASR

        app = FastAPI()
        app.state.task_store = store
        app.include_router(task_router)
        register_error_handlers(app)
        client = TestClient(app)

        body = client.get(f"/api/v1/tasks/{tid}").json()
        assert body["queue_position"] == 2
        assert body["status"] == "queued_asr"


def _register(store: TaskStore, tid: str) -> str:
    store._tasks[tid] = TaskInfo(tid)
    return tid


def _finished(outcome: str) -> float:
    from copernicus import metrics

    return metrics.tasks_finished._values.get((("outcome", outcome),), 0.0)
