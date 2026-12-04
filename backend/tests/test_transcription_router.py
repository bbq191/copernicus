from unittest.mock import AsyncMock, MagicMock


class TestSubmitTranscriptEndpoint:
    def test_submit_transcript_success(self, client, mock_task_store):
        response = client.post(
            "/api/v1/tasks/transcript",
            files={"file": ("test.wav", b"fake-audio-bytes", "audio/wav")},
        )

        assert response.status_code == 202
        data = response.json()
        assert data["task_id"] == "test-task-id"
        assert data["status"] == "pending"
        mock_task_store.submit_transcript.assert_called_once()

    def test_submit_transcript_with_hotwords(self, client, mock_task_store):
        response = client.post(
            "/api/v1/tasks/transcript",
            files={"file": ("test.wav", b"fake", "audio/wav")},
            data={"hotwords": '["热词一", "热词二"]'},
        )

        assert response.status_code == 202
        mock_task_store.submit_transcript.assert_called_once()
        call_kwargs = mock_task_store.submit_transcript.call_args
        hotwords_arg = call_kwargs[1].get("hotwords") or call_kwargs[0][2]
        assert hotwords_arg == ["热词一", "热词二"]

    def test_submit_transcript_invalid_hotwords(self, client):
        response = client.post(
            "/api/v1/tasks/transcript",
            files={"file": ("test.wav", b"fake", "audio/wav")},
            data={"hotwords": "not-json"},
        )

        assert response.status_code == 422

    def test_submit_transcript_returns_existing_on_duplicate(self, client, mock_task_store: MagicMock):
        mock_task_store.lookup_by_hash.return_value = "existing-task-id"
        mock_task_store.get.return_value = None

        response = client.post(
            "/api/v1/tasks/transcript",
            files={"file": ("test.wav", b"fake-audio-bytes", "audio/wav")},
        )

        assert response.status_code == 202
        data = response.json()
        assert data["task_id"] == "existing-task-id"
        assert data["existing"] is True
        mock_task_store.submit_transcript.assert_not_called()

    def test_submit_transcript_passes_callback_url_through(self, client, mock_task_store):
        response = client.post(
            "/api/v1/tasks/transcript",
            files={"file": ("test.wav", b"fake", "audio/wav")},
            data={"callback_url": "https://example.com/hook"},
        )

        assert response.status_code == 202
        assert mock_task_store.submit_transcript.call_args.kwargs["callback_url"] == "https://example.com/hook"

    def test_submit_transcript_rejects_non_http_callback_url(self, client, mock_task_store):
        response = client.post(
            "/api/v1/tasks/transcript",
            files={"file": ("test.wav", b"fake", "audio/wav")},
            data={"callback_url": "javascript:alert(1)"},
        )

        assert response.status_code == 422
        mock_task_store.submit_transcript.assert_not_called()


class TestHealthEndpoint:
    def test_health_check(self, client, mock_pipeline):
        response = client.get("/api/v1/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ("healthy", "degraded", "unhealthy")
        assert data["asr"]["status"] in ("ok", "degraded", "down")
        assert data["llm"]["status"] in ("ok", "down")
        assert "tasks" in data


class TestHealthDoesNotLeakHostPaths:
    def test_missing_tts_model_dir_is_reported_without_its_path(self, monkeypatch, tmp_path):
        """TTS 模型目录缺失时只报告状态；目录的绝对路径只进日志，不进接口响应。"""
        from unittest.mock import MagicMock

        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from copernicus.config import settings
        from copernicus.routers.transcription import router as transcription_router
        from copernicus.services.model_manager import ModelManager

        missing_dir = tmp_path / "models" / "chattts"  # chattts_model_dir = models_dir / "chattts"
        monkeypatch.setattr(settings, "models_dir", tmp_path / "models")

        app = FastAPI()
        app.state.pipeline = MagicMock()
        app.state.pipeline.asr.is_loaded.return_value = True
        app.state.pipeline.llm_reachable = AsyncMock(return_value=True)
        app.state.task_store = MagicMock()
        app.state.task_store.get_task_stats.return_value = {
            "active": 0, "completed": 0, "failed": 0, "synthesis_running": 0,
        }
        app.state.model_manager = MagicMock(spec=ModelManager)
        app.state.model_manager.loaded_models = []
        app.state.model_manager.estimated_vram_gb = 0.0
        app.include_router(transcription_router)
        client = TestClient(app)

        data = client.get("/api/v1/health").json()

        assert data["status"] == "degraded"
        assert data["tts"]["status"] == "down"
        detail = data["tts"]["detail"]
        assert detail  # 仍给出可读的说明
        assert str(missing_dir) not in detail
        assert str(tmp_path) not in detail
        assert "/" not in detail and "\\" not in detail
