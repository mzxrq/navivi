"""Distances as the summary cards write them."""



def _fmt_distance(km: float) -> str:
    """A distance for a card: metres under a kilometre, else kilometres."""
    return f"{km * 1000:.0f} m" if km < 1 else f"{km:.1f} km"
