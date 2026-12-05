"""Small, dependency-free HTML components used by every screen.

Every helper returns a string and renders through ``st.markdown(..., unsafe_allow_html=True)``.
All interpolated content is HTML-escaped: payload text (including doctor free
text and IBEE knowledge strings) is data, never markup.
"""
from __future__ import annotations

import html
from typing import Any, Iterable, Sequence

import streamlit as st

from ..i18n import catalog

# --------------------------------------------------------------------- helpers
def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def render(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def _tone_class(tone: str) -> str:
    return f"tone-{tone}" if tone in {
        "ok", "pending", "warn", "danger", "info", "neutral", "muted", "violet"
    } else "tone-neutral"


# --------------------------------------------------------------------- chrome
def masthead(title: str, tagline: str, chips: Sequence[tuple[str, str]]) -> None:
    chip_html = "".join(
        f'<span class="cai-chip"><span aria-hidden="true">{esc(glyph)}</span>{esc(text)}</span>'
        for glyph, text in chips
    )
    render(
        f'<div class="cai-masthead"><h1>{esc(title)}</h1><p>{esc(tagline)}</p>'
        f'<div class="cai-chips">{chip_html}</div></div>'
    )


def banner(text: str, tone: str = "warn", glyph: str = "!", strong: str | None = None) -> None:
    cls = {
        "warn": "",
        "info": " cai-banner-info",
        "ok": " cai-banner-ok",
        "danger": " cai-banner-danger",
        "violet": " cai-banner-violet",
    }.get(tone, "")
    head = f"<strong>{esc(strong)}</strong> " if strong else ""
    render(f'<div class="cai-banner{cls}"><span aria-hidden="true">{esc(glyph)}</span> {head}{esc(text)}</div>')


def badge(label: str, tone: str = "neutral", glyph: str = "●") -> str:
    return (
        f'<span class="cai-badge {_tone_class(tone)}"><span class="dot" aria-hidden="true"></span>'
        f'<span aria-hidden="true">{esc(glyph)}</span>{esc(label)}</span>'
    )


def badge_row(items: Iterable[tuple[str, str, str]]) -> None:
    html_items = " ".join(badge(label, tone, glyph) for label, tone, glyph in items)
    render(f'<div class="cai-grid" style="display:flex;flex-wrap:wrap;gap:6px;">{html_items}</div>')


def card(title: str | None, body_markup: str, eyebrow: str | None = None, tight: bool = False) -> None:
    cls = "cai-card cai-card-tight" if tight else "cai-card"
    parts = [f'<div class="{cls}">']
    if eyebrow:
        parts.append(f'<div class="cai-eyebrow">{esc(eyebrow)}</div>')
    if title:
        parts.append(f"<h3>{esc(title)}</h3>")
    parts.append(body_markup)
    parts.append("</div>")
    render("".join(parts))


def paragraph(text: str) -> str:
    return f"<p>{esc(text)}</p>"


def kv(rows: Sequence[tuple[str, str]], mono: Sequence[str] = ()) -> str:
    """Definition list. Values that look like identifiers are marked monospace."""
    mono_set = set(mono)
    items = []
    for key, value in rows:
        cls = ' class="cai-mono"' if key in mono_set else ""
        items.append(f"<dt>{esc(key)}</dt><dd{cls}>{esc(value)}</dd>")
    return f'<dl class="cai-kv">{"".join(items)}</dl>'


def metric(label: str, value: str, hint: str | None = None) -> str:
    hint_html = f'<div class="hint">{esc(hint)}</div>' if hint else ""
    return f'<div class="cai-metric"><div class="label">{esc(label)}</div><div class="value">{esc(value)}</div>{hint_html}</div>'


def metric_row(items: Sequence[tuple[str, str, str | None]]) -> None:
    inner = "".join(metric(label, value, hint) for label, value, hint in items)
    render(f'<div class="cai-grid cai-grid-3">{inner}</div>')


def divider() -> None:
    render('<hr class="cai-divider" />')


def small(text: str) -> None:
    render(f'<div class="cai-small">{esc(text)}</div>')


def limitation_list(items: Sequence[str]) -> None:
    inner = "".join(
        f'<div class="cai-limitation"><span class="mark" aria-hidden="true">▪</span>{esc(item)}</div>'
        for item in items
    )
    render(f'<div>{inner}</div>')


def quote(text: str) -> None:
    render(f'<div class="cai-quote">{esc(text)}</div>')


def quoted_markup(text: str) -> str:
    """The quote block as a string, for composing inside a :func:`card` body."""
    return f'<div class="cai-quote">{esc(text)}</div>'


def role_pill(label: str, glyph: str, tone: str = "neutral") -> None:
    render(
        f'<span class="cai-role-pill {_tone_class(tone)}"><span aria-hidden="true">{esc(glyph)}</span>{esc(label)}</span>'
    )


def language_indicator(language: str) -> None:
    label = catalog.LANGUAGE_LABELS[language]
    direction = catalog.direction(language)
    render(
        f'<span class="cai-lang-indicator">{esc(label)} · {esc(direction.upper())} · '
        f'{esc(catalog.UI_CATALOG_VERSION)}</span>'
    )


# --------------------------------------------------------------------- charts
def score_dial(value: float, caption: str, subcaption: str) -> None:
    """A 0..1 research-scale dial. Text is always present beside the arc."""
    pct = max(0.0, min(1.0, float(value))) * 100.0
    render(
        f'<div class="cai-score-wrap">'
        f'  <div class="cai-score-dial" style="--pct: {pct:.4f}%">'
        f'    <div class="inner"><div><div class="num">{esc(f"{value:.4f}")}</div>'
        f'    <div class="cap">{esc(caption)}</div></div></div>'
        f"  </div>"
        f'  <div style="flex:1 1 240px;min-width:220px">{subcaption}</div>'
        f"</div>"
    )


def linear_scale(marker: float, left: str, right: str) -> None:
    pct = max(0.0, min(1.0, float(marker))) * 100.0
    render(
        f'<div class="cai-scale-track"><div class="cai-scale-mark" style="inset-inline-start: {pct:.4f}%"></div></div>'
        f'<div class="cai-scale-labels"><span>{esc(left)}</span><span>{esc(right)}</span></div>'
    )


#: Text glyphs for the three SHAP directions. Deliberately *not* the Unicode
#: triangles (U+25B2 / U+25BC): those characters carry an emoji presentation in
#: some browsers and render as coloured emoji, which would fight the bar colours.
SHAP_GLYPHS = {"positive": "↑", "negative": "↓", "neutral": "●"}


def shap_bars(rows: Sequence[dict[str, Any]], legend: dict[str, str]) -> None:
    """Grouped signed SHAP bars.

    ``rows`` items: ``{label, value, magnitude, direction, rank, tie_group, strength}``.
    Bar length is the payload's own ``relative_magnitude``; the sign is shown by
    colour **and** glyph **and** the legend text, so colour is never the only
    signal.
    """
    legend_html = (
        f'<div class="cai-legend">'
        f'<span><span class="sw" style="background:#0f7b75"></span>'
        f'<span aria-hidden="true">↑</span> {esc(legend["positive"])}</span>'
        f'<span><span class="sw" style="background:#a2273a"></span>'
        f'<span aria-hidden="true">↓</span> {esc(legend["negative"])}</span>'
        f'<span><span class="sw" style="background:#9aa6b6"></span>'
        f'<span aria-hidden="true">●</span> {esc(legend["zero"])}</span>'
        f"</div>"
    )
    blocks = []
    for row in rows:
        direction = row["direction"]
        magnitude = max(0.0, min(1.0, float(row["magnitude"])))
        glyph = SHAP_GLYPHS.get(direction, "•")
        if magnitude == 0.0:
            fill = ""
            axis = f'<div class="cai-shap-zero">{esc(row.get("zero_text", ""))}</div>'
        else:
            style = (
                f"inset-inline-start: 0; width: {magnitude * 100:.4f}%;"
                if direction == "positive"
                else f"inset-inline-end: 0; width: {magnitude * 100:.4f}%;"
            )
            fill = f'<div class="cai-shap-fill {esc(direction)}" style="{style}"></div>'
            axis = (
                f'<div class="cai-shap-axis">{esc(row["value_text"])} · {esc(row["scale_text"])} · '
                f'{esc(row["rank_text"])}</div>'
            )
        blocks.append(
            f'<div class="cai-shap-row">'
            f'  <div class="cai-shap-head"><span><span aria-hidden="true">{glyph}</span> {esc(row["label"])}</span>'
            f'  <span class="mag">{esc(row["magnitude_text"])}</span></div>'
            f'  <div class="cai-shap-track">{fill}</div>{axis}'
            f"</div>"
        )
    render(f'<div class="cai-card">{legend_html}{"".join(blocks)}</div>')


def report_page(lines: Sequence[str], stamp: str, footer: str) -> None:
    body = "".join(f"<div>{esc(line)}</div>" for line in lines)
    render(
        f'<div class="cai-report"><div class="stamp">{esc(stamp)}</div>{body}'
        f'<div style="margin-top:14px;color:#6a6a60;font-size:.72rem">{esc(footer)}</div></div>'
    )
