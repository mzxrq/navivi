# services/tts/server_client.py

Notes moved out of `services/tts/server_client.py`, by the name they explain (first line numbers as of the move).

## module

Lifecycle of a local TTS server subprocess: start it on demand, share it across processes, stop it.

The server a client talks to is a separate, bundled process (see bin/Irodori-TTS-Server/README.md).
It is auto-started as a subprocess the first time a request finds the connection refused/closed,
using its own already-synced .venv so nothing here depends on `uv` being on PATH. It is kept running
afterward (not torn down when this process exits) since it's slow to start — it loads a real model —
and every later call in the same session, or a later main.py invocation, should find it already warm.

## _detached_popen_kwargs

Popen kwargs that let a child outlive a short-lived `python main.py ...` CLI invocation.

CREATE_NEW_PROCESS_GROUP: not torn down (or fighting over Ctrl+C) with the parent.
CREATE_NO_WINDOW (not DETACHED_PROCESS): a fully detached process has NO console at all, which some
Fortran/MKL-linked scientific-Python dependencies crash under on Windows ("forrtl: error (200):
program aborting due to window-CLOSE event") — CREATE_NO_WINDOW still shows no visible window but
keeps a (hidden) console allocated.

## _LocalServerClient

Starts, shares and stops one local TTS server subprocess.

A subclass supplies the server's location (`_SERVER_DIR`, `_SERVER_VENV_PYTHON`, `_ACTIVITY_FILE`,
`_PIDFILE`, `_PROCESS_MARKER`, `_SERVER_NAME`), its own `_server_process` slot, and implements
`_spawn_server` and `_missing_server_message`.

## _LocalServerClient._SERVER_START_TIMEOUT_SECONDS

The server's own IRODORI_MODEL_LOAD_TIMEOUT defaults to 300s for loading an already-downloaded model —
and the FIRST run also has to download the model from Hugging Face before that even starts, which isn't
bounded by that setting at all. Generous on purpose: giving up too early on a legitimately slow
first-time download/load is a much worse failure mode than this function just taking a while.

## _LocalServerClient._IDLE_TIMEOUT_SECONDS

How long the server can sit unused before the watchdog (see idle_watchdog.py) shuts it down.
Auto-starting it is only worth doing if it doesn't also sit there forever afterward, especially since
it holds a loaded model — 10 minutes covers the gaps between waypoints in a single pipeline run
without shutting down mid-job, short enough not to waste resources long after the last run finished.

## _LocalServerClient._server_process

Class-level: one server subprocess (and one watchdog) is enough for every client instance/every caller
in this process (main.py's tts/tts-all/attraction commands, and the real audio_step.py pipeline, can
each construct their own client). Each engine class redefines it so engines never share a handle.

## _LocalServerClient._other_process_is_starting_server

Reads the pidfile a spawning process writes right after Popen —
True if some other still-alive process claims to already be
starting the server, so this one should just wait instead of
racing to spawn a second copy.

[HACK] [TTS] Windows hands PIDs out again quickly, and a crash or hard kill leaves the pidfile behind: a live PID is only
believed when its command line really is the server's. A PID that is alive but belongs to something else is a stale file
(removed here, so the server is started); if the command line cannot be read at all the PID is trusted, because starting a
second copy next to a healthy one is the worse mistake.

## _LocalServerClient._touch_activity

Marks the server as just-used — read by idle_watchdog.py (as the
activity file's mtime) to decide whether it's been idle long enough
to shut down. Failure here (e.g. read-only filesystem) shouldn't
break an otherwise-successful TTS call, just the idle-shutdown
feature, so it's swallowed rather than raised.

## _LocalServerClient._start_idle_watchdog

Spawns idle_watchdog.py as its own detached process — not a
thread or asyncio task in THIS process, because this process (a
`python main.py ...` CLI invocation) is typically short-lived and
exits long before 10 minutes of idle TTS server time would ever
elapse; the watchdog has to keep running independently of whatever
started the server to actually catch that.

## _LocalServerClient._start_server.(line 212: `self._touch_activity()`)

Baseline activity timestamp so the watchdog's idle clock
starts from "just launched", not from whatever this file's
mtime happened to be left at by a previous run.

## _LocalServerClient._wait_until_healthy.(line 230: `if process is None:`)

Started by another process (a preview, another stage): if that server's PID is gone it died while loading, and waiting
out the rest of the (many minutes) timeout would only delay the same error.

## _LocalServerClient._ensure_server_running

Starts the local TTS server as a subprocess if it isn't
already reachable, then waits for its /health endpoint to come up.
Raises RuntimeError if it can't be found/started or never becomes
healthy in time — callers should let that propagate rather than
silently continuing to a request that would just fail the same way.

## _LocalServerClient._ensure_server_running.(line 253: `if await self._is_server_up():`)

Check health FIRST — a fresh client in a brand new `main.py` process always starts with
_server_process == None, so without this check every single invocation would fall straight
into the spawn branch below even when a server from an earlier invocation is already up and healthy.

## _LocalServerClient.stop_server

Explicitly terminates the TTS server now, rather than waiting on
its idle timeout. For a single process/job that runs TTS generation
fully up front and then a separate GPU-heavy step afterward (see
the full pipeline) — the 10-minute idle timeout was sized for gaps
BETWEEN waypoints within one job, not for handing the GPU off to a
different consumer right after TTS finishes, so left alone the
server stays fully loaded and fights that next step for VRAM for
most/all of the idle window. Only effective if THIS process is the
one that started the server (holds the live subprocess handle) — a
server left running from an earlier process can't be reached here;
it'll fall back to its own idle-timeout watchdog as before.
