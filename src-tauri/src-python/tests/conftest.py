"""Shared pytest fixtures for the src-python test suite."""

import os
import sys
import tempfile
from pathlib import Path

# Test logging goes to a throwaway file, not the real services/logger/app.log.
os.environ.setdefault("NAVIVI_LOG_FILE", str(Path(tempfile.gettempdir()) / "navivi-tests.log"))

# Ensure `services.*` imports resolve regardless of the invocation cwd.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


import pytest


def pytest_sessionfinish(session, exitstatus):
    """CI installs every test dependency, so a skip there means one went missing."""
    if not os.environ.get("CI") or exitstatus != 0:
        return
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    skipped = reporter.stats.get("skipped", []) if reporter else []
    if skipped:
        reporter.write_line(f"CI: {len(skipped)} test(s) skipped; every test must run in CI.", red=True)
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture(autouse=True)
def _isolated_job_config_singleton():
    """JobConfigManager is a process-wide singleton (see services/config/job_config.py).
    Reset it before and after every test so state from one test can't leak
    into the next via the shared _instance."""
    from services.config.job_config import JobConfigManager

    JobConfigManager._instance = None
    yield
    JobConfigManager._instance = None


@pytest.fixture(autouse=True)
def _own_render_timings(tmp_path, monkeypatch):
    """Tests never teach the estimate this computer's real speed file anything."""
    monkeypatch.setenv("NAVIVI_TIMINGS_FILE", str(tmp_path / "render_timings.json"))


DATA_KINDS = ("theme", "card-style", "storyboard")  # the built-in add-ons that are only files: the looks every video needs


@pytest.fixture(scope="session")
def _built_in_looks(tmp_path_factory):
    """A folder holding only the built-in data add-ons (themes, card designs, storyboards): the app needs them to draw
    anything, so every test sees them. The code add-ons (voices, scenes) stay hidden; the tests that want them bring them back."""
    import json
    import shutil

    from services import addons

    folder = tmp_path_factory.mktemp("built-in-looks")
    team = Path(__file__).resolve().parents[3] / "addons"  # sea and draft are add-ons now; tests use them as the user would
    for source in [*sorted(addons.BUILTIN_DIR.iterdir()), team / "sea", team / "mine"]:
        try:
            kind = json.loads((source / "addon.json").read_text(encoding="utf-8")).get("kind")
        except (OSError, ValueError):
            continue
        if kind in DATA_KINDS:
            shutil.copytree(source, folder / source.name)
    return folder


@pytest.fixture(autouse=True)
def _no_user_addons(tmp_path, monkeypatch, _built_in_looks):
    """Tests never see the add-ons installed on this computer; they point NAVIVI_ADDONS_DIR at their own."""
    from services import addons

    monkeypatch.setenv("NAVIVI_ADDONS_DIR", str(tmp_path / "no-addons"))
    monkeypatch.setattr(addons, "BUILTIN_DIR", _built_in_looks)  # the code add-ons are hidden; test_builtin_voices.py brings them back
    monkeypatch.setattr(addons, "RECHECK_SECONDS", 0)  # a test edits an add-on and reads it back at once


@pytest.fixture(autouse=True)
def _no_voice_listening(monkeypatch):
    """Tests never load the speech recogniser to measure cue times; test_cue_alignment feeds its own segments."""
    from services import tuning

    monkeypatch.setattr(tuning, "ALIGN_CUES_TO_VOICE", False)


@pytest.fixture(autouse=True)
def _no_dictionary_downloads(tmp_path, monkeypatch):
    """Tests never download JMnedict or read the real shared cache; test_jmnedict builds its own sample."""
    from services.localization import jmnedict

    if "NAVIVI_CACHE_DIR" not in os.environ:
        monkeypatch.setenv("NAVIVI_CACHE_DIR", str(tmp_path / "navivi-cache"))

    def offline(url, target):
        raise OSError("tests do not download dictionaries")

    monkeypatch.setattr(jmnedict, "_download", offline)
    jmnedict._index.cache_clear()
    yield
    jmnedict._index.cache_clear()


@pytest.fixture(autouse=True)
def _no_sdxl_outpaint(monkeypatch):
    """Tests never load SDXL on the GPU; test_jump_cut fakes the pipe itself."""
    from services import tuning

    monkeypatch.setattr(tuning, "ATTRACTION_AI_SURROUNDINGS", False)


@pytest.fixture(autouse=True)
def _clips_in_process(monkeypatch):
    """Tests fake the generators in-process; a child process wouldn't see the fakes."""
    from services import tuning

    monkeypatch.setattr(tuning, "ATTRACTION_CLIP_IN_CHILD", False)

@pytest.fixture
def no_built_ins(tmp_path, monkeypatch):
    """For the tests that count add-ons: nothing built in, so only what the test installs shows."""
    from services import addons

    monkeypatch.setattr(addons, "BUILTIN_DIR", tmp_path / "no-builtin-addons")


@pytest.fixture(autouse=True)
def _voice_packages(monkeypatch):
    """The team's packages (voices, AI clips) count as installed; test_voice_addons and test_builtin_effects check what
    happens when they are not."""
    from services.addons import packaged
    from tests.voice_packages import CLASSES

    monkeypatch.setattr(packaged, "installed", CLASSES.get)
