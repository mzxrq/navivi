from services.vdoprocessing.vdoexporter import VideoExporter


def test_a_missing_music_file_is_reported_as_a_warning_line(tmp_path, capsys):
    VideoExporter._finish_timeline_output(
        "ffmpeg", {"music": {"path": "missing.mp3"}}, str(tmp_path / "out.mp4"), tmp_path)

    assert 'NAVIVI_WARNING {"code": "music", "detail": "missing.mp3"}\n' in capsys.readouterr().err
