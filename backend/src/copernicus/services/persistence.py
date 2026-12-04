"""任务结果与哈希去重索引的 JSON 文件持久化服务。"""

import json
import logging
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from copernicus.exceptions import InvalidIdentifierError
from copernicus.utils.atomic_write import atomic_write

logger = logging.getLogger(__name__)

_FAILURE_FILE = "failure.json"

# task_id 为 uuid4().hex：32 位小写十六进制字符
_SAFE_TASK_ID = re.compile(r'^[0-9a-f]{32}$')


class PersistenceService:
    """管理 upload_dir/{task_id}/ 目录下的 JSON 持久化数据。"""

    def __init__(self, upload_dir: Path) -> None:
        self._upload_dir = upload_dir
        self._upload_dir.mkdir(parents=True, exist_ok=True)

    # -- directory helpers ---------------------------------------------------

    def task_dir(self, task_id: str) -> Path:
        if not _SAFE_TASK_ID.fullmatch(task_id):
            raise InvalidIdentifierError(f"Invalid task_id format: {task_id!r}")
        d = self._upload_dir / task_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def is_managed_file(self, path: Path) -> bool:
        """path 是否为上传目录内的普通文件。

        按解析后的真实路径判断：任务目录里指向目录外的符号链接不算。
        """
        try:
            resolved = path.resolve()
            resolved.relative_to(self._upload_dir.resolve())
        except (OSError, ValueError):
            return False
        return resolved.is_file()

    def count_frames(self, task_id: str) -> int:
        frames = self.path_of(task_id) / "frames"
        return sum(1 for p in frames.iterdir() if p.is_file()) if frames.is_dir() else 0

    # -- JSON read / write ---------------------------------------------------

    def save_json(self, task_id: str, filename: str, model: BaseModel) -> None:
        dest = self.task_dir(task_id) / filename
        atomic_write(dest, model.model_dump_json(indent=2))
        logger.info("Persisted %s for task %s", filename, task_id)

    def save_data(self, task_id: str, filename: str, data: Any) -> None:
        """保存任意可 JSON 序列化的数据（dict 或 list）。"""
        dest = self.task_dir(task_id) / filename
        atomic_write(dest, json.dumps(data, ensure_ascii=False, indent=2))
        logger.info("Persisted %s for task %s", filename, task_id)

    def load_json(self, task_id: str, filename: str) -> dict | None:
        # 读路径不能创建目录：否则对任意 id 的 GET 都会留下永远不被清理的空目录
        path = self.path_of(task_id) / filename
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text("utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("Failed to load %s for task %s: %s", filename, task_id, e)
            return None

    def path_of(self, task_id: str) -> Path:
        """返回 task 目录路径，验证格式但不创建目录（读路径与只读查询用）。"""
        if not _SAFE_TASK_ID.fullmatch(task_id):
            raise InvalidIdentifierError(f"Invalid task_id format: {task_id!r}")
        return self._upload_dir / task_id

    def has_file(self, task_id: str, filename: str) -> bool:
        return (self.path_of(task_id) / filename).exists()

    def delete_file(self, task_id: str, filename: str) -> None:
        path = self.path_of(task_id) / filename
        if path.exists():
            path.unlink()
            logger.info("Deleted %s for task %s", filename, task_id)

    # -- meta ----------------------------------------------------------------

    def save_meta(
        self,
        task_id: str,
        *,
        filename: str,
        file_hash: str,
        audio_suffix: str,
        media_type: str = "audio",
        video_suffix: str | None = None,
    ) -> None:
        meta: dict = {
            "filename": filename,
            "hash": file_hash,
            "audio_suffix": audio_suffix,
            "media_type": media_type,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if video_suffix:
            meta["video_suffix"] = video_suffix
        dest = self.task_dir(task_id) / "meta.json"
        atomic_write(dest, json.dumps(meta, ensure_ascii=False, indent=2))

    def load_meta(self, task_id: str) -> dict | None:
        return self.load_json(task_id, "meta.json")

    def update_meta(self, task_id: str, **fields: str) -> bool:
        """合并更新 meta.json 中的字段；任务不存在返回 False。"""
        meta = self.load_meta(task_id) if self.has_file(task_id, "meta.json") else None
        if meta is None:
            return False
        meta.update(fields)
        atomic_write(
            self.task_dir(task_id) / "meta.json",
            json.dumps(meta, ensure_ascii=False, indent=2),
        )
        return True

    def delete_task(self, task_id: str) -> bool:
        """删除任务目录及其全部文件（原始媒体、结果、关键帧等）。"""
        d = self.path_of(task_id)
        if not d.is_dir():
            return False
        shutil.rmtree(d)
        logger.info("Purged task directory %s", task_id)
        return True

    # -- media ---------------------------------------------------------------

    def adopt_media(
        self,
        task_id: str,
        filename: str,
        file_hash: str,
        source: Path,
        video_extensions: frozenset[str],
    ) -> Path:
        """把已落盘的上传文件移入任务目录并写 meta.json，返回最终路径。

        同一文件系统内是一次 rename，不复制数据；音频/视频按后缀区分存放。
        """
        suffix = Path(filename).suffix or ".bin"
        is_video = suffix.lower() in video_extensions
        dest = self.task_dir(task_id) / f"{'video' if is_video else 'audio'}{suffix}"
        shutil.move(str(source), dest)
        logger.info("Adopted media (%d bytes) for task %s", dest.stat().st_size, task_id)
        if is_video:
            self.save_meta(
                task_id, filename=filename, file_hash=file_hash,
                audio_suffix=suffix, media_type="video", video_suffix=suffix,
            )
        else:
            self.save_meta(task_id, filename=filename, file_hash=file_hash, audio_suffix=suffix)
        return dest

    def find_audio(self, task_id: str) -> Path | None:
        d = self.path_of(task_id)
        if not d.exists():
            return None
        found = next((p for p in d.glob("audio.*") if self.is_managed_file(p)), None)
        if found is not None:
            return found
        # fallback: legacy path ./uploads/audio/{task_id}.*
        legacy_dir = self._upload_dir / "audio"
        if legacy_dir.exists():
            return next((p for p in legacy_dir.glob(f"{task_id}.*") if self.is_managed_file(p)), None)
        return None

    # -- video ---------------------------------------------------------------

    def find_video(self, task_id: str) -> Path | None:
        d = self.path_of(task_id)
        if not d.exists():
            return None
        return next((p for p in d.glob("video.*") if self.is_managed_file(p)), None)

    def frames_dir(self, task_id: str) -> Path:
        d = self.task_dir(task_id) / "frames"
        d.mkdir(parents=True, exist_ok=True)
        return d

    # -- failure status ------------------------------------------------------

    def save_failure(self, task_id: str, error: str) -> None:
        """记录任务失败原因，供服务重启后恢复失败状态；仅对已有 meta.json 的任务生效。"""
        if not self.has_file(task_id, "meta.json"):
            return
        dest = self.task_dir(task_id) / _FAILURE_FILE
        atomic_write(
            dest,
            json.dumps(
                {"error": error, "failed_at": datetime.now(timezone.utc).isoformat()},
                ensure_ascii=False,
            ),
        )

    def load_failure_error(self, task_id: str) -> str | None:
        data = self.load_json(task_id, _FAILURE_FILE)
        return data.get("error") if data else None

    def clear_failure(self, task_id: str) -> None:
        self.delete_file(task_id, _FAILURE_FILE)

    # -- hash index ----------------------------------------------------------

    @property
    def _hash_index_path(self) -> Path:
        return self._upload_dir / "hash_index.json"

    def load_hash_index(self) -> dict[str, str]:
        if not self._hash_index_path.exists():
            return {}
        try:
            data = json.loads(self._hash_index_path.read_text("utf-8"))
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("Failed to load hash index: %s", e)
        return {}

    def save_hash_index(self, index: dict[str, str]) -> None:
        atomic_write(
            self._hash_index_path,
            json.dumps(index, ensure_ascii=False, indent=2),
        )

    # -- scan ----------------------------------------------------------------

    def scan_completed_tasks(self) -> list[dict]:
        """扫描 upload_dir，查找包含 meta.json 的任务目录。

        返回字典列表，键包含：task_id, meta, has_transcript,
        has_evaluation, has_compliance, audio_path。
        """
        results = [
            entry
            for d in self._upload_dir.iterdir()
            if d.is_dir() and (entry := self._scan_entry(d)) is not None
        ]
        logger.debug("Scanned %d persisted tasks from disk", len(results))
        return results

    def scan_task(self, task_id: str) -> dict | None:
        """扫描单个任务目录，结构同 scan_completed_tasks 的条目；不存在返回 None。"""
        d = self.path_of(task_id)
        return self._scan_entry(d) if d.is_dir() else None

    def scan_compliance_reports(self) -> list[tuple[str, dict]]:
        """扫描所有任务目录，返回已持久化的 compliance.json 原始内容：[(task_id, 数据), ...]。

        供"我的待办"列表、合规趋势统计复用，避免各自重复扫描目录。
        """
        results = []
        for d in self._upload_dir.iterdir():
            if not d.is_dir() or not _SAFE_TASK_ID.fullmatch(d.name):
                continue
            data = self.load_json(d.name, "compliance.json")
            if data is not None:
                results.append((d.name, data))
        return results

    def scan_task_ids_using_rule(self, rule_id: int) -> list[str]:
        """规则库变更后找受影响的历史任务：审核来源必须是规则库（见 ComplianceResponse.rules_source），
        且其规则列表里确实包含这条规则 id——一次性上传 CSV 的 rule_id 编号空间不受管理，不纳入。
        """
        return [
            task_id
            for task_id, data in self.scan_compliance_reports()
            if data.get("rules_source") == "library"
            and any(r.get("id") == rule_id for r in data.get("rules", []))
        ]

    def _scan_entry(self, d: Path) -> dict | None:
        meta_path = d / "meta.json"
        if not meta_path.exists():
            return None
        try:
            meta = json.loads(meta_path.read_text("utf-8"))
        except (json.JSONDecodeError, OSError):
            return None

        task_id = d.name
        if not _SAFE_TASK_ID.fullmatch(task_id):
            return None
        audio_path = self.find_audio(task_id)
        video_path = self.find_video(task_id)
        return {
            "task_id": task_id,
            "meta": meta,
            "has_transcript": (d / "transcript.json").exists(),
            "has_evaluation": (d / "evaluation.json").exists(),
            "has_compliance": (d / "compliance.json").exists(),
            "audio_path": str(audio_path) if audio_path else None,
            "has_video": video_path is not None,
        }

