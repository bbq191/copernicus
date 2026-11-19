"""部署工具链：模型清单、打包白名单、FunASR 补丁与 deploy/ 脚本的静态检查。"""

import importlib.util
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from copernicus.config import Settings

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, BACKEND_DIR / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestRequiredModelIds:
    def test_paraformer_mode_lists_four_models(self):
        ids = Settings(asr_mode="paraformer").required_asr_model_ids
        assert len(ids) == 4 and "iic/SenseVoiceSmall" not in ids

    def test_sensevoice_mode_swaps_main_model_and_drops_punc(self):
        s = Settings(asr_mode="sensevoice")
        ids = s.required_asr_model_ids
        assert s.sensevoice_model_dir in ids and s.asr_model_dir not in ids
        assert s.punc_model_dir not in ids

    def test_unset_models_are_skipped(self):
        assert Settings(vad_model_dir="", spk_model_dir="").required_asr_model_ids == [
            Settings().asr_model_dir, Settings().punc_model_dir,
        ]


class TestRequiredHfModels:
    def test_macbert_is_listed_when_enabled(self):
        assert Settings(pycorrector_enabled=True, pycorrector_model="macbert").required_hf_model_ids == [
            "shibing624/macbert4csc-base-chinese"
        ]

    def test_nothing_to_cache_when_disabled_or_other_model(self):
        assert Settings(pycorrector_enabled=False).required_hf_model_ids == []
        assert Settings(pycorrector_enabled=True, pycorrector_model="kenlm").required_hf_model_ids == []


class TestBuildPackage:
    @pytest.fixture(scope="class")
    def mod(self):
        return _load_script("build_package")

    @pytest.mark.parametrize("rel", [
        "src/copernicus/__pycache__/x.pyc", "tests/test_a.py", ".env", ".env.prod", ".env.example",
        "src/nested/.env", "src/auth.json", "src/.env.example.public", "scripts/build_package.py",
    ])
    def test_excluded(self, mod, rel):
        assert mod._is_excluded(Path(rel))

    @pytest.mark.parametrize("rel", [
        "src/copernicus/main.py", ".env.example.public", "scripts/patch_funasr.py",
    ])
    def test_included(self, mod, rel):
        assert not mod._is_excluded(Path(rel))

    def test_install_does_not_select_tracked_env_as_template(self):
        text = (REPO_DIR / "deploy" / "install.sh").read_text(encoding="utf-8")
        lib = (REPO_DIR / "deploy" / "lib.sh").read_text(encoding="utf-8")
        assert ".env.example.public" in text
        assert "backend/.env.prod" not in text
        assert "环境模板是符号链接" in lib
        assert "环境模板的父路径含符号链接" in lib

    def test_read_guards_catch_deliberate_open(self, tmp_path: Path):
        target = tmp_path / "outside.txt"
        target.write_text("synthetic-body\n", encoding="utf-8")
        forbidden = {_inode(target)}
        for opener in (open, tarfile.bltn_open):
            with pytest.raises(AssertionError, match="rejected target was opened"):
                _guard(opener, forbidden)(target, "rb")

    def test_regular_metadata_version_is_preserved(self, mod, tmp_path: Path):
        base = _synthetic_backend(tmp_path)
        (base / "pyproject.toml").write_text('[project]\nversion = "1.2.3"\n', encoding="utf-8")
        archive, _names = mod.build(tmp_path / "out", include_models=False, backend_dir=base)
        assert "copernicus-backend-1.2.3-" in archive.name
        _assert_archive_members(
            archive,
            required={"backend/src/app.py", "backend/pyproject.toml"},
            forbidden=set(),
        )

    def test_metadata_symlink_is_not_read_and_version_falls_back(self, mod, tmp_path: Path):
        base = _synthetic_backend(tmp_path)
        outside = tmp_path / "outside.toml"
        outside.write_text('[project]\nversion = "8.8.8"\n', encoding="utf-8")
        (base / "pyproject.toml").symlink_to(outside)
        forbidden = {_inode(outside)}
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("builtins.open", _guard(open, forbidden))
            mp.setattr(tarfile, "bltn_open", _guard(tarfile.bltn_open, forbidden))
            archive, names = mod.build(tmp_path / "out", include_models=False, backend_dir=base)
        assert "8.8.8" not in archive.name
        assert "copernicus-backend-0.0.0-" in archive.name
        assert "backend/pyproject.toml" not in names
        _assert_archive_members(
            archive,
            required={"backend/src/app.py", "backend/.env.example.public"},
            forbidden={"backend/pyproject.toml"},
        )

    def test_archive_omits_nested_secrets_and_links(self, mod, tmp_path: Path):
        base = _synthetic_backend(tmp_path)
        nested = base / "src" / "nested"
        nested.mkdir()
        secret_env = nested / ".env"
        secret_auth = nested / "auth.json"
        secret_env.write_text("synthetic-env\n", encoding="utf-8")
        secret_auth.write_text("synthetic-auth\n", encoding="utf-8")
        outside = tmp_path / "outside"
        outside.mkdir()
        hidden = outside / "hidden.py"
        hidden.write_text("synthetic-hidden\n", encoding="utf-8")
        (base / "src" / "alias.py").symlink_to(hidden)
        (base / "src" / "linked-dir").symlink_to(outside, target_is_directory=True)
        forbidden = {_inode(path) for path in (secret_env, secret_auth, hidden)}
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("builtins.open", _guard(open, forbidden))
            mp.setattr(tarfile, "bltn_open", _guard(tarfile.bltn_open, forbidden))
            archive, names = mod.build(tmp_path / "out", include_models=False, backend_dir=base)

        assert "backend/src/app.py" in names
        forbidden_names = {
            "backend/src/nested/.env",
            "backend/src/nested/auth.json",
            "backend/src/alias.py",
            "backend/src/linked-dir/hidden.py",
        }
        assert forbidden_names.isdisjoint(names)
        _assert_archive_members(
            archive,
            required={"backend/src/app.py", "backend/.env.example.public"},
            forbidden=forbidden_names,
        )


class TestPatchFunasr:
    @pytest.fixture(scope="class")
    def mod(self):
        return _load_script("patch_funasr")

    def test_apply_is_idempotent_and_keeps_backup(self, mod, tmp_path):
        patch = mod.Patch("m.py", "demo", "# done", ((" old\n", " old\n # done\n"),))
        target = tmp_path / "m.py"
        target.write_text("x\n old\ny\n", encoding="utf-8")

        assert mod.apply(tmp_path, patch) is True
        assert "# done" in target.read_text(encoding="utf-8")
        assert (tmp_path / "m.py.orig").read_text(encoding="utf-8") == "x\n old\ny\n"

        before = target.read_text(encoding="utf-8")
        assert mod.apply(tmp_path, patch) is True
        assert target.read_text(encoding="utf-8") == before

    def test_missing_anchor_reports_failure(self, mod, tmp_path):
        (tmp_path / "m.py").write_text("nothing here", encoding="utf-8")
        patch = mod.Patch("m.py", "demo", "# done", (("absent", "x"),))
        assert mod.apply(tmp_path, patch) is False


def _inode(path: Path) -> tuple[int, int]:
    info = path.stat()
    return info.st_dev, info.st_ino


def _guard(real_open, forbidden: set[tuple[int, int]]):
    def guarded(file, *args, **kwargs):
        handle = real_open(file, *args, **kwargs)
        try:
            info = os.fstat(handle.fileno())
        except OSError:
            return handle
        if (info.st_dev, info.st_ino) in forbidden:
            handle.close()
            raise AssertionError("rejected target was opened")
        return handle

    return guarded


def _synthetic_backend(tmp_path: Path) -> Path:
    base = tmp_path / "backend"
    src = base / "src"
    src.mkdir(parents=True)
    (src / "app.py").write_text("print(1)\n", encoding="utf-8")
    (base / ".env.example.public").write_text("public-template\n", encoding="utf-8")
    return base


def _assert_archive_members(archive: Path, required: set[str], forbidden: set[str]) -> None:
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        names = {item.name for item in members}
    assert required <= names
    assert names.isdisjoint(forbidden)
    assert members
    assert all(item.isreg() for item in members)
    assert not any(item.issym() or item.islnk() for item in members)


def _select_template(tmp_path: Path, template: str | None, preset_env: bool = False) -> tuple[int, str]:
    app = tmp_path / "app"
    backend = app / "backend"
    backend.mkdir(parents=True)
    (backend / ".env.example.public").write_text("public-template\n", encoding="utf-8")
    if preset_env:
        (backend / ".env").write_text("keep-existing\n", encoding="utf-8")
    log = tmp_path / "select.log"
    assignment = f"ENV_TEMPLATE={template!r}\n" if template is not None else "unset ENV_TEMPLATE\n"
    script = f"""
source {REPO_DIR}/deploy/lib.sh
APP_DIR={str(app)!r}
DATA_DIR={str(tmp_path / "data")!r}
SERVER_NAME=_
SERVICE_USER=copernicus
DRY_RUN=0
{assignment}
run() {{ printf 'RUN:%s\\n' "$*" >> {str(log)!r}; }}
die() {{ printf 'DIE:%s\\n' "$*" >> {str(log)!r}; exit 9; }}
log() {{ :; }}
ensure_env_file
"""
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    logged = log.read_text(encoding="utf-8") if log.exists() else ""
    return result.returncode, logged


@pytest.mark.skipif(shutil.which("bash") is None, reason="需要 bash")
class TestDeployScripts:
    @pytest.mark.parametrize("script", ["lib.sh", "install.sh", "uninstall.sh"])
    def test_syntax(self, script):
        subprocess.run(["bash", "-n", str(REPO_DIR / "deploy" / script)], check=True)

    def test_templates_render_without_leftover_placeholders(self, tmp_path):
        cmd = (
            f"source {REPO_DIR}/deploy/lib.sh; SERVER_NAME=demo.local; "
            f"for t in {REPO_DIR}/deploy/templates/*.in; do "
            f'render_template "$t" "{tmp_path}/$(basename "$t" .in)"; done'
        )
        subprocess.run(["bash", "-c", cmd], check=True)
        rendered = list(tmp_path.iterdir())
        assert len(rendered) == 2
        assert all("@" not in f.read_text(encoding="utf-8") for f in rendered)

    @pytest.mark.parametrize("name", [".env", ".env.prod", ".env.example", "auth.json"])
    def test_template_names_and_aliases_never_reach_copy(self, tmp_path: Path, name: str):
        store = tmp_path / "store"
        store.mkdir()
        secret = store / name
        secret.write_text("synthetic-secret\n", encoding="utf-8")
        alias = store / "allowed-name.txt"
        alias.symlink_to(secret)
        for index, chosen in enumerate((secret, alias)):
            code, logged = _select_template(tmp_path / f"case-{index}", str(chosen))
            assert code == 9
            assert "RUN:" not in logged
            assert "synthetic-secret" not in logged

    def test_template_parent_symlink_never_reaches_copy(self, tmp_path: Path):
        real = tmp_path / "real"
        real.mkdir()
        secret = real / "plain.txt"
        secret.write_text("synthetic-secret\n", encoding="utf-8")
        linked = tmp_path / "linked"
        linked.symlink_to(real, target_is_directory=True)
        code, logged = _select_template(tmp_path / "case", str(linked / "plain.txt"))
        assert code == 9
        assert "RUN:" not in logged
        assert "synthetic-secret" not in logged

    def test_default_public_template_is_selected_and_existing_env_is_kept(self, tmp_path: Path):
        code, logged = _select_template(tmp_path / "fresh", None)
        assert code == 0
        assert ".env.example.public" in logged
        assert "RUN:" in logged
        kept, kept_log = _select_template(tmp_path / "kept", None, preset_env=True)
        assert kept == 0
        assert "RUN:" not in kept_log
