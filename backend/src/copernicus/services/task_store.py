import asyncio
import contextlib
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from copernicus.schemas.task import TaskStatus, TaskSummary
from copernicus import metrics
from copernicus.schemas.transcription import TranscriptResponse
from copernicus.config import Settings
from copernicus.exceptions import (
    AudioNotFoundError,
    InvalidIdentifierError,
    QueueFullError,
    TaskBusyError,
    TaskNotFoundError,
)
from copernicus.services.compliance import ComplianceService
from copernicus.services.evaluator import EvaluatorService
from copernicus.services.minutes_structure import MinutesStructurer
from copernicus.services.model_manager import ModelManager
from copernicus.services.persistence import PersistenceService
from copernicus.services.pipeline import PipelineService
from copernicus.services.rule_store import RuleStore
from copernicus.services.task_executor import TaskExecutor
from copernicus.services.task_state import (
    LLM_ACTIVE_STATUSES,
    TERMINAL_STATUSES,
    SynthesisJob,
    TaskInfo,
)
from copernicus.services.template_manager import TemplateManager
from copernicus.services.transcript_edit import apply_speaker_renames, apply_text_edits
from copernicus.task_context import reset_task_id, set_task_id

logger = logging.getLogger(__name__)

# 服务重启时仍无结果的任务：进程内状态已丢失，只能标记为失败
_INTERRUPTED_MESSAGE = "服务重启导致任务中断，请重新转写或重新上传"
_CANCELLED_MESSAGE = "任务已取消"

_WEBHOOK_TIMEOUT_S = 5.0

# 失败原因来自任意异常的文本（含 ffmpeg 输出），可能带出主机上的文件或模型目录。
# 这些原因会经任务状态接口返回给调用方并写入 failure.json，落笔前把路径替换掉；完整文本只留在日志里。
# 路径至少含两级；目录名里的空格只在后面还跟着下一级时才算路径的一部分，避免吞掉路径后面的普通文字
_PATH_WORD = r"[^\s/\\\"'<>|]+"
_POSIX_PATH_RE = re.compile(rf"(?<![\w/])(?:file://)?/ *{_PATH_WORD}(?:(?: +{_PATH_WORD})+(?=/)|/ *{_PATH_WORD})+")
_WINDOWS_PATH_RE = re.compile(
    rf"(?<![A-Za-z])[A-Za-z]:\\{_PATH_WORD}(?:(?: +{_PATH_WORD})+(?=\\)|\\{_PATH_WORD})*"
)
_PATH_PLACEHOLDER = "<路径>"


def _redact_paths(text: str) -> str:
    """把文本里的绝对路径（含 Windows 盘符路径）替换为占位符，其余内容原样保留。"""
    return _WINDOWS_PATH_RE.sub(_PATH_PLACEHOLDER, _POSIX_PATH_RE.sub(_PATH_PLACEHOLDER, text))


# 仅这些阶段可安全取消：其余阶段（ASR 推理、视觉扫描）运行在线程中，无法中断，
# 取消协程会让线程继续占用 GPU，同时放行下一个任务，造成显存冲突
_CANCELLABLE_STATUSES: frozenset[TaskStatus] = frozenset({
    TaskStatus.PENDING,
    TaskStatus.QUEUED_ASR,  # 尚未拿到 GPU，放弃排队不会留下失控线程
    TaskStatus.CORRECTING,
    TaskStatus.EVALUATING,
    TaskStatus.AUDITING,
})


def _record_outcome(task: TaskInfo, outcome: str) -> None:
    metrics.tasks_finished.inc(outcome=outcome)
    metrics.task_duration.observe(time.monotonic() - task.created_at, outcome=outcome)


class TaskStore:
    def __init__(
        self,
        pipeline: PipelineService,
        persistence: PersistenceService,
        settings: Settings,
        evaluator: EvaluatorService | None = None,
        compliance: ComplianceService | None = None,
        model_manager: ModelManager | None = None,
        template_manager: TemplateManager | None = None,
        structurer: MinutesStructurer | None = None,
        rule_store: RuleStore | None = None,
    ) -> None:
        self._persistence = persistence
        self._model_manager = model_manager
        self._executor = TaskExecutor(
            pipeline, persistence, settings,
            evaluator=evaluator,
            compliance=compliance,
            model_manager=model_manager,
            template_manager=template_manager,
            structurer=structurer,
            rule_store=rule_store,
        )
        self._synthesis_jobs: dict[str, SynthesisJob] = {}
        self._task_timeout = settings.task_timeout_seconds
        self._max_tasks = settings.task_max_in_memory
        self._max_active = settings.task_max_active
        self._video_extensions = settings.video_extensions_set
        self._handles: dict[str, asyncio.Task] = {}
        self._tasks: dict[str, TaskInfo] = {}
        self._invalidated: set[str] = set()  # 已被用户作废，不再从磁盘惰性恢复
        self._hash_index: dict[str, str] = persistence.load_hash_index()
        self._webhook_tasks: set[asyncio.Task] = set()  # 持有引用防止后台任务被提前回收

    @property
    def persistence(self) -> PersistenceService:
        return self._persistence

    def has_active_llm_tasks(self) -> bool:
        """是否有任务正在占用 LLM/VRAM（用于合成前的冲突检测）。"""
        return any(t.status in LLM_ACTIVE_STATUSES for t in self._tasks.values())

    def active_task_ids(self) -> set[str]:
        """未到终态（非 completed/failed）的任务 id 集合，供磁盘清理服务避让。"""
        return {tid for tid, t in self._tasks.items() if t.status not in TERMINAL_STATUSES}

    def get_media_path(self, task_id: str) -> Path | None:
        """返回任务对应的原始媒体文件路径，优先视频，无视频则音频（含旧数据的 audio_path 兜底）。

        只返回上传目录内的普通文件。兜底的 audio_path 来自历史记录，可能已被换成目录、
        已不存在，或指向上传目录之外，这些都不作为可下载内容返回。
        """
        media_path = self._persistence.find_video(task_id) or self._persistence.find_audio(task_id)
        if media_path is not None:
            return media_path
        task = self.get(task_id)
        if task and task.audio_path:
            legacy = Path(task.audio_path)
            if self._persistence.is_managed_file(legacy):
                return legacy
        return None

    def get_frame_path(self, task_id: str, filename: str) -> Path | None:
        """返回视觉扫描关键帧文件路径；不存在或不是上传目录内的普通文件时返回 None。

        只用 is_file() 判断不够：关键帧如果是符号链接，指向目录外的普通文件也能通过。
        这里与媒体下载一样按解析后的真实路径判断。
        """
        frame_path = self._persistence.path_of(task_id) / "frames" / filename
        return frame_path if self._persistence.is_managed_file(frame_path) else None

    def get_task_stats(self) -> dict[str, int]:
        """返回任务队列统计：active / completed / failed / synthesis_running。"""
        tasks = list(self._tasks.values())
        return {
            "active": sum(1 for t in tasks if t.status not in TERMINAL_STATUSES),
            "completed": sum(1 for t in tasks if t.status == TaskStatus.COMPLETED),
            "failed": sum(1 for t in tasks if t.status == TaskStatus.FAILED),
            "synthesis_running": sum(
                1 for j in self._synthesis_jobs.values() if j.status == "running"
            ),
        }

    def count_by_status(self) -> dict[str, int]:
        """内存中各状态的任务数（含 0 的状态，便于监控图表连续）。"""
        counts = {status.value: 0 for status in TaskStatus}
        for t in self._tasks.values():
            counts[t.status.value] += 1
        return counts

    def queue_position(self, task_id: str) -> int | None:
        """任务正在排队等待 ASR（QUEUED_ASR）时，返回前面还有几个任务；否则 None。"""
        task = self._tasks.get(task_id)
        if task is None or task.status != TaskStatus.QUEUED_ASR or self._model_manager is None:
            return None
        return self._model_manager.queue_position("asr", task_id)

    # -- synthesis job tracking --------------------------------------------------

    def start_synthesis(self, task_id: str) -> bool:
        """标记合成任务开始；若该 task 已有合成在运行则返回 False。"""
        job = self._synthesis_jobs.get(task_id)
        if job is not None and job.status == "running":
            return False
        self._synthesis_jobs[task_id] = SynthesisJob()
        return True

    def get_synthesis_job(self, task_id: str) -> SynthesisJob | None:
        return self._synthesis_jobs.get(task_id)

    def finish_synthesis(self, task_id: str, duration_ms: float, synthesis_time_ms: float) -> None:
        job = self._synthesis_jobs.get(task_id)
        if job:
            job.status = "completed"
            job.duration_ms = duration_ms
            job.synthesis_time_ms = synthesis_time_ms

    def fail_synthesis(self, task_id: str, error: str) -> None:
        job = self._synthesis_jobs.get(task_id)
        if job:
            job.status = "failed"
            job.error = _redact_paths(error)

    # -- hash dedup ----------------------------------------------------------

    def lookup_by_hash(self, file_hash: str) -> str | None:
        """根据文件哈希查找已有 task_id，不存在则返回 None。"""
        task_id = self._hash_index.get(file_hash)
        if task_id is None:
            return None
        # Task still in memory (running / pending)；失败任务不复用，允许同一文件重新提交
        task = self._tasks.get(task_id)
        if task is not None:
            if task.status == TaskStatus.FAILED:
                del self._hash_index[file_hash]
                return None
            return task_id
        # Task completed and persisted to disk
        if self._persistence.has_file(task_id, "transcript.json"):
            return task_id
        # Stale index entry: remove from memory; persisted on next write or restart
        del self._hash_index[file_hash]
        return None

    def _register_hash(self, file_hash: str, task_id: str) -> None:
        self._hash_index[file_hash] = task_id
        self._persistence.save_hash_index(self._hash_index)

    def invalidate_task(self, task_id: str) -> bool:
        """从内存和哈希索引中移除任务，使同一文件可以重新提交处理。

        不删除磁盘上的任何文件，仅清除缓存状态。运行中的任务不允许（协程仍在写结果，
        移出后它既不受 ensure_capacity 计数、也无法再被取消）。
        返回 True 表示任务存在并已清除，False 表示任务不在内存中。
        """
        running = self._tasks.get(task_id)
        if running is not None and running.status not in TERMINAL_STATUSES:
            raise TaskBusyError(f"Task {task_id} is still running")
        task = self._tasks.pop(task_id, None)
        self._invalidated.add(task_id)
        stale_hashes = [h for h, tid in self._hash_index.items() if tid == task_id]
        for h in stale_hashes:
            del self._hash_index[h]
        if stale_hashes:
            self._persistence.save_hash_index(self._hash_index)
        return task is not None or bool(stale_hashes)

    # -- restore from disk ---------------------------------------------------

    def restore_from_disk(self) -> None:
        """扫描上传目录，恢复任务到内存，并从 meta.json 重建 hash index。

        有转写结果的恢复为 COMPLETED；仍保留媒体但无结果的（失败或被重启打断）恢复为 FAILED，
        使前端轮询得到明确状态而非 404，并可通过重新转写恢复。
        """
        index_dirty = False
        for entry in self._persistence.scan_completed_tasks():
            task_id = entry["task_id"]

            # 从 meta.json 重建 hash index（兼容 hash_index.json 丢失/损坏的场景）
            file_hash = entry.get("meta", {}).get("hash")
            if file_hash and file_hash not in self._hash_index:
                self._hash_index[file_hash] = task_id
                index_dirty = True

            if task_id in self._tasks:
                continue
            info = self._build_task_from_disk(entry)
            if info is None:
                continue
            self._tasks[task_id] = info
            logger.info("Restored task %s from disk (%s)", task_id, info.status.value)

        # 清理 hash_index 中指向不存在任务的 stale 条目
        stale = [
            h for h, tid in self._hash_index.items()
            if tid not in self._tasks
            and not self._persistence.has_file(tid, "transcript.json")
        ]
        for h in stale:
            del self._hash_index[h]
        if stale:
            index_dirty = True
            logger.info("Removed %d stale hash index entries", len(stale))

        if index_dirty:
            self._persistence.save_hash_index(self._hash_index)
            logger.info("Rebuilt hash index from meta.json files")

        logger.info("Total tasks in memory: %d", len(self._tasks))

    @staticmethod
    def _disk_status(entry: dict) -> TaskStatus | None:
        """由磁盘内容推断任务状态：有转写为 COMPLETED，仅剩媒体为 FAILED，其余不可恢复。"""
        if entry["has_transcript"]:
            return TaskStatus.COMPLETED
        if entry["audio_path"] or entry["has_video"]:
            return TaskStatus.FAILED
        return None

    def _build_task_from_disk(self, entry: dict) -> TaskInfo | None:
        """依据磁盘扫描条目重建 TaskInfo；无可恢复内容时返回 None。"""
        status = self._disk_status(entry)
        if status is None:
            return None

        task_id = entry["task_id"]
        info = TaskInfo(task_id)
        info.audio_path = entry["audio_path"]
        info.status = status

        if status == TaskStatus.COMPLETED:
            try:
                data = self._persistence.load_json(task_id, "transcript.json")
                if not data:
                    return None
                info.result = TranscriptResponse.model_validate(data)
            except Exception as e:
                logger.warning("Skipping task %s during restore: %s", task_id, e)
                return None
        else:
            info.error = self._failure_error(task_id)
        return info

    def _failure_error(self, task_id: str) -> str:
        # 旧版本写下的 failure.json 可能含主机路径，读取时兜底脱敏
        return _redact_paths(self._persistence.load_failure_error(task_id) or _INTERRUPTED_MESSAGE)

    # -- task management (history / rename / purge / transcript proofreading) --

    def list_tasks(
        self,
        limit: int = 100,
        offset: int = 0,
        search: str | None = None,
        status: str | None = None,
    ) -> tuple[list[TaskSummary], int]:
        """按创建时间倒序返回历史任务摘要，以及（应用 search/status 过滤后的）总数。

        `status` 为 "in_progress" 时匹配所有非 completed/failed 的中间状态。
        search/status 需要先把每条记录都读全（含 `_evaluation_title` 的额外一次磁盘读取）
        才能过滤，不再是单纯按 limit 截断前几条；任务量到了万级以上这里会成为瓶颈，
        目前的部署规模（磁盘任务目录逐个扫描）还远够用。
        """
        entries = [
            e for e in self._persistence.scan_completed_tasks()
            if e["task_id"] not in self._invalidated
        ]
        entries.sort(key=lambda e: e["meta"].get("created_at", ""), reverse=True)

        summaries: list[TaskSummary] = []
        for entry in entries:
            task_id = entry["task_id"]
            live = self._tasks.get(task_id)
            task_status = live.status if live else self._disk_status(entry)
            if task_status is None:
                continue
            if live:
                error = live.error
            else:
                error = self._failure_error(task_id) if task_status == TaskStatus.FAILED else None
            meta = entry["meta"]
            filename = meta.get("filename", "")
            name = meta.get("display_name") or self._evaluation_title(task_id, entry) or filename
            summaries.append(
                TaskSummary(
                    task_id=task_id,
                    name=name,
                    filename=filename,
                    created_at=meta.get("created_at", ""),
                    status=task_status,
                    error=error,
                    has_video=entry["has_video"],
                    has_evaluation=entry["has_evaluation"],
                    has_compliance=entry["has_compliance"],
                )
            )

        summaries = self._filter_tasks(summaries, search, status)
        return summaries[offset : offset + limit], len(summaries)

    @staticmethod
    def _filter_tasks(
        summaries: list[TaskSummary], search: str | None, status: str | None
    ) -> list[TaskSummary]:
        if search and (query := search.strip().lower()):
            summaries = [
                s for s in summaries if query in s.name.lower() or query in s.filename.lower()
            ]
        if status:
            if status == "in_progress":
                summaries = [s for s in summaries if s.status not in TERMINAL_STATUSES]
            else:
                summaries = [s for s in summaries if s.status == status]
        return summaries

    def _evaluation_title(self, task_id: str, entry: dict) -> str:
        if not entry["has_evaluation"]:
            return ""
        data = self._persistence.load_json(task_id, "evaluation.json")
        return (data or {}).get("title", "")

    def rename_task(self, task_id: str, name: str) -> None:
        if not self._persistence.update_meta(task_id, display_name=name):
            raise TaskNotFoundError(f"Task {task_id} not found")

    def purge_task(self, task_id: str) -> bool:
        """彻底删除任务：内存状态、哈希索引与磁盘上的全部文件。运行中的任务不允许删除。"""
        job = self._synthesis_jobs.get(task_id)
        if job and job.status == "running":
            raise TaskBusyError(f"Task {task_id} has a synthesis in progress")
        invalidated = self.invalidate_task(task_id)  # 运行中的任务在这里被拒绝
        deleted = self._persistence.delete_task(task_id)
        self._synthesis_jobs.pop(task_id, None)
        return invalidated or deleted

    def edit_transcript(self, task_id: str, edits: dict[int, str]) -> int:
        """人工修订句段文本并回写，返回实际变更条数。"""
        return self._update_transcript(task_id, lambda t: apply_text_edits(t, edits))

    def rename_speakers(self, task_id: str, renames: dict[str, str]) -> int:
        """重命名/合并说话人并回写，返回受影响句段数。"""
        return self._update_transcript(task_id, lambda t: apply_speaker_renames(t, renames))

    def _update_transcript(self, task_id: str, transform) -> int:
        task = self.get(task_id)
        if task is None:
            raise TaskNotFoundError(f"Task {task_id} not found")
        if task.status != TaskStatus.COMPLETED:
            raise TaskBusyError(f"Task {task_id} is not completed")
        data = self._persistence.load_json(task_id, "transcript.json")
        if data is None:
            raise TaskNotFoundError(f"transcript.json not found for task {task_id}")

        updated, changed = transform(TranscriptResponse.model_validate(data))
        if changed:
            self._persistence.save_json(task_id, "transcript.json", updated)
            task.result = updated
        return changed

    # -- submit methods ------------------------------------------------------

    def _register_task(self, task_id: str, **kwargs) -> TaskInfo:
        """创建 TaskInfo 并存储，必要时淘汰旧任务。"""
        info = TaskInfo(task_id, **kwargs)
        self._tasks[task_id] = info
        self._evict_completed()
        return info

    async def _submit_media_task(
        self,
        source: Path,
        filename: str,
        file_hash: str,
        label: str,
        make_run,
        callback_url: str | None = None,
    ) -> str:
        """音视频任务的公共提交流程：占位 → 媒体落盘 → 启动。

        媒体必须先落盘再启动管线：管线第一个阶段就会读取任务目录里的文件，
        先启动会让它读到写了一半的大文件。
        """
        self.ensure_capacity()
        task_id = uuid.uuid4().hex
        info = self._register_task(task_id, callback_url=callback_url)
        if file_hash:
            # 占位即登记：落盘期间到达的同一文件的重复上传会命中本任务，而不是再开一个
            self._register_hash(file_hash, task_id)
        try:
            media_path = await asyncio.to_thread(
                self._persistence.adopt_media,
                task_id, filename, file_hash, source, self._video_extensions,
            )
        except BaseException:  # 含客户端断开导致的取消：不能留下无媒体的幽灵任务
            self._discard_submission(task_id, file_hash)
            raise
        info.audio_path = str(media_path)
        self._spawn(task_id, make_run(task_id, media_path))
        logger.info("Task %s submitted (%s)", task_id, label)
        return task_id

    def _discard_submission(self, task_id: str, file_hash: str) -> None:
        self._tasks.pop(task_id, None)
        if file_hash and self._hash_index.get(file_hash) == task_id:
            del self._hash_index[file_hash]
            self._persistence.save_hash_index(self._hash_index)
        self._persistence.delete_task(task_id)

    async def submit_transcript(
        self,
        source: Path,
        filename: str,
        hotwords: list[str] | None = None,
        *,
        file_hash: str = "",
        visual_scan: bool = False,
        callback_url: str | None = None,
    ) -> str:
        """提交转写任务。source 是已落盘的上传文件，会被移入任务目录。"""
        return await self._submit_media_task(
            source, filename, file_hash, f"transcript, visual_scan={visual_scan}",
            lambda task_id, media: self._run_transcript(
                task_id, media, filename, hotwords, visual_scan=visual_scan
            ),
            callback_url=callback_url,
        )

    async def submit_standard_minutes(
        self,
        source: Path,
        filename: str,
        hotwords: list[str] | None = None,
        *,
        file_hash: str = "",
        visual_scan: bool = False,
        generate_summary: bool = True,
        template_id: str = "universal",
        callback_url: str | None = None,
    ) -> str:
        """提交标准纪要任务：Pipeline 完成后自动生成摘要。source 是已落盘的上传文件。"""
        return await self._submit_media_task(
            source, filename, file_hash,
            f"standard_minutes, visual_scan={visual_scan}, summary={generate_summary}, template={template_id}",
            lambda task_id, media: self._run_standard_minutes(
                task_id, media, filename, hotwords,
                visual_scan=visual_scan,
                generate_summary=generate_summary,
                template_id=template_id,
            ),
            callback_url=callback_url,
        )

    def _require_parent(self, parent_task_id: str | None) -> None:
        """关联的父任务必须存在。否则结果只会在算完 LLM 后才因目录不存在而落盘失败，白白浪费算力。"""
        if parent_task_id is not None and not self._persistence.has_file(parent_task_id, "meta.json"):
            raise TaskNotFoundError(f"Parent task {parent_task_id} not found")

    def submit_text_evaluation(
        self,
        text: str,
        *,
        template_id: str = "universal",
        parent_task_id: str | None = None,
    ) -> str:
        """提交纯文本评估任务（不需要 ASR）。"""
        self._executor.require_evaluator()
        self._require_parent(parent_task_id)
        task_id = uuid.uuid4().hex
        self._register_task(task_id, eval_only=True, parent_task_id=parent_task_id)
        self._spawn(
            task_id,
            self._run_text_evaluation(task_id, text, template_id),
        )
        logger.info(
            "Task %s submitted (text evaluation, template=%s, parent=%s)",
            task_id, template_id, parent_task_id,
        )
        return task_id

    def submit_compliance_audit(
        self,
        transcript_entries: list[dict],
        rules_bytes: bytes,
        rules_filename: str,
        *,
        parent_task_id: str | None = None,
        use_rule_library: bool = False,
    ) -> str:
        """提交合规审核任务（纯文本，不需要 ASR）。"""
        self._executor.require_compliance()
        self._require_parent(parent_task_id)
        task_id = uuid.uuid4().hex
        self._register_task(task_id, eval_only=True, parent_task_id=parent_task_id)
        self._spawn(
            task_id,
            self._run_compliance_audit(
                task_id, transcript_entries, rules_bytes, rules_filename, use_rule_library
            ),
        )
        logger.info("Task %s submitted (compliance audit, parent=%s)", task_id, parent_task_id)
        return task_id

    # -- rerun methods -------------------------------------------------------

    def rerun_transcript(
        self,
        task_id: str,
        hotwords: list[str] | None = None,
    ) -> str:
        """对已有音频重新执行 ASR 和纠正，返回相同的 task_id。"""
        task = self.get(task_id)
        if task is None:
            raise TaskNotFoundError(f"Task {task_id} not found")
        if task.status not in TERMINAL_STATUSES:
            raise TaskBusyError(f"Task {task_id} is still running")
        self.ensure_capacity()

        media_path = self._persistence.find_video(task_id) or self._persistence.find_audio(task_id)
        if media_path is None:
            raise AudioNotFoundError(f"Audio not found for task {task_id}")

        # reset task state
        task.enter(TaskStatus.PENDING)
        task.result = None
        task.error = None

        # invalidate all prior results
        self._persistence.clear_failure(task_id)
        # 标记重新处理时间，避免生命周期清理把处理中的旧任务当作过期任务
        self._persistence.update_meta(task_id, processed_at=datetime.now(timezone.utc).isoformat())
        self._persistence.delete_file(task_id, "transcript.json")
        self._persistence.delete_file(task_id, "evaluation.json")
        self._persistence.delete_file(task_id, "compliance.json")

        self._spawn(
            task_id,
            # 文件名用落盘文件自己的名字：管线靠后缀判断是否为视频
            self._run_transcript(task_id, media_path, media_path.name, hotwords),
        )
        logger.info("Task %s rerun (transcript)", task_id)
        return task_id

    # -- get -----------------------------------------------------------------

    def get(self, task_id: str) -> TaskInfo | None:
        """获取任务；内存中不存在时（如已被淘汰）尝试从磁盘惰性恢复。"""
        task = self._tasks.get(task_id)
        if task is not None or task_id in self._invalidated:
            return task
        try:
            entry = self._persistence.scan_task(task_id)
        except InvalidIdentifierError:
            return None
        if entry is None:
            return None
        task = self._build_task_from_disk(entry)
        if task is not None:
            self._tasks[task_id] = task
        return task

    # -- memory management ---------------------------------------------------

    def _evict_completed(self) -> None:
        """内存超限时淘汰最早完成/失败的任务。"""
        if len(self._tasks) <= self._max_tasks:
            return
        evict_ids = [tid for tid, t in self._tasks.items() if t.status in TERMINAL_STATUSES]
        # Evict from the front (oldest inserted first, dict preserves insertion order)
        to_remove = len(self._tasks) - self._max_tasks
        for tid in evict_ids[:to_remove]:
            del self._tasks[tid]
            self._synthesis_jobs.pop(tid, None)
        if to_remove > 0:
            logger.info("Evicted %d completed tasks (total: %d)", min(to_remove, len(evict_ids)), len(self._tasks))

    def _mark_failed(self, task: TaskInfo, error: str) -> None:
        """置任务为失败并落盘失败原因，使服务重启后仍能恢复该状态。"""
        task.status = TaskStatus.FAILED
        # 内存与落盘都用脱敏后的文本：服务重启后失败原因从 failure.json 恢复，同样会经接口返回
        reason = _redact_paths(error)
        task.error = reason
        _record_outcome(task, "failed")
        try:
            self._persistence.save_failure(task.task_id, reason)
        except Exception:
            logger.warning("Failed to persist failure of task %s", task.task_id, exc_info=True)
        self._fire_webhook(task)

    # -- webhook notification --------------------------------------------------

    def _fire_webhook(self, task: TaskInfo) -> None:
        """任务到达终态时尽力通知一次：不重试、失败只记日志，不影响任务本身。

        callback_url 由提交方提供，等同于转写/纪要等其他接口参数，不做目标可达性以外的信任校验。
        进程重启后恢复的任务不会再触发（callback_url 不落盘）。
        """
        if not task.callback_url:
            return
        webhook_task = asyncio.create_task(self._send_webhook(task))
        self._webhook_tasks.add(webhook_task)
        webhook_task.add_done_callback(self._webhook_tasks.discard)

    async def _send_webhook(self, task: TaskInfo) -> None:
        import httpx

        payload = {"task_id": task.task_id, "status": task.status.value, "error": task.error}
        try:
            async with httpx.AsyncClient(timeout=_WEBHOOK_TIMEOUT_S) as client:
                resp = await client.post(task.callback_url, json=payload)
            if resp.status_code >= 400:
                logger.warning(
                    "Webhook for task %s returned HTTP %s", task.task_id, resp.status_code
                )
        except Exception:
            logger.warning("Webhook delivery failed for task %s", task.task_id, exc_info=True)

    # -- scheduling ----------------------------------------------------------

    def ensure_capacity(self) -> None:
        """音视频任务排队+运行数已达上限时抛出 QueueFullError（调用方应返回 429）。"""
        if self._max_active <= 0:
            return
        active = sum(
            1 for t in self._tasks.values()
            if not t.eval_only and t.status not in TERMINAL_STATUSES
        )
        if active >= self._max_active:
            raise QueueFullError(f"任务队列已满（{active}/{self._max_active}），请稍后重试")

    def _spawn(self, task_id: str, coro) -> None:
        """在后台运行任务协程（带超时保护），并保存句柄以支持取消。"""
        handle = asyncio.create_task(self._run_with_timeout(task_id, coro))
        self._handles[task_id] = handle

        def _forget(done: asyncio.Task) -> None:
            # 重跑会为同一 task_id 换上新句柄，只清理属于自己的
            if self._handles.get(task_id) is done:
                del self._handles[task_id]

        handle.add_done_callback(_forget)

    def cancel_task(self, task_id: str) -> None:
        """取消排队中或处于 LLM 阶段的任务；ASR 等不可中断的阶段返回 409。"""
        task = self.get(task_id)
        if task is None:
            raise TaskNotFoundError(f"Task {task_id} not found")
        handle = self._handles.get(task_id)
        if handle is None or task.status in TERMINAL_STATUSES:
            raise TaskBusyError(f"Task {task_id} is not running")
        if task.status not in _CANCELLABLE_STATUSES:
            raise TaskBusyError(
                f"当前阶段（{task.status.value}）无法中断，请等待该阶段完成后再取消"
            )
        handle.cancel()

    async def cancel_all(self) -> None:
        """服务关停时取消全部后台任务并等待其退出。"""
        handles = list(self._handles.values())
        for handle in handles:
            handle.cancel()
        await asyncio.gather(*handles, return_exceptions=True)

    # -- timeout wrapper -----------------------------------------------------

    async def _run_with_timeout(self, task_id: str, coro) -> None:
        """为任务协程添加超时保护；同时是整个任务生命周期内日志 task_id 的注入点。"""
        token = set_task_id(task_id)
        try:
            await asyncio.wait_for(coro, timeout=self._task_timeout)
        except asyncio.CancelledError:
            task = self._tasks.get(task_id)
            if task and task.status not in TERMINAL_STATUSES:
                self._mark_failed(task, _CANCELLED_MESSAGE)
            raise
        except asyncio.TimeoutError:
            task = self._tasks.get(task_id)
            if task and task.status not in TERMINAL_STATUSES:
                self._mark_failed(task, f"任务超时（{self._task_timeout}s）")
                logger.error("Task %s timed out after %ds", task_id, self._task_timeout)
        finally:
            reset_task_id(token)

    # -- run implementations -------------------------------------------------

    @contextlib.asynccontextmanager
    async def _task_lifecycle(self, task_id: str, label: str):
        """所有 _run_* 方法通用的 try/except + 状态/错误/日志处理。"""
        task = self._tasks[task_id]
        try:
            yield task
            task.status = TaskStatus.COMPLETED
            _record_outcome(task, "completed")
            logger.info("Task %s completed (%s)", task_id, label)
            self._fire_webhook(task)
        except Exception as e:
            self._mark_failed(task, str(e) or type(e).__name__)
            logger.error(
                "Task %s failed: [%s] %s", task_id, type(e).__name__, e, exc_info=True
            )

    async def _run_text_evaluation(
        self, task_id: str, text: str, template_id: str
    ) -> None:
        async with self._task_lifecycle(task_id, "text evaluation") as task:
            await self._executor.text_evaluation(task, text, template_id)

    async def _run_transcript(
        self,
        task_id: str,
        media_path: Path,
        filename: str,
        hotwords: list[str] | None,
        *,
        visual_scan: bool = False,
    ) -> None:
        async with self._task_lifecycle(task_id, "transcript") as task:
            await self._executor.transcript(
                task, media_path, filename, hotwords, visual_scan=visual_scan
            )

    async def _run_standard_minutes(
        self,
        task_id: str,
        media_path: Path,
        filename: str,
        hotwords: list[str] | None,
        *,
        visual_scan: bool = False,
        generate_summary: bool = True,
        template_id: str = "universal",
    ) -> None:
        async with self._task_lifecycle(task_id, "standard_minutes") as task:
            await self._executor.standard_minutes(
                task, media_path, filename, hotwords,
                visual_scan=visual_scan,
                generate_summary=generate_summary,
                template_id=template_id,
            )

    async def _run_compliance_audit(
        self,
        task_id: str,
        transcript_entries: list[dict],
        rules_bytes: bytes,
        rules_filename: str,
        use_rule_library: bool,
    ) -> None:
        async with self._task_lifecycle(task_id, "compliance audit") as task:
            await self._executor.compliance_audit(
                task, transcript_entries, rules_bytes, rules_filename,
                use_rule_library=use_rule_library,
            )
