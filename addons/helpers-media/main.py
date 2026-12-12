"""HEIC photos (pillow-heif) and PDF reading (pypdf): the packages are what `python_deps` installs.
services/imageconvert.py and services/documents.py use them when they are there and say so when they are not."""


class MediaHelpers:
    def action_status(self, payload: dict) -> dict:
        def have(name: str) -> bool:
            try:
                __import__(name)
                return True
            except ImportError:
                return False
        return {"heic": have("pillow_heif"), "pdf": have("pypdf")}
