"""The walking leg's on-screen furniture (banner, cards, compass), put on the page once before recording."""

from __future__ import annotations

from typing import Any, List, NamedTuple, Optional, Tuple


from services import tuning

from .leg_hud import (
    compass_svg, _hud_css,
)


class Banner(NamedTuple):
    items: List[Tuple[str, Optional[str], bool]]  # (text, badge, is a stop-by), in walk order
    stop_items: List[int]  # which of them are stop-bys
    follows: bool  # the shown stretch can follow the walker (every stop-by has a position)


def banner_of(
    route_chain: Optional[List[str]], stopby_chain: Optional[List[List[Any]]],
    chain_badges: Optional[Tuple[Optional[str], Optional[str]]],
) -> Banner:
    # [NOTE] [HUD] One banner: numbered places and the stop-bys between them, in walk order
    # (a stop-by is [name, index of the chain place it comes before, lat, lon]). Items are
    # (text, badge, is_stopby). The banner shows one stretch at a time: from the last stop-by passed
    # (else the start) to the next one (else the end), switched in `_draw_walker_frame`.
    items: List[Tuple[str, Optional[str], bool]] = []
    badges = ([chain_badges[0]] + [None] * (len(route_chain) - 2) + [chain_badges[1]]
              if route_chain and len(route_chain) >= 2 and chain_badges else [None] * len(route_chain or []))
    for k, place in enumerate(route_chain or []):
        items += [(s[0], None, True) for s in (stopby_chain or []) if s[1] == k]
        items.append((place, badges[k], False))
    items += [(s[0], None, True) for s in (stopby_chain or []) if s[1] >= len(route_chain or [])]
    stop_items = [i for i, it in enumerate(items) if it[2]]
    # Without every stop-by's position the stretch can't follow the walker: the whole chain stays up.
    follows = all(s[2] is not None and s[3] is not None for s in (stopby_chain or []))
    return Banner(items, stop_items, follows)


async def install_overlay(
    page, banner: Banner, *, hud_labels: dict, hud_card_png, mode_hud: dict, theme: Optional[str],
    progress: Optional[Tuple[int, int]],
) -> None:
    progress_text = (
        hud_labels["stop_progress"].format(n=progress[0], total=progress[1]) if progress else None
    )
    await page.evaluate(
        """async ([css, bannerIcon, timeLabel, cardIcon, chainPlaces, chainBadges, useImgCard, compassSvg, distLabel, progressText, progressN, progressTotal, chainVia, firstStop]) => {
            const style = document.createElement('style');
            style.textContent = css;
            document.head.appendChild(style);

            const banner = document.createElement('div');
            banner.id = 'hud-banner';
            banner.innerHTML = `<span id="hud-banner-text"></span>`;
            document.body.appendChild(banner);

            if (progressText) {
                const stopcount = document.createElement('div');
                stopcount.id = 'hud-stopcount';
                const dots = Array.from({ length: progressTotal }, (_, i) =>
                    `<i class="${i < progressN ? 'on' : ''}"></i>`
                ).join('');
                stopcount.innerHTML = `<div>${progressText}</div><div class="dots">${dots}</div>`;
                document.body.appendChild(stopcount);
            }

            if (chainPlaces && chainPlaces.length) {
                const chain = document.createElement('div');
                chain.id = 'hud-chain';
                chainPlaces.forEach((p, i) => {
                    if (i > 0) {
                        const arrow = document.createElement('span');
                        arrow.className = 'arrow';
                        arrow.dataset.i = i;
                        arrow.innerHTML = '<svg viewBox="0 0 24 24" width="1em" height="1em" style="vertical-align:-0.1em"><path d="M5 12h13M13 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
                        chain.appendChild(arrow);
                    }
                    const badge = chainBadges && chainBadges[i];
                    if (badge) {
                        const circle = document.createElement('span');
                        circle.className = 'badge';
                        circle.textContent = badge;
                        circle.dataset.i = i;
                        chain.appendChild(circle);
                    }
                    const place = document.createElement('span');
                    place.className = chainVia && chainVia[i] ? 'place via' : 'place';
                    place.textContent = p;
                    place.dataset.i = i;
                    chain.appendChild(place);
                });
                document.body.appendChild(chain);
                // Shrinks (then ends in "...") to clear whichever pill it would otherwise run into --
                // the stop-count pill if there is one, else the destination banner -- refitted
                // before the next paint whenever either one changes size. Measured only after the
                // webfont is actually loaded: fit-before-ready sized this against the narrower
                // fallback font, then "Noto Sans JP" swapped in wider and overran the next pill.
                const neighbor = document.getElementById('hud-stopcount') || banner;
                const fit = () => {
                    const room = neighbor.getBoundingClientRect().left - 16 - chain.getBoundingClientRect().left;
                    chain.style.fontSize = '';
                    chain.style.maxWidth = '';
                    let size = 30;
                    while (chain.getBoundingClientRect().width > room && size > 16) {
                        size -= 1;
                        chain.style.fontSize = size + 'px';
                    }
                    if (chain.getBoundingClientRect().width > room) {
                        Object.assign(chain.style, { overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: Math.max(room, 0) + 'px' });
                    }
                };
                new ResizeObserver(fit).observe(neighbor);
                // Only items a..b show (the arrow before item a stays hidden), then the font refits.
                window.__chainWindow = (a, b) => {
                    for (const el of chain.children) {
                        const i = +el.dataset.i;
                        el.style.display = i < a || i > b || (i === a && el.className === 'arrow') ? 'none' : '';
                    }
                    fit();
                };
                if (document.fonts && document.fonts.ready) { await document.fonts.ready; }
                if (firstStop >= 0) { window.__chainWindow(0, firstStop); } else { fit(); }
            }

            if (compassSvg) {
                const compassWrap = document.createElement('div');
                compassWrap.id = 'hud-compass-wrap';
                compassWrap.insertAdjacentHTML('beforeend', compassSvg);
                const lbl = document.createElement('div');
                lbl.id = 'hud-compass-label';
                compassWrap.appendChild(lbl);
                document.body.appendChild(compassWrap);
            }
            const card = document.createElement('div');
            card.id = 'hud-card';
            card.innerHTML = `
                <div class="metric"><div class="label"><span class="icon">${cardIcon}</span> ${timeLabel}</div><div class="value" id="hud-time">--</div></div>
                <div class="divider"></div>
                <div class="metric"><div class="label">${distLabel}</div><div class="value" id="hud-dist">--</div></div>
            `;
            document.body.appendChild(card);
            if (useImgCard) {
                card.classList.add('hidden');
                const img = document.createElement('img');
                img.id = 'hud-card-img';
                document.body.appendChild(img);
            }
        }""",
        [_hud_css(theme), mode_hud["banner_icon"], mode_hud["time_label"], mode_hud["icon"],
         [p for p, _, _ in banner.items], [b for _, b, _ in banner.items],
         hud_card_png is not None,
         compass_svg(int(tuning.RESIDENTIAL_COMPASS_SIZE_PX))
         if tuning.RESIDENTIAL_SHOW_COMPASS else "",
         hud_labels["distance_label"], progress_text,
         progress[0] if progress else None, progress[1] if progress else None,
         [v for _, _, v in banner.items],
         banner.stop_items[0] if banner.stop_items and banner.follows else -1],
    )
