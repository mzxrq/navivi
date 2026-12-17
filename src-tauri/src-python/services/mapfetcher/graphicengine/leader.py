# Notes: .agents/pymap/services/mapfetcher/graphicengine/leader.md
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
    leader = LeaderStyle.from_popup(popup_info)
    leader_from = known(leader.leader_from)
    if leader_from is not None:
        point_x, point_y = int(leader_from[0]), int(leader_from[1])
    else:
        point_x, point_y = (int(v) for v in Place.from_popup(popup_info).pin)
    line_color = known(leader.leader_line_color) or known(leader.border_color) or (130, 130, 130)
    line_width = int(known(leader.leader_line_width, 3))
    via = known(leader.leader_via)
    if known(leader.leader_straight):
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
