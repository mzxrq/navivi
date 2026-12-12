"""The Japanese reading pack: its packages (fugashi + UniDic) are what `python_deps` installs. services/localization/japanese_words.py
imports fugashi when it is there and falls back to pykakasi when it is not, so the core needs no call into this class."""


class JapanesePack:
    def action_status(self, payload: dict) -> dict:
        try:
            import fugashi
            return {"ready": fugashi.Tagger() is not None}
        except Exception:  # not installed, or its dictionary is missing
            return {"ready": False}
