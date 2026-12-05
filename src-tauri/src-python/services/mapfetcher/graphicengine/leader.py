"""The leader line from a card back to its pin."""

import math
from typing import Dict

import cv2
import numpy as np

from services.vdoprocessing.overview_model import LeaderStyle, Place, known

CARD_CORNER_RADIUS = 18  # the photo card's corners, in frame pixels (whatever the card's scale)


def draw_leader_line(
    working_frame: np.ndarray, popup_info: Dict, box_x: int, box_y: int, total_w: int, total_h: int,
) -> None:
    """The leader line from a "beside the pin" card back to its pin (or the line's own start point)."""
    # Anchor to the pin's actual on-screen position — when
    # waypoints cluster, pins.declutter fans the drawn
    # marker out to "pin_x"/"pin_y", separate from the
    # waypoint's true "x"/"y". Anchoring here to the raw
    # x/y points the leader line at empty space instead of
    # the pin it's meant to connect to. "leader_from"
    # overrides both: a point this ONE line should start
    # from instead of its own pin (the recap's shared
    # line for a cluster of near pins — see
    # _layout_recap_cards), without moving the pin itself.
    leader = LeaderStyle.from_popup(popup_info)
    leader_from = known(leader.leader_from)
    if leader_from is not None:
        point_x, point_y = int(leader_from[0]), int(leader_from[1])
    else:
        point_x, point_y = (int(v) for v in Place.from_popup(popup_info).pin)
    # Defaults to the card's own pin color (same as its
    # shadow tint below) rather than a flat neutral gray,
    # so the line, pin and card read as one color family;
    # a caller with several lines on screen at once (e.g.
    # the end-of-video recap) still passes its own
    # "leader_line_color" to tell cards apart.
    line_color = known(leader.leader_line_color) or known(leader.border_color) or (130, 130, 130)
    # Callers showing many lines at once (the end-of-video
    # recap) thicken theirs — a 2px hairline gets lost
    # against a busy map once there are a dozen-plus cards.
    line_width = int(known(leader.leader_line_width, 3))
    # "leader_via" (set by _layout_recap_popups for a pin
    # that's part of a tight cluster — see its own
    # _padded_boundary docstring) routes the line through
    # an extra point on the cluster's shared outer
    # boundary first: pin -> via -> card, instead of a
    # single straight pin -> card line that would cut
    # through the cluster's interior. The FINAL segment's
    # anchor is computed from the via point (whichever
    # edge of the box is nearest to where the line is
    # actually arriving FROM), not the pin, so that last
    # stretch still reads as "coming from the cluster's
    # edge", not from the pin itself.
    via = known(leader.leader_via)
    if known(leader.leader_straight):
        # The overview's cards: one straight line from the pin to the nearest point of the card, which is
        # what the layout keeps clear of every other card (RingLayout._ring_attempt).
        # On the ROUNDED card: stopping at the square corner left a gap there. Ends 2 px inside, under it.
        r = min(CARD_CORNER_RADIUS, total_w // 2, total_h // 2)
        cx = min(max(point_x, box_x + r), box_x + total_w - r)  # the nearest point of the card shrunk by r
        cy = min(max(point_y, box_y + r), box_y + total_h - r)
        away = math.hypot(point_x - cx, point_y - cy)
        reach = (r - 2) / away if away > r else 0.0
        end = (int(round(cx + (point_x - cx) * reach)), int(round(cy + (point_y - cy) * reach)))
        length = math.hypot(end[0] - point_x, end[1] - point_y)
        dash = 3 * line_width if known(leader.leader_dashed) else max(length, 1)
        for at in np.arange(0, max(length, 1), dash * 2):  # the round ends eat into the gap
            a, b = (
                (int(round(point_x + (end[0] - point_x) * s)), int(round(point_y + (end[1] - point_y) * s)))
                for s in (at / max(length, 1), min(1.0, (at + dash) / max(length, 1)))
            )
            cv2.line(working_frame, a, b, line_color, line_width, cv2.LINE_AA)
    elif via is not None:
        via_x, via_y = int(via[0]), int(via[1])
        anchor_x = min(max(via_x, box_x), box_x + total_w)
        anchor_y = min(max(via_y, box_y), box_y + total_h)
        cv2.line(
            working_frame, (point_x, point_y), (via_x, via_y),
            line_color, line_width, cv2.LINE_AA,
        )
        cv2.line(
            working_frame, (via_x, via_y), (anchor_x, anchor_y),
            line_color, line_width, cv2.LINE_AA,
        )
    else:
        # Connects the card back to the waypoint's own pin
        # — pick whichever edge (or corner) of the box is
        # actually nearest the pin, then route through one
        # elbow bend (horizontal, then vertical) rather
        # than a raw diagonal: the common editorial-map
        # leader-line convention, and it reads as drafted
        # rather than a stray line cutting across the map.
        # Skipped when the pin and card already share an
        # axis (anchor equals the pin on one coordinate) —
        # a straight segment there is just as tidy.
        anchor_x = min(max(point_x, box_x), box_x + total_w)
        anchor_y = min(max(point_y, box_y), box_y + total_h)
        if point_x != anchor_x and point_y != anchor_y:
            via_x, via_y = anchor_x, point_y
            cv2.line(
                working_frame, (point_x, point_y), (via_x, via_y),
                line_color, line_width, cv2.LINE_AA,
            )
            cv2.line(
                working_frame, (via_x, via_y), (anchor_x, anchor_y),
                line_color, line_width, cv2.LINE_AA,
            )
        else:
            cv2.line(
                working_frame, (point_x, point_y), (anchor_x, anchor_y),
                line_color, line_width, cv2.LINE_AA,
            )
    cv2.circle(
        working_frame, (point_x, point_y), 4, line_color, -1, cv2.LINE_AA
    )
