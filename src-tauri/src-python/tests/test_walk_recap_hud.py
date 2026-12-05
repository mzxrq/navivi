"""A themed walk's recap frames carry the same title and totals the walk's did."""
from types import SimpleNamespace

from services.vdoprocessing.spatial_renderer.overview import _HudWriter, WalkOverview


def test_the_recap_and_summary_hold_are_written_with_the_hud():
    written = []
    video = SimpleNamespace(write=written.append, frames_written=7)

    def recap(out, *a):
        out.write("recap")
        return 1.0

    def highlight(out, *a):
        out.write("zoom")
        return False

    animation = SimpleNamespace(_apply_hud=lambda f: f + "+hud")
    renderer = SimpleNamespace(
        _walk_themed=object(), walk_animation=animation, ending=SimpleNamespace(_render_recap_and_summary=recap))
    walk = WalkOverview(renderer)
    walk._ov_wait_for_distance = lambda out, *a: out.write("wait")
    walk._ov_fit_ending = lambda *a: SimpleNamespace(outro_hold_sec=1, zoom_follows=True, audio_seconds=0, end_pause_sec=0)
    walk._ov_hold_summary = lambda out, *a: out.write("hold")
    walk._render_sub_course_part = lambda *a: None
    walk._ov_play_ending_highlight = highlight
    walk._ov_finish_video = lambda *a: "done"
    job = SimpleNamespace(w=1, h=1, fps=1, audio_cues={}, current_bg=None, bounding_box=None, popups=[], overview_path="")
    walk._ov_write_ending(job, video, [], None, None, "card", [], None, None)
    assert written == ["wait+hud", "recap+hud", "hold+hud", "zoom"]
    assert _HudWriter(video, animation).frames_written == 7
