def smoothstep(t: float) -> float:
    """0..1 with a gentle start and end (clamped)."""
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)
