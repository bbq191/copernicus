from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from copernicus.config import Settings
from copernicus.error_handlers import register_error_handlers
from copernicus.routers.task import limited_router as task_limited_router
from copernicus.routers.task import router as task_router
from copernicus.schemas.task import TaskStatus
from copernicus.schemas.transcription import TranscriptEntrySchema, TranscriptResponse
from copernicus.services.persistence import PersistenceService
from copernicus.services.task_store import TaskInfo, TaskStore
from copernicus.services.transcript_edit import apply_speaker_renames, apply_text_edits

TID_A = "a" * 32
TID_B = "b" * 32


def _entry(i: int, speaker: str, text: str) -> TranscriptEntrySchema:
    return TranscriptEntrySchema(
        timestamp=f"00:0{i}",
        timestamp_ms=i * 1000,
        end_ms=i * 1000 + 900,
        speaker=speaker,
        text=text,
        text_corrected=text,
    )


def _transcript() -> TranscriptResponse:
    return TranscriptResponse(
        transcript=[
            _entry(0, "Speaker 1", "第一句"),
            _entry(1, "Speaker 2", "第二句"),
            _entry(2, "Speaker 1", "第三句"),
        ],
        processing_time_ms=1.0,
    )


class TestTranscriptEditFunctions:
    def test_text_edit_changes_corrected_only(self):
        result, changed = apply_text_edits(_transcript(), {1: "改后"})
        assert changed == 1
        assert result.transcript[1].text_corrected == "改后"
        assert result.transcript[1].text == "第二句"

    def test_out_of_range_and_unchanged_ignored(self):
        _, changed = apply_text_edits(_transcript(), {99: "x", 0: "第一句", -1: "y"})
        assert changed == 0

    def test_rename_and_merge_speakers(self):
        result, affected = apply_speaker_renames(
            _transcript(), {"Speaker 1": "张三", "Speaker 2": "张三"}
        )
        assert affected == 3
        assert {e.speaker for e in result.transcript} == {"张三"}

    def test_rename_only_affects_named_speakers(self):
        result, affected = apply_speaker_renames(_transcript(), {"Speaker 2": "李四"})
        assert affected == 1
        assert [e.speaker for e in result.transcript] == ["Speaker 1", "李四", "Speaker 1"]


@pytest.fixture
def persistence(tmp_path) -> PersistenceService:
    return PersistenceService(tmp_path)


@pytest.fixture
def store(persistence) -> TaskStore:
    return TaskStore(MagicMock(), persistence, Settings())


@pytest.fixture
def api(store) -> TestClient:
    app = FastAPI()
    app.state.task_store = store
    app.include_router(task_router)
    app.include_router(task_limited_router)
    register_error_handlers(app)
    return TestClient(app)


def _seed(persistence, task_id, *, created_at, filename="a.wav", done=True):
    persistence.save_meta(
        task_id, filename=filename, file_hash=task_id, audio_suffix=".wav"
    )
    # 固定创建时间以便断言排序
    persistence.update_meta(task_id, created_at=created_at)
    (persistence.task_dir(task_id) / "audio.wav").write_bytes(b"audio")
    if done:
        persistence.save_json(task_id, "transcript.json", _transcript())


class TestListTasks:
    def test_sorted_newest_first_with_statuses(self, api, persistence, store):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")
        _seed(persistence, TID_B, created_at="2026-02-01T00:00:00+00:00", done=False)

        body = api.get("/api/v1/tasks").json()

        assert [t["task_id"] for t in body["tasks"]] == [TID_B, TID_A]
        assert body["tasks"][0]["status"] == "failed"
        assert body["tasks"][1]["status"] == "completed"
        assert body["total"] == 2

    def test_limit_truncates_but_reports_total(self, api, persistence):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")
        _seed(persistence, TID_B, created_at="2026-02-01T00:00:00+00:00")

        body = api.get("/api/v1/tasks?limit=1").json()

        assert len(body["tasks"]) == 1
        assert body["total"] == 2

    def test_name_prefers_rename_then_title_then_filename(self, api, persistence):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00", filename="raw.wav")
        assert api.get("/api/v1/tasks").json()["tasks"][0]["name"] == "raw.wav"

        persistence.save_data(TID_A, "evaluation.json", {"title": "季度复盘会", "formatted_content": ""})
        assert api.get("/api/v1/tasks").json()["tasks"][0]["name"] == "季度复盘会"

        assert api.patch(f"/api/v1/tasks/{TID_A}", json={"name": " 我的会议 "}).status_code == 204
        assert api.get("/api/v1/tasks").json()["tasks"][0]["name"] == "我的会议"

    def test_rename_unknown_task_is_404(self, api):
        assert api.patch(f"/api/v1/tasks/{TID_A}", json={"name": "x"}).status_code == 404

    def test_invalidated_task_hidden(self, api, persistence, store):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")
        store.restore_from_disk()
        assert api.delete(f"/api/v1/tasks/{TID_A}").status_code == 204

        assert api.get("/api/v1/tasks").json()["tasks"] == []

    def test_offset_pages_through_the_sorted_list(self, api, persistence):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")
        _seed(persistence, TID_B, created_at="2026-02-01T00:00:00+00:00")

        body = api.get("/api/v1/tasks?limit=1&offset=1").json()

        assert [t["task_id"] for t in body["tasks"]] == [TID_A]
        assert body["total"] == 2

    def test_search_matches_name_or_filename(self, api, persistence):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00", filename="示例会议0101.mp4")
        _seed(persistence, TID_B, created_at="2026-02-01T00:00:00+00:00", filename="周例会.wav")
        persistence.save_data(TID_B, "evaluation.json", {"title": "季度复盘会", "formatted_content": ""})

        by_filename = api.get("/api/v1/tasks?search=0101").json()
        assert [t["task_id"] for t in by_filename["tasks"]] == [TID_A]

        by_title = api.get("/api/v1/tasks?search=复盘").json()
        assert [t["task_id"] for t in by_title["tasks"]] == [TID_B]

        assert api.get("/api/v1/tasks?search=不存在的任务").json()["tasks"] == []

    def test_status_filter_matches_completed_failed_and_in_progress(self, api, persistence, store):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")  # completed
        _seed(persistence, TID_B, created_at="2026-02-01T00:00:00+00:00", done=False)  # failed
        tid_c = "c" * 32
        _seed(persistence, tid_c, created_at="2026-03-01T00:00:00+00:00")
        running = TaskInfo(tid_c)
        running.status = TaskStatus.CORRECTING
        store._tasks[tid_c] = running

        assert [t["task_id"] for t in api.get("/api/v1/tasks?status=completed").json()["tasks"]] == [TID_A]
        assert [t["task_id"] for t in api.get("/api/v1/tasks?status=failed").json()["tasks"]] == [TID_B]
        assert [t["task_id"] for t in api.get("/api/v1/tasks?status=in_progress").json()["tasks"]] == [tid_c]

    def test_invalid_status_is_rejected(self, api):
        assert api.get("/api/v1/tasks?status=bogus").status_code == 422


class TestPurge:
    def test_purge_removes_files_memory_and_hash(self, api, persistence, store):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")
        store.restore_from_disk()

        assert api.delete(f"/api/v1/tasks/{TID_A}?purge=true").status_code == 204

        assert not (persistence._upload_dir / TID_A).exists()
        assert store.get(TID_A) is None
        assert store.lookup_by_hash(TID_A) is None

    def test_plain_delete_keeps_files(self, api, persistence, store):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")
        store.restore_from_disk()

        assert api.delete(f"/api/v1/tasks/{TID_A}").status_code == 204

        assert (persistence._upload_dir / TID_A).exists()

    def test_purge_running_task_rejected(self, api, persistence, store):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00", done=False)
        running = TaskInfo(TID_A)
        running.status = TaskStatus.PROCESSING_ASR
        store._tasks[TID_A] = running

        assert api.delete(f"/api/v1/tasks/{TID_A}?purge=true").status_code == 409
        assert (persistence._upload_dir / TID_A).exists()

    def test_purge_unknown_is_404(self, api):
        assert api.delete(f"/api/v1/tasks/{TID_A}?purge=true").status_code == 404


class TestProofreadingEndpoints:
    def _completed(self, persistence, store):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")
        store.restore_from_disk()

    def test_edit_persists_and_refreshes_in_memory_result(self, api, persistence, store):
        self._completed(persistence, store)

        r = api.patch(
            f"/api/v1/tasks/{TID_A}/transcript",
            json={"edits": [{"index": 0, "text_corrected": "修订后"}]},
        )

        assert r.json() == {"updated": 1}
        on_disk = persistence.load_json(TID_A, "transcript.json")
        assert on_disk["transcript"][0]["text_corrected"] == "修订后"
        # 状态接口返回的内存结果也应同步，否则刷新后会看到旧文本
        assert store.get(TID_A).result.transcript[0].text_corrected == "修订后"

    def test_rename_speakers_persists(self, api, persistence, store):
        self._completed(persistence, store)

        r = api.patch(
            f"/api/v1/tasks/{TID_A}/speakers",
            json={"renames": {"Speaker 1": "  张三  "}},
        )

        assert r.json() == {"updated": 2}
        speakers = [e["speaker"] for e in persistence.load_json(TID_A, "transcript.json")["transcript"]]
        assert speakers == ["张三", "Speaker 2", "张三"]

    def test_blank_speaker_name_rejected(self, api, persistence, store):
        self._completed(persistence, store)
        r = api.patch(f"/api/v1/tasks/{TID_A}/speakers", json={"renames": {"Speaker 1": "   "}})
        assert r.status_code == 422

    def test_empty_edit_list_rejected(self, api, persistence, store):
        self._completed(persistence, store)
        assert api.patch(f"/api/v1/tasks/{TID_A}/transcript", json={"edits": []}).status_code == 422

    def test_edit_on_unfinished_task_is_409(self, api, persistence, store):
        _seed(persistence, TID_B, created_at="2026-01-01T00:00:00+00:00", done=False)
        store.restore_from_disk()  # 恢复为 failed
        r = api.patch(
            f"/api/v1/tasks/{TID_B}/transcript",
            json={"edits": [{"index": 0, "text_corrected": "x"}]},
        )
        assert r.status_code == 409

    def test_edit_unknown_task_is_404(self, api):
        r = api.patch(
            f"/api/v1/tasks/{TID_A}/transcript",
            json={"edits": [{"index": 0, "text_corrected": "x"}]},
        )
        assert r.status_code == 404


class TestReadPathsDoNotCreateDirectories:
    def test_load_json_and_has_file_for_unknown_task_leave_no_trace(self, tmp_path):
        persistence = PersistenceService(tmp_path)
        unknown = "e" * 32

        assert persistence.load_json(unknown, "transcript.json") is None
        assert persistence.has_file(unknown, "meta.json") is False
        assert persistence.find_audio(unknown) is None
        assert not (tmp_path / unknown).exists()


class TestRunningTasksAreProtected:
    @pytest.mark.parametrize("suffix", ["", "?purge=true"])
    def test_delete_is_rejected_while_the_task_runs(self, api, persistence, store, suffix):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00", done=False)
        running = TaskInfo(TID_A)
        running.status = TaskStatus.PROCESSING_ASR
        store._tasks[TID_A] = running

        r = api.delete(f"/api/v1/tasks/{TID_A}{suffix}")

        assert r.status_code == 409
        assert store.get(TID_A) is running and (persistence._upload_dir / TID_A).exists()


class TestMediaDownload:
    """下载接口只按音视频后缀推断类型；其余后缀按二进制流返回，且一律禁止类型嗅探。"""

    def test_undeclared_suffix_is_served_as_octet_stream(self, api, persistence, tmp_path):
        source = tmp_path / "incoming.html"
        source.write_text("<script>alert(1)</script>")
        persistence.adopt_media(TID_A, "x.html", TID_A, source, frozenset())

        response = api.get(f"/api/v1/tasks/{TID_A}/media")

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/octet-stream"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert b"alert(1)" in response.content  # 内容原样返回，只是不再被当成页面

    def test_video_suffix_keeps_its_video_type(self, api, persistence, tmp_path):
        source = tmp_path / "incoming.mp4"
        source.write_bytes(b"\x00\x00\x00\x18ftypmp42")
        persistence.adopt_media(TID_A, "clip.mp4", TID_A, source, Settings().video_extensions_set)

        response = api.get(f"/api/v1/tasks/{TID_A}/media")

        assert response.status_code == 200
        assert response.headers["content-type"] == "video/mp4"
        assert response.headers["x-content-type-options"] == "nosniff"

    def test_audio_suffix_keeps_its_audio_type(self, api, persistence):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")

        response = api.get(f"/api/v1/tasks/{TID_A}/media")

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("audio/")
        assert response.headers["x-content-type-options"] == "nosniff"

    def test_frame_download_disables_sniffing(self, api, persistence):
        frames = persistence.frames_dir(TID_A)
        (frames / "frame_0001.jpg").write_bytes(b"\xff\xd8jpeg")

        response = api.get(f"/api/v1/tasks/{TID_A}/frames/frame_0001.jpg")

        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        assert response.headers["x-content-type-options"] == "nosniff"


class TestFrameDownloadStaysInsideUploadDir:
    """关键帧按解析后的真实路径判断：指向上传目录之外的符号链接不能被当成关键帧读出。"""

    def test_symlink_to_a_file_outside_is_not_served(self, api, persistence, tmp_path_factory):
        outside = tmp_path_factory.mktemp("elsewhere") / "secret.jpg"
        outside.write_bytes(b"secret")
        frames = persistence.frames_dir(TID_A)
        (frames / "frame_0001.jpg").symlink_to(outside)

        response = api.get(f"/api/v1/tasks/{TID_A}/frames/frame_0001.jpg")

        assert response.status_code == 404
        assert b"secret" not in response.content
        assert api.app.state.task_store.get_frame_path(TID_A, "frame_0001.jpg") is None

    def test_symlink_to_a_directory_outside_is_not_served(self, api, persistence, tmp_path_factory):
        outside_dir = tmp_path_factory.mktemp("elsewhere")
        (outside_dir / "secret.jpg").write_bytes(b"secret")
        link = persistence.task_dir(TID_A) / "linked"
        link.symlink_to(outside_dir, target_is_directory=True)
        (persistence.frames_dir(TID_A) / "frame_0001.jpg").symlink_to(link / "secret.jpg")

        response = api.get(f"/api/v1/tasks/{TID_A}/frames/frame_0001.jpg")

        assert response.status_code == 404
        assert b"secret" not in response.content

    def test_symlink_to_a_file_inside_the_upload_dir_is_served(self, api, persistence):
        real = persistence.task_dir(TID_A) / "original.jpg"
        real.write_bytes(b"\xff\xd8jpeg")
        (persistence.frames_dir(TID_A) / "frame_0001.jpg").symlink_to(real)

        response = api.get(f"/api/v1/tasks/{TID_A}/frames/frame_0001.jpg")

        assert response.status_code == 200
        assert response.content == b"\xff\xd8jpeg"

    def test_frame_replaced_by_a_directory_is_not_found(self, api, persistence):
        (persistence.frames_dir(TID_A) / "frame_0002.jpg").mkdir()

        assert api.get(f"/api/v1/tasks/{TID_A}/frames/frame_0002.jpg").status_code == 404


class TestDownloadIdentifiersAreStillRejected:
    @pytest.mark.parametrize("task_id", ["Z" * 32, "short", "a" * 31, "%2e%2e"])
    def test_bad_task_id_is_422_without_touching_the_disk(self, api, persistence, task_id):
        response = api.get(f"/api/v1/tasks/{task_id}/media")
        assert response.status_code == 422
        assert response.json()["code"] == "invalid_identifier"
        assert list(persistence._upload_dir.iterdir()) == []

    @pytest.mark.parametrize(
        ("filename", "expected"),
        [
            ("x/..", 404),  # 路径分隔符：到不了关键帧路由
            ("a/b", 404),
            ("a%2Fb", 404),
            ("..%5Csecret.jpg", 422),  # 反斜杠能到路由，同样被白名单拒绝
            ("frame 1.jpg", 422),  # 到了路由，但不在文件名白名单里
            ("frame%201.jpg", 422),
        ],
    )
    def test_bad_frame_name_never_escapes_the_frames_dir(self, api, persistence, filename, expected):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")
        outside = persistence.path_of(TID_A) / "secret.jpg"  # 任务目录下、frames 之外的文件
        outside.write_bytes(b"secret")

        response = api.get(f"/api/v1/tasks/{TID_A}/frames/{filename}")

        assert response.status_code == expected
        assert b"secret" not in response.content


class TestMediaDownloadStaysInsideUploadDir:
    """媒体下载只返回上传目录内的普通文件：历史记录里的 audio_path 可能指向目录或上传目录之外。"""

    def test_audio_path_outside_the_upload_dir_is_not_served(self, api, store, tmp_path_factory):
        outside = tmp_path_factory.mktemp("elsewhere") / "secret.wav"
        outside.write_bytes(b"secret")
        task = TaskInfo(TID_A)
        task.audio_path = str(outside)
        store._tasks[TID_A] = task

        response = api.get(f"/api/v1/tasks/{TID_A}/media")

        assert response.status_code == 404
        assert b"secret" not in response.content

    def test_media_replaced_by_a_directory_is_not_found(self, api, persistence):
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")
        (persistence.task_dir(TID_A) / "audio.wav").unlink()
        (persistence.task_dir(TID_A) / "audio.wav").mkdir()

        assert api.get(f"/api/v1/tasks/{TID_A}/media").status_code == 404
        assert api.get(f"/api/v1/tasks/{TID_A}/results").json()["has_audio"] is False

    def test_symlink_pointing_outside_is_not_served(self, api, persistence, tmp_path_factory):
        outside = tmp_path_factory.mktemp("elsewhere") / "secret.wav"
        outside.write_bytes(b"secret")
        _seed(persistence, TID_A, created_at="2026-01-01T00:00:00+00:00")
        audio = persistence.task_dir(TID_A) / "audio.wav"
        audio.unlink()
        audio.symlink_to(outside)

        response = api.get(f"/api/v1/tasks/{TID_A}/media")

        assert response.status_code == 404
        assert b"secret" not in response.content

    def test_legacy_file_inside_the_upload_dir_is_still_served(self, api, persistence):
        # 旧数据：媒体不在任务目录的 audio.* 约定位置，只能靠记录下来的 audio_path 找到
        legacy = persistence.path_of(TID_A) / "source" / "meeting.wav"
        legacy.parent.mkdir(parents=True)
        legacy.write_bytes(b"legacy audio")
        store: TaskStore = api.app.state.task_store
        task = TaskInfo(TID_A)
        task.audio_path = str(legacy)
        store._tasks[TID_A] = task

        response = api.get(f"/api/v1/tasks/{TID_A}/media")

        assert response.status_code == 200
        assert response.content == b"legacy audio"
