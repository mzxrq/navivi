"""A test project's timeline.json, made the way the pipeline makes one (docs/superpowers/plans/2026-12-09-clip-runner.md,
slice 5): the scenes' clips, then the runner. `timeline_of` takes the arguments the old `build_timeline` took, so the tests
read as they did. It only classifies each file by its name (as the scenes do) and calls the scene functions and runner."""

import json
from pathlib import Path
from typing import Optional

from services import tuning
from services.vdoprocessing.videopipeline import runner, scene_list, timeline_step


def timeline_of(
    video_paths=(), attraction_videos=(), final_videos=None, project_dir=".", timeline_path: Optional[str] = None,
    scene_order=None, scene_tag: bool = False, waypoints=None, audio_paths=None, subtitle_paths=None,
    overview_audio_path=None, overview_subtitle_path=None, attraction_audio_paths=None, attraction_subtitle_paths=None,
    leg_narration_splits=None, attraction_fade_seconds: float = 0.0, intro_text=None, outro_text=None,
    place_label_look=None, photo_credit_look=None, overview_voice_start=None, intro_audio_path=None,
    intro_subtitle_path=None, overview_audio_offset: float = 0.0,
) -> str:
    """Writes timeline.json for these files and returns its path. `final_videos` defaults to the route then the attraction
    files; the first `len(video_paths)` of it are the route's, the next `len(attraction_videos)` the attractions', the rest
    the trailing ones (intro, finale, outro), as the pipeline lists them."""
    video_paths, attraction_videos = list(video_paths), list(attraction_videos)
    final = list(final_videos) if final_videos is not None else [*video_paths, *attraction_videos]
    route = final[:len(video_paths)]
    trailing = final[len(video_paths) + len(attraction_videos):]
    intro = next((p for p in route if Path(p).name == tuning.INTRO_OUTPUT_FILENAME), None)
    narration = {
        "waypoints": waypoints, "audio_paths": audio_paths or [], "subtitle_paths": subtitle_paths or [],
        "attraction_audio_paths": attraction_audio_paths or [], "attraction_subtitle_paths": attraction_subtitle_paths or [],
        "attraction_videos": attraction_videos, "leg_narration_splits": leg_narration_splits or {},
        "dissolve_seconds": attraction_fade_seconds, "place_label_look": place_label_look,
        "photo_credit_look": photo_credit_look, "overview_audio_path": overview_audio_path,
        "overview_subtitle_path": overview_subtitle_path, "overview_audio_offset": overview_audio_offset,
        "overview_voice_start": overview_voice_start, "intro_path": intro, "intro_audio_path": intro_audio_path,
        "intro_subtitle_path": intro_subtitle_path, "intro_text": intro_text, "outro_text": outro_text,
    }
    scenes: dict[str, list] = {}
    legs = []
    special = {
        tuning.INTRO_OUTPUT_FILENAME: scene_list.INTRO, timeline_step._OVERVIEW_FILENAME: scene_list.OVERVIEW,
        tuning.FINALE_OUTPUT_FILENAME: scene_list.FINALE, tuning.OUTRO_OUTPUT_FILENAME: scene_list.OUTRO,
    }
    for path in [*route, *trailing]:
        scene = special.get(Path(path).name)
        if scene:
            scenes[scene] = timeline_step.scene_clips(scene, str(project_dir), path, narration)
        elif path in route:
            legs.append(path)
    if legs or attraction_videos:
        scenes[scene_list.LEGS] = timeline_step.legs_clips(str(project_dir), legs, narration)
    order = tuple(scene_order or (scene_list.INTRO, scene_list.OVERVIEW, scene_list.LEGS, scene_list.FINALE, scene_list.OUTRO))
    out = runner.build(scenes, order, str(project_dir), timeline_path)
    if not scene_tag:  # the old call left the scene tags out unless asked
        data = json.loads(Path(out).read_text(encoding="utf-8"))
        for track in data["video_tracks"]:
            track.pop("scene", None)
        Path(out).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
