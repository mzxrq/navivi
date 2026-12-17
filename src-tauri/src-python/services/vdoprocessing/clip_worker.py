# Notes: .agents/pymap/services/vdoprocessing/clip_worker.md

import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict

from services.logger.logger import setup_logger

logger = setup_logger("ClipWorker")

_ROOT = Path(__file__).resolve().parents[2]


def run(job: Dict[str, Any], work_dir: Path) -> Dict[str, Any]:
    from services.vdoprocessing.comfyui_i2v_client import _kill_process_tree

    work_dir.mkdir(parents=True, exist_ok=True)
    tag = uuid.uuid4().hex[:8]
    job_file, result_file = work_dir / f"job_{tag}.json", work_dir / f"result_{tag}.json"
    job_file.write_text(
        json.dumps(dict(job, parent_pid=os.getpid(), result=str(result_file)), ensure_ascii=False),
        encoding="utf-8",
    )
    proc = subprocess.Popen([sys.executable, "-m", "services.vdoprocessing.clip_worker", str(job_file)], cwd=_ROOT)
    try:
        code = proc.wait()
    except BaseException:
        _kill_process_tree(proc.pid)
        raise
    finally:
        job_file.unlink(missing_ok=True)
    try:
        if code != 0 or not result_file.is_file():
            raise RuntimeError(f"clip worker ({job['kind']}) exited with code {code}")
        return json.loads(result_file.read_text(encoding="utf-8"))
    finally:
        result_file.unlink(missing_ok=True)


def _watch_parent(pid: int) -> None:
    import psutil

    while True:
        time.sleep(2)
        if not psutil.pid_exists(pid):
            logger.warning("Pipeline (%d) is gone - stopping this clip.", pid)
            try:
                from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient

                ComfyUII2VClient.stop_server()
            finally:
                os._exit(3)


def main(job_file: str) -> None:
    job = json.loads(Path(job_file).read_text(encoding="utf-8"))
    threading.Thread(target=_watch_parent, args=(int(job["parent_pid"]),), daemon=True).start()

    from services.config.job_config import JobConfigManager
    from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient
    from services.vdoprocessing.img2vdo import AttractionVideoGenerator

    result: Dict[str, Any] = {}
    try:
        if job["kind"] == "clip":
            generator = AttractionVideoGenerator(JobConfigManager(job["config_path"]))
            result["clip"] = generator._generate_single_clip_here(
                job["image"], job["prompt"], job["duration"], save_path=job["save_path"], place=job.get("place"),
                ai=job.get("ai"),
            )
        elif job["kind"] == "signlock":
            from services.vdoprocessing.sign_lock import lock_signs

            result["locked"] = lock_signs(job["clip"], job["image"])
        else:
            raise ValueError(f"Unknown job kind {job['kind']!r}")
    finally:
        ComfyUII2VClient.stop_server()
    Path(job["result"]).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
