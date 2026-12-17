# services/tts/idle_watchdog.py

Notes moved out of `services/tts/idle_watchdog.py`, by the name they explain (first line numbers as of the move).

## module

Standalone idle-shutdown watchdog for the local Irodori TTS server.

Terminates the server process after IDLE_TIMEOUT_SECONDS with no activity,
tracked via ACTIVITY_FILE's mtime (touched by IrodoriTTSClient on every
successful request — see ttsengine.py). Run as its own detached process
(spawned by IrodoriTTSClient._ensure_server_running) so it keeps watching
even after the short-lived main.py CLI process that started the server has
already exited — the server and the process that happened to start it are
not the same lifetime.

Usage: python idle_watchdog.py <server_pid> <activity_file> <idle_timeout_seconds>

## _started_at

[NOTE] [Util] A PID plus its start time names one process: the pipeline stops the server between stages without
stopping this watchdog, and Windows soon hands the PID to another program (an ffmpeg or Chromium of the next stage).

## main.poll_interval

[NOTE] [TTS] Frequent enough to shut down close to the deadline, infrequent enough
not to matter as background overhead — never faster than 5s, never
slower than 30s regardless of how long idle_timeout itself is.

## main.(line 61: `while True:`)

[NOTE] [Core] Runs forever as its own detached process until either the watched
server dies on its own or this loop kills it for being idle too long.

## main.last_active

No activity recorded yet — treat "now" as the baseline rather
than killing a server that only just finished starting.
