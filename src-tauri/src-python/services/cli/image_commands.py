# Notes: .agents/pymap/services/cli/image_commands.md

from typing import Any, Callable, Dict

from services.imageconvert import HeifUnavailable, convert_images, photos_to_clips

IMAGE_ACTIONS = ("convert_images",)


def convert(payload: Dict[str, Any]) -> Dict[str, Any]:
    if payload.get("clip_seconds"):
        return {"success": True, **photos_to_clips(payload["paths"], payload["out_dir"], float(payload["clip_seconds"]))}
    return {"success": True, **convert_images(payload["paths"], payload["out_dir"])}


_HANDLERS: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {"convert_images": convert}


def run_image_action(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return _HANDLERS[action](payload or {})
    except KeyError as exc:
        return {"success": False, "error": f"Missing field: {exc.args[0]}"}
    except HeifUnavailable as exc:
        return {"success": False, "error": str(exc), "missing_package": "pillow-heif"}
    except Exception as exc:
        return {"success": False, "error": f"{type(exc).__name__}: {exc}"}
