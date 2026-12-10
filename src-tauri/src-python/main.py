"""
main.py
---------------------------------------------------------------------------
CLI entry point for the GPS-to-navigation-video pipeline.

Every isolated pipeline command (GPS parsing, TTS, attraction videos,
subtitles, video rendering/concat) lives in services/cli/ —
this file is just the argv dispatch on top of them, plus the two
whole-pipeline commands (full_pipeline, render_timeline) that live in
services/vdoprocessing/videopipeline/.
---------------------------------------------------------------------------
"""

import os
import sys
import json
import traceback
from pathlib import Path

try:
    from services.logger.progress import tracker as _tracker
    from services.cli import (
        _output_dir_from_config,
        test_gps,
        test_residential_video,
        test_tts,
        test_tts_all,
        test_overview_tts,
        test_attraction_tts,
        test_attraction_tts_all,
        test_attraction_video,
        test_attraction_videos,
        test_attraction_finalize,
        test_subtitle,
        test_subtitles,
        test_intro_video,
        test_outro_video,
        test_video_concat,
        test_mux_audio,
        test_overview_map,
        test_overview_video,
        test_overview_script,
    )
except Exception as _exc:
    # [NOTE] [Core] A broken install (a missing package, an import-time error) still answers with the one JSON result the app parses.
    print(json.dumps({"success": False, "error": f"The media tools could not start: {_exc}", "traceback": traceback.format_exc()}))
    sys.exit(1)


def split_mode_payload(argv: list) -> list:
    """run_python_blueprint hands over ONE payload argument, so the app sends "tts 3 --force" as a single
    string: split it back into arguments. Only a stage call (argv[1] is a job_config.json path) is split;
    every named command (get_furigana, import_gps_track, install_google_font, the voice and image actions,
    full_pipeline, ...) keeps its payload whole, so a new command needs no entry here. A JSON payload is
    never split either."""
    if (
        len(argv) == 3
        and argv[1].lower().endswith(".json")
        and " " in argv[2].strip()
        and not argv[2].lstrip().startswith(("{", "["))
    ):
        return argv[:2] + argv[2].split()
    return argv


def _set_stopby_visits(job_config_path: str) -> None:
    from services.localization.overview_script import overview_style
    from services.vdoprocessing.stopby_visits import set_visit_all_stopbys
    from services.vdoprocessing.storyboard import of as storyboard_of

    try:
        project = json.loads(Path(job_config_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    set_visit_all_stopbys(storyboard_of(overview_style(project)).visit_all_stopbys)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(
            "Usage: python main.py <path/to/job_config.json> "
            "[gps|map|overview|residential|tts|tts-all|overview-tts|attraction-tts|attraction-tts-all|"
            "attraction|attraction-all|attraction-finalize|intro|outro|subtitle|subtitle-all|concat|mux|"
            "overview-script|leg-scripts|upscale-images] [index] [--force] [--no-llm]\n"
            "       (output dir is always <job_config's directory_path>/video; no mode = the overview map video)\n"
            "       (--force bypasses checkpointing and regenerates everything)\n"
            "       python main.py full_pipeline <path/to/job_config.json> [output_dir] [--force]\n"
            "       python main.py render_timeline <timeline.json> [output_video]\n"
            "       python main.py estimate <path/to/job_config.json>\n"
            "       python main.py <command> <payload>, one of: get_furigana, extract_words, read_document,\n"
            "           import_gps_track (JSON), list_fonts, google_fonts_catalog, install_google_font, system_info,\n"
            "           convert_images (JSON), tts_voices_list, tts_voice_add, tts_voice_delete, tts_voice_preview,\n"
            "           tts_engines, tts_install_kokoro, tts_install_qwen3, tts_install_irodori, comfyui_install,\n"
            "           addons_list, addon_install (JSON), addon_remove (JSON), addon_enable (JSON),\n"
            "           addon_catalog (JSON), addon_install_catalog (JSON)\n"
            "       python main.py addon_check <add-on folder>   (checks an add-on you are writing)",
            file=sys.stderr,
        )
        sys.exit(1)

    # The app sends a payload too long for the Windows command line (a whole script) on stdin.
    if os.environ.pop("NAVIVI_PAYLOAD_STDIN", None) and len(sys.argv) > 2:
        sys.argv[2] = sys.stdin.buffer.read().decode("utf-8")
    sys.argv = split_mode_payload(sys.argv)

    # [NOTE] [Core] --force can appear anywhere on the command line (it's a
    # flag, not a positional arg) — strip it out before any positional
    # parsing below so waypoint_index/output_dir parsing is unaffected.
    force_arg = "--force" in sys.argv
    if force_arg:
        sys.argv = [arg for arg in sys.argv if arg != "--force"]
    # --retake=[...]: overview-tts / tts / attraction-tts voice that file (or the listed kept sentences) anew.
    retake_arg = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--retake=")), None)
    sys.argv = [arg for arg in sys.argv if not arg.startswith("--retake=")]
    # --no-llm: overview-script builds its draft from the route facts alone.
    no_llm_arg = "--no-llm" in sys.argv
    if no_llm_arg:
        sys.argv = [arg for arg in sys.argv if arg != "--no-llm"]

    try:
        command_arg = sys.argv[1]

        # [NOTE] [Furigana] Lightweight utility action: given a JSON array of
        # kanji strings (argv[2]), returns a JSON object mapping each word to
        # its pykakasi-derived hiragana reading.  Used by the frontend
        # Pronunciation Dictionary to auto-fill readings for detected kanji.
        if command_arg == "get_furigana":
            from services.localization.japanese_words import reading_of
            words = json.loads(sys.argv[2]) if len(sys.argv) > 2 else []
            readings = {word: reading_of(word) or "" for word in words}
            print(json.dumps({"success": True, "readings": readings}, ensure_ascii=False))
            sys.exit(0)

        # Reads a GPS file for the import dialog: track points, named waypoints, and the places it stayed at.
        # argv[2] is JSON: {"path", "radius_m"?, "min_stay_sec"?}.
        if command_arg == "import_gps_track":
            from services.gpsparser.stays import DEFAULT_MIN_STAY_SEC, DEFAULT_RADIUS_M, import_track
            args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
            track = import_track(args["path"], float(args.get("radius_m", DEFAULT_RADIUS_M)),
                                 float(args.get("min_stay_sec", DEFAULT_MIN_STAY_SEC)))
            print(json.dumps({"success": True, **track}, ensure_ascii=False))
            sys.exit(0)

        # Words with kanji in a script (whole words, not single kanji), each with its reading.
        # argv[2] is the script text itself.
        if command_arg == "extract_words":
            from services.localization.japanese_words import analyze_words
            text = sys.argv[2] if len(sys.argv) > 2 else ""
            print(json.dumps({"success": True, "words": analyze_words(text)}, ensure_ascii=False))
            sys.exit(0)

        # Place names in the scripts with their readings, for the automatic furigana.
        # argv[2] is JSON: {"text": all scripts, "names": the project's place names}.
        if command_arg == "extract_place_words":
            from services.localization.japanese_words import analyze_place_words
            args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
            words = analyze_place_words(args.get("text") or "", args.get("names") or [])
            print(json.dumps({"success": True, "words": words}, ensure_ascii=False))
            sys.exit(0)

        # Plain text of a PDF / Word / text file the user gave the assistant. argv[2] is the file path.
        if command_arg == "read_document":
            from services.documents import read_document
            result = read_document(sys.argv[2] if len(sys.argv) > 2 else "")
            print(json.dumps(result, ensure_ascii=False))
            sys.exit(0)  # a failure is still a normal reply the chat shows, not a crashed run
        # How long a typed overview script is when spoken, from the project's own voice speed and route.
        # argv[2] is JSON: {"config": job_config.json path, "text": the script}. Read-only, no model.
        if command_arg == "overview_length":
            from services.cli.script_commands import overview_length
            args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
            print(json.dumps(overview_length(args["config"], args.get("text", "")), ensure_ascii=False))
            sys.exit(0)
        # The cue words an overview style understands. argv[2] is JSON: {"style": id}. Read-only.
        if command_arg == "overview_cues":
            from services.vdoprocessing.overview_style import cues_reply
            args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
            print(json.dumps(cues_reply(args.get("style")), ensure_ascii=False))
            sys.exit(0)
        # Google Fonts for one picker language (argv[2]: "ja"/"en"), and installing one (argv[2]: family).
        if command_arg in ("google_fonts_catalog", "install_google_font"):
            from services.localization import google_fonts
            arg = sys.argv[2] if len(sys.argv) > 2 else ""
            try:
                if command_arg == "google_fonts_catalog":
                    reply = {"success": True, "fonts": google_fonts.catalog(arg)}
                else:
                    reply = {"success": True, "files": google_fonts.install(arg)}
            except Exception as exc:
                reply = {"success": False, "error": str(exc)}
            print(json.dumps(reply, ensure_ascii=False))
            sys.exit(0)

        # Installed font families for the font editor's picker.
        if command_arg == "list_fonts":
            from services.localization.fonts import downloaded_font_families, font_languages, installed_font_families
            print(json.dumps(
                {
                    "success": True, "fonts": installed_font_families(), "languages": font_languages(),
                    "downloaded": downloaded_font_families(),
                },
                ensure_ascii=False,
            ))
            sys.exit(0)

        # Voice library (list/add/delete/preview): argv[2] is a JSON payload,
        # stdout is one JSON object. See services/cli/voice_commands.py.
        from services.cli.voice_commands import VOICE_ACTIONS, run_voice_action
        if command_arg in VOICE_ACTIONS:
            payload = json.loads(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].strip() else {}
            print(json.dumps(run_voice_action(command_arg, payload), ensure_ascii=False))
            sys.exit(0)

        # Author's check of one add-on folder: argv[2] is the folder, stdout one JSON object, exit 1 on failure.
        if command_arg == "addon_check":
            from services.cli.addon_check import run as addon_check
            reply = addon_check(sys.argv[2:3])
            print(json.dumps(reply, ensure_ascii=False))
            sys.exit(0 if reply.get("success") else 1)

        # Add-ons: list, install a .nvaddon, remove one. argv[2] is a JSON payload, stdout one JSON object; a failure
        # is {"success": false, "error"} with exit 1. See services/cli/addon_commands.py.
        from services.cli.addon_commands import ADDON_ACTIONS, run_addon_action
        if command_arg in ADDON_ACTIONS:
            payload = json.loads(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].strip() else {}
            reply = run_addon_action(command_arg, payload)
            print(json.dumps(reply, ensure_ascii=False))
            sys.exit(0 if reply.get("success") else 1)

        # Scene list for the project settings: argv[2] is a JSON payload; see services/cli/scene_commands.py.
        from services.cli.scene_commands import SCENE_ACTIONS, run_scene_action
        if command_arg in SCENE_ACTIONS:
            payload = json.loads(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].strip() else {}
            reply = run_scene_action(command_arg, payload)
            print(json.dumps(reply, ensure_ascii=False))
            sys.exit(0 if reply.get("success") else 1)

        # Total/free memory and core count, for the "this model is too big for this PC" hint in Settings.
        if command_arg == "system_info":
            from services.cli.system_commands import system_info
            print(json.dumps(system_info()))
            sys.exit(0)

        # Photo import (HEIC to JPEG): argv[2] is a JSON payload, stdout one JSON object.
        # See services/cli/image_commands.py.
        from services.cli.image_commands import IMAGE_ACTIONS, run_image_action
        if command_arg in IMAGE_ACTIONS:
            payload = json.loads(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].strip() else {}
            print(json.dumps(run_image_action(command_arg, payload), ensure_ascii=False))
            sys.exit(0)

        if command_arg == "estimate":
            from services.render_estimate import estimate

            config = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
            print(json.dumps(estimate(config)))
            sys.exit(0)

        if command_arg == "full_pipeline":
            if len(sys.argv) < 3:
                raise ValueError("full_pipeline requires a source path")
            from services.vdoprocessing.videopipeline import run_full_pipeline

            result = run_full_pipeline(
                sys.argv[2],
                sys.argv[3] if len(sys.argv) > 3 else None,
                force_regenerate=force_arg,
            )
        elif command_arg == "render_timeline":
            if len(sys.argv) < 3:
                raise ValueError("render_timeline requires a timeline path")
            from services.vdoprocessing.videopipeline import render_from_timeline

            result = render_from_timeline(
                sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None
            )
        else:
            # [NOTE] [Core] output_dir_arg is always derived from job_config.json's directory_path here — every mode below shares the same "<project>/video" output dir, none of them take it as a separate CLI argument.
            job_config_arg = command_arg
            output_dir_arg = _output_dir_from_config(job_config_arg)
            # Route (overview/residential) and attraction outputs get their
            # own subfolders under output_dir_arg instead of sharing one
            # flat folder — see helpers.project_route_video_dir/
            # project_attraction_video_dir.
            route_dir_arg = str(Path(output_dir_arg) / "route")
            attraction_dir_arg = str(Path(output_dir_arg) / "attraction")
            mode_arg = sys.argv[2] if len(sys.argv) > 2 else "overview"
            # The single-stop modes see stop-bys the way the full pipeline does
            # (the "course" overview type visits every stop-by with a photo).
            _set_stopby_visits(job_config_arg)

            # [NOTE] [Core] Each branch below is one isolated pipeline step
            # (see services/cli/'s own module docstrings / test_*
            # docstrings) — run individually so a change scoped to one
            # stage doesn't require re-running the whole pipeline just to
            # check it.
            if mode_arg == "gps":
                # [NOTE] [GPS] Step 1 only: parses raw_track.gpx into a cleaned route + summary, no media generated.
                result = test_gps(job_config_arg)
            elif mode_arg == "upscale-images":
                # Only the photo-upscale stage (ESRGAN in ComfyUI, GPU).
                from services.vdoprocessing.videopipeline.upscale_step import upscale_waypoint_images
                from services.vdoprocessing.comfyui_i2v_client import ComfyUII2VClient

                try:
                    result = upscale_waypoint_images(job_config_arg, force=force_arg)
                finally:
                    ComfyUII2VClient.stop_server()
                _tracker.clear()
            elif mode_arg == "map":
                # [NOTE] [Map] Fetches only the overview's background map image (same bbox/padding/crop as the real render, no video) - a seconds-long way to check framing. Optional argv[3] is the output png path.
                result = test_overview_map(job_config_arg, sys.argv[3] if len(sys.argv) > 3 else None)
            elif mode_arg == "residential":
                # [NOTE] [Animation] Renders the per-waypoint leg-by-leg clips (the pydeck chase camera, or 2D with settings.use_pydeck_pedestrian false) — no overview map. Optional argv[3] renders just that ONE leg (0-indexed) instead of every leg.
                leg_index_arg = int(sys.argv[3]) if len(sys.argv) > 3 else None
                result = test_residential_video(
                    job_config_arg, route_dir_arg, force=force_arg, leg_index=leg_index_arg
                )
            elif mode_arg == "leg":
                # [NOTE] [Animation] One walking leg made again (argv[3]: the NN of its 02_waypoint_NN_* clips), every other leg worked out but not rendered.
                result = test_residential_video(job_config_arg, route_dir_arg, force=force_arg, leg_file=int(sys.argv[3]))
            elif mode_arg == "tts":
                # [NOTE] [TTS] Generates narration audio for ONE waypoint (index from argv[3], default 0).
                # None (not output_dir_arg, which is assets/video) so test_tts
                # falls back to its own project_audio_dir default (assets/
                # audio) -- passing output_dir_arg here used to put TTS test
                # output in the video folder instead of the audio one.
                waypoint_index_arg = int(sys.argv[3]) if len(sys.argv) > 3 else 0
                result = test_tts(job_config_arg, None, waypoint_index_arg, force=force_arg, retake=retake_arg)
            elif mode_arg == "tts-all":
                # [NOTE] [TTS] The pipeline's whole TTS step: overview, every leg and every attraction narration, plus cue times.
                result = test_tts_all(job_config_arg, None, force=force_arg)
            elif mode_arg == "overview-tts":
                # [NOTE] [TTS] Generates only the overview narration audio.
                # --retake=intro|overview[:2,5]: that file (or those of its sentences) gets a new take even when its words are unchanged.
                result = test_overview_tts(job_config_arg, None, force=force_arg, retake=retake_arg)
            elif mode_arg == "attraction-tts":
                # [NOTE] [TTS] Generates the attraction-only narration audio for ONE waypoint (index from argv[3], default 0).
                waypoint_index_arg = int(sys.argv[3]) if len(sys.argv) > 3 else 0
                result = test_attraction_tts(job_config_arg, None, waypoint_index_arg, force=force_arg, retake=retake_arg)
            elif mode_arg == "attraction-tts-all":
                # [NOTE] [TTS] Generates the attraction-only narration audio for every waypoint that has one (unconnected stop-bys are skipped).
                result = test_attraction_tts_all(job_config_arg, None, force=force_arg)
            elif mode_arg == "attraction":
                # [NOTE] [Animation] Generates ONE waypoint's attraction (pan/outpaint) video from its popup image (index from argv[3], default 0).
                waypoint_index_arg = int(sys.argv[3]) if len(sys.argv) > 3 else 0
                result = test_attraction_video(
                    job_config_arg, attraction_dir_arg, waypoint_index_arg, force=force_arg
                )
            elif mode_arg == "attraction-all":
                # [NOTE] [Animation] Generates attraction videos for every waypoint that has a popup image.
                result = test_attraction_videos(job_config_arg, attraction_dir_arg, force=force_arg)
            elif mode_arg == "attraction-finalize":
                # [NOTE] [Editor] Combines a multi-image waypoint's already-generated pending clips into the final deliverable (index from argv[3], default 0) — see test_attraction_finalize's docstring.
                waypoint_index_arg = int(sys.argv[3]) if len(sys.argv) > 3 else 0
                result = test_attraction_finalize(
                    job_config_arg, attraction_dir_arg, waypoint_index_arg
                )
            # [NOTE] [Core] intro/outro are on-demand CLI test hooks mirroring the
            # pipeline's own render_intro_clip/render_outro_clip steps.
            elif mode_arg == "intro":
                result = test_intro_video(job_config_arg, output_dir_arg)
            elif mode_arg == "outro":
                result = test_outro_video(job_config_arg, output_dir_arg)
            elif mode_arg == "subtitle":
                # [NOTE] [Subtitle] Generates the .srt for ONE waypoint from its matching TTS audio (index from argv[3], default 0). None = the project's assets/subtitles (output_dir_arg is assets/video, which is where these used to land by mistake).
                waypoint_index_arg = int(sys.argv[3]) if len(sys.argv) > 3 else 0
                result = test_subtitle(
                    job_config_arg, None, waypoint_index_arg, force=force_arg
                )
            elif mode_arg == "subtitle-all":
                # [NOTE] [Subtitle] Generates every .srt the pipeline makes (legs, overview, attractions) from the audio on disk.
                result = test_subtitles(job_config_arg, None, force=force_arg)
            elif mode_arg == "concat":
                # [NOTE] [Editor] Joins explicit clip paths (argv[3:]) — or, with none given, every *.mp4 already in the output dir in filename order — into 03_concat.mp4.
                clip_paths_arg = sys.argv[3:] if len(sys.argv) > 3 else None
                result = test_video_concat(
                    job_config_arg, output_dir_arg, clip_paths_arg
                )
            elif mode_arg == "mux":
                # [NOTE] [Editor] Muxes an existing audio file onto an existing video file: argv[3]=video path, argv[4]=audio path, optional argv[5]=output filename (else "<video-stem>_muxed.mp4", written under assets/video/). Standalone version of the mux the real pipeline runs internally — no re-render, just combines two files already on disk.
                if len(sys.argv) < 5:
                    raise ValueError("mux requires a video path (argv[3]) and an audio path (argv[4])")
                result = test_mux_audio(
                    job_config_arg, sys.argv[3], sys.argv[4],
                    output_dir_arg, sys.argv[5] if len(sys.argv) > 5 else None,
                )
            elif mode_arg == "overview-script":
                # [NOTE] [LLM] Drafts a tour-guide overview narration from the route (the way between stops, each stop described, {n}/{go} cues) into overview_script_draft.txt — never over overview_narration.
                result = test_overview_script(job_config_arg, use_llm=not no_llm_arg)
            elif mode_arg == "leg-scripts":
                # [NOTE] [Script] Turn-by-turn arriving scripts + opening lines for every stop, from the route alone; returned, never written.
                from services.cli.script_commands import leg_scripts
                result = leg_scripts(job_config_arg)
            elif mode_arg == "overview":
                result = test_overview_video(job_config_arg, route_dir_arg, force=force_arg)
            else:
                # A typo must not start a long overview render over the finished clip.
                raise ValueError(f"Unknown mode '{mode_arg}'. Run main.py with no arguments for the list.")

        _tracker.clear()
        if sys.stderr.isatty():
            sys.stderr.write(f"Done in {_tracker.elapsed()}\n")
            sys.stderr.flush()
        print(json.dumps(result, ensure_ascii=False, indent=2))

    except Exception as e:
        error_result = {
            "success": False,
            "error": str(e),
            "error_type": type(e).__name__,
            "traceback": traceback.format_exc(),
        }

        _tracker.clear()
        if sys.stderr.isatty():
            sys.stderr.write(f"Failed after {_tracker.elapsed()}: {e}\n")
            sys.stderr.flush()

        # [NOTE] [Core] Errors are printed as JSON to stdout (not just stderr) so the Tauri sidecar's parent process can parse the failure the same way it parses a successful result.
        print(json.dumps(error_result, ensure_ascii=False, indent=2))

        # [NOTE] [Core] Non-zero exit code signals failure to the OS/caller independent of the JSON payload above.
        sys.exit(1)
