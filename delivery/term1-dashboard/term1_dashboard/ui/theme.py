"""Design tokens, direction handling and the shared CSS for the dashboard.

The look is deliberately calm and clinical-research rather than "app-like":
deep navy chrome, a paper-white content surface, one teal accent for the
research path and a muted amber for anything demonstration-only. Colour is
never the only carrier of meaning -- every badge also has a text label and a
glyph, and every status has a text value next to the dot.
"""
from __future__ import annotations

from typing import Final

from ..i18n import catalog

COLORS: Final[dict[str, str]] = {
    "ink": "#0f1b2d",
    "ink_soft": "#33415c",
    "muted": "#5c6b84",
    "line": "#d7dee9",
    "line_soft": "#e8edf4",
    "paper": "#ffffff",
    "paper_tint": "#f6f8fb",
    "navy": "#0d2137",
    "navy_soft": "#16324f",
    "teal": "#0f7b75",
    "teal_soft": "#e3f2f0",
    "teal_line": "#9fd0cb",
    "amber": "#8a5a00",
    "amber_soft": "#fdf3dc",
    "amber_line": "#eccd93",
    "red": "#a2273a",
    "red_soft": "#fbe7ea",
    "red_line": "#f0b8c0",
    "blue": "#1d4f91",
    "blue_soft": "#e8eef8",
    "green": "#1d6b3f",
    "green_soft": "#e6f2ea",
    "violet": "#4b3f8f",
    "violet_soft": "#ecebf7",
}

FONTS: Final[str] = (
    "'Segoe UI', 'Noto Sans', 'Noto Naskh Arabic', 'Noto Sans Arabic', "
    "'Cairo', 'Tahoma', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"
)

STATUS_TONES: Final[dict[str, str]] = {
    "DRAFT": "neutral",
    "INPUT_VALIDATED": "info",
    "INFERENCE_RUNNING": "info",
    "PENDING_REVIEW": "pending",
    "INFERENCE_SUCCEEDED": "pending",
    "INFERENCE_UNAVAILABLE": "muted",
    "INFERENCE_ABSTAINED": "warn",
    "INFERENCE_ERROR": "danger",
    "NOT_REVIEWED": "pending",
    "ACCEPTED": "ok",
    "REJECTED": "danger",
    "REASSESSMENT_REQUESTED": "warn",
    "CERTIFIED": "ok",
    "WITHHELD_QUALITY_NOT_MET": "warn",
}


def tone_for_status(status: str) -> str:
    return STATUS_TONES.get(status, "neutral")


def css(language: str) -> str:
    """Return the ``<style>`` block for the selected direction."""
    rtl = catalog.direction(language) == "rtl"
    align = "right" if rtl else "left"
    text_dir = "rtl" if rtl else "ltr"
    # Logical properties are used wherever possible, so the same rules serve
    # both directions; the few explicit ones are flipped here.
    return f"""
<style>
  :root {{
    --cai-ink: {COLORS['ink']};
    --cai-ink-soft: {COLORS['ink_soft']};
    --cai-muted: {COLORS['muted']};
    --cai-line: {COLORS['line']};
    --cai-line-soft: {COLORS['line_soft']};
    --cai-paper: {COLORS['paper']};
    --cai-tint: {COLORS['paper_tint']};
    --cai-navy: {COLORS['navy']};
    --cai-teal: {COLORS['teal']};
    --cai-teal-soft: {COLORS['teal_soft']};
    --cai-amber: {COLORS['amber']};
    --cai-amber-soft: {COLORS['amber_soft']};
    --cai-red: {COLORS['red']};
    --cai-red-soft: {COLORS['red_soft']};
    --cai-blue: {COLORS['blue']};
    --cai-blue-soft: {COLORS['blue_soft']};
    --cai-green: {COLORS['green']};
    --cai-green-soft: {COLORS['green_soft']};
    --cai-violet: {COLORS['violet']};
    --cai-violet-soft: {COLORS['violet_soft']};
  }}

  html, body, [class*="css"], .stApp {{
    font-family: {FONTS};
    color: var(--cai-ink);
  }}
  .stApp {{ background: var(--cai-tint); }}
  .block-container {{ padding-top: 1.1rem; padding-bottom: 3rem; max-width: 1180px; }}
  .cai-dir {{ direction: {text_dir}; text-align: {align}; unicode-bidi: isolate; }}
  /* A Latin identifier inside Arabic prose must not be reordered by bidi. */
  code, kbd, samp {{ direction: ltr; unicode-bidi: isolate; display: inline-block; }}

  /* ---------- chrome ---------- */
  .cai-masthead {{
    background: linear-gradient(100deg, var(--cai-navy) 0%, #17395c 62%, #1d4a6b 100%);
    color: #ffffff; border-radius: 16px; padding: 20px 24px; margin-bottom: 14px;
    box-shadow: 0 8px 24px rgba(13, 33, 55, .18);
  }}
  .cai-masthead h1 {{ font-size: 1.32rem; margin: 0 0 4px 0; letter-spacing: .2px; font-weight: 650; color: #fff; }}
  .cai-masthead p {{ margin: 0; color: #c8d7e6; font-size: .92rem; }}
  .cai-masthead .cai-chips {{ margin-top: 12px; display: flex; flex-wrap: wrap; gap: 6px; }}

  .cai-chip {{
    display: inline-flex; align-items: center; gap: 6px; border-radius: 999px;
    padding: 3px 10px; font-size: .74rem; font-weight: 600; letter-spacing: .3px;
    border: 1px solid rgba(255,255,255,.28); background: rgba(255,255,255,.10); color: #eaf2f8;
  }}
  .cai-chip-dark {{ border-color: var(--cai-line); background: var(--cai-paper); color: var(--cai-ink-soft); }}

  .cai-banner {{
    border-radius: 12px; padding: 12px 16px; margin: 0 0 14px 0; font-size: .88rem;
    border-inline-start: 4px solid var(--cai-amber); background: var(--cai-amber-soft); color: #4a3400;
  }}
  .cai-banner-info {{ border-inline-start-color: var(--cai-blue); background: var(--cai-blue-soft); color: #12325c; }}
  .cai-banner-ok {{ border-inline-start-color: var(--cai-green); background: var(--cai-green-soft); color: #14452a; }}
  .cai-banner-danger {{ border-inline-start-color: var(--cai-red); background: var(--cai-red-soft); color: #5c1421; }}
  .cai-banner-violet {{ border-inline-start-color: var(--cai-violet); background: var(--cai-violet-soft); color: #2c2358; }}
  .cai-banner strong {{ font-weight: 700; }}

  /* ---------- cards ---------- */
  .cai-card {{
    background: var(--cai-paper); border: 1px solid var(--cai-line); border-radius: 14px;
    padding: 16px 18px; margin-bottom: 12px; box-shadow: 0 1px 2px rgba(15,27,45,.04);
  }}
  .cai-card-tight {{ padding: 12px 14px; }}
  .cai-card h3, .cai-card h4 {{ margin: 0 0 6px 0; color: var(--cai-ink); }}
  .cai-card h3 {{ font-size: 1.02rem; font-weight: 650; }}
  .cai-card h4 {{ font-size: .92rem; font-weight: 640; color: var(--cai-ink-soft); }}
  .cai-card p {{ margin: 0 0 6px 0; font-size: .9rem; color: var(--cai-ink-soft); line-height: 1.55; }}
  .cai-card p:last-child {{ margin-bottom: 0; }}
  .cai-eyebrow {{
    font-size: .7rem; letter-spacing: .10em; text-transform: uppercase;
    color: var(--cai-muted); font-weight: 700; margin-bottom: 6px;
  }}

  .cai-grid {{ display: grid; gap: 12px; }}
  .cai-grid-2 {{ grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }}
  .cai-grid-3 {{ grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); }}
  .cai-grid-4 {{ grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); }}

  /* ---------- metrics ---------- */
  .cai-metric {{
    background: var(--cai-paper); border: 1px solid var(--cai-line); border-radius: 12px;
    padding: 12px 14px;
  }}
  .cai-metric .label {{ font-size: .74rem; color: var(--cai-muted); font-weight: 600; letter-spacing: .02em; }}
  .cai-metric .value {{ font-size: 1.32rem; font-weight: 680; color: var(--cai-ink); line-height: 1.25; margin-top: 2px; }}
  .cai-metric .hint {{ font-size: .74rem; color: var(--cai-muted); margin-top: 2px; }}

  /* ---------- badges ---------- */
  .cai-badge {{
    display: inline-flex; align-items: center; gap: 6px; border-radius: 8px;
    padding: 3px 9px; font-size: .76rem; font-weight: 650; border: 1px solid transparent;
    white-space: nowrap;
  }}
  .cai-badge .dot {{ width: 7px; height: 7px; border-radius: 50%; background: currentColor; opacity: .85; }}
  .tone-ok {{ background: var(--cai-green-soft); color: var(--cai-green); border-color: #b9dcc6; }}
  .tone-pending {{ background: var(--cai-blue-soft); color: var(--cai-blue); border-color: #bccfe8; }}
  .tone-warn {{ background: var(--cai-amber-soft); color: var(--cai-amber); border-color: #ecd09a; }}
  .tone-danger {{ background: var(--cai-red-soft); color: var(--cai-red); border-color: #f0bcc4; }}
  .tone-info {{ background: var(--cai-blue-soft); color: var(--cai-blue); border-color: #bccfe8; }}
  .tone-neutral {{ background: #eef1f6; color: var(--cai-ink-soft); border-color: #d6dce6; }}
  .tone-muted {{ background: #eef1f6; color: var(--cai-muted); border-color: #d6dce6; }}
  .tone-violet {{ background: var(--cai-violet-soft); color: var(--cai-violet); border-color: #c9c4ea; }}

  /* ---------- key/value rows ---------- */
  .cai-kv {{ display: grid; grid-template-columns: minmax(min-content, max-content) 1fr; gap: 4px 18px; font-size: .87rem; align-items: baseline; }}
  /* Long identifiers must not break mid-token in the key column. */
  /* Keys keep their own line width: a long token is never broken mid-word. */
  .cai-kv dt {{ color: var(--cai-muted); font-weight: 600; margin: 0; white-space: nowrap; }}
  .cai-kv dd {{ margin: 0; color: var(--cai-ink); word-break: break-word; }}
  .cai-mono {{
    font-family: 'Cascadia Mono', 'Consolas', 'SFMono-Regular', ui-monospace, monospace;
    font-size: .8rem; direction: ltr; unicode-bidi: isolate; display: inline-block;
    color: var(--cai-ink-soft);
  }}
  .cai-rtl-num {{ direction: ltr; unicode-bidi: isolate; display: inline-block; }}

  /* ---------- SHAP ---------- */
  .cai-shap-row {{ margin: 0 0 10px 0; }}
  .cai-shap-head {{ display: flex; justify-content: space-between; gap: 10px; font-size: .85rem; color: var(--cai-ink); margin-bottom: 4px; }}
  .cai-shap-head .mag {{ color: var(--cai-muted); font-variant-numeric: tabular-nums; }}
  .cai-shap-track {{
    position: relative; height: 18px; background: var(--cai-line-soft); border-radius: 6px; overflow: hidden;
    border: 1px solid var(--cai-line);
  }}
  .cai-shap-fill {{ position: absolute; inset-block: 0; border-radius: 5px; }}
  .cai-shap-fill.positive {{ background: var(--cai-teal); }}
  .cai-shap-fill.negative {{ background: var(--cai-red); }}
  .cai-shap-fill.neutral {{ background: #9aa6b6; }}
  .cai-shap-axis {{ font-size: .72rem; color: var(--cai-muted); margin-top: 3px; }}
  .cai-shap-zero {{ font-size: .76rem; color: var(--cai-muted); font-style: italic; }}
  .cai-legend {{ display: flex; flex-wrap: wrap; gap: 14px; font-size: .78rem; color: var(--cai-ink-soft); margin: 6px 0 2px 0; }}
  .cai-legend span.sw {{ display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-inline-end: 5px; vertical-align: -1px; }}

  /* ---------- score ---------- */
  .cai-score-wrap {{ display: flex; align-items: center; gap: 18px; flex-wrap: wrap; }}
  .cai-score-dial {{
    width: 132px; height: 132px; border-radius: 50%; display: grid; place-items: center;
    background: conic-gradient(var(--cai-teal) 0 var(--pct), var(--cai-line-soft) var(--pct) 100%);
    border: 1px solid var(--cai-line);
  }}
  .cai-score-dial .inner {{
    width: 104px; height: 104px; border-radius: 50%; background: var(--cai-paper);
    display: grid; place-items: center; text-align: center;
  }}
  .cai-score-dial .num {{ font-size: 1.16rem; font-weight: 700; font-variant-numeric: tabular-nums; direction: ltr; }}
  .cai-score-dial .cap {{ font-size: .64rem; color: var(--cai-muted); letter-spacing: .06em; }}
  .cai-scale-track {{ position: relative; height: 10px; border-radius: 6px; background: var(--cai-line-soft); border: 1px solid var(--cai-line); margin: 12px 0 4px 0; }}
  .cai-scale-mark {{ position: absolute; top: -4px; width: 3px; height: 18px; background: var(--cai-teal); border-radius: 2px; }}
  .cai-scale-labels {{ display: flex; justify-content: space-between; font-size: .72rem; color: var(--cai-muted); direction: ltr; }}

  /* ---------- misc ---------- */
  .cai-divider {{ height: 1px; background: var(--cai-line-soft); margin: 14px 0; border: 0; }}
  .cai-small {{ font-size: .78rem; color: var(--cai-muted); }}
  .cai-limitation {{ font-size: .82rem; color: var(--cai-ink-soft); padding: 6px 0 6px 0; border-bottom: 1px dashed var(--cai-line); }}
  .cai-limitation:last-child {{ border-bottom: 0; }}
  .cai-limitation .mark {{ color: var(--cai-red); font-weight: 700; margin-inline-end: 6px; }}
  .cai-quote {{
    background: var(--cai-tint); border: 1px dashed var(--cai-line); border-radius: 10px;
    padding: 10px 12px; font-size: .82rem; color: var(--cai-ink-soft); white-space: pre-wrap;
  }}
  .cai-report {{
    background: #fbfbf8; background-image: repeating-linear-gradient(180deg, transparent 0 27px, #e6e6dd 27px 28px);
    border: 1px solid #dedcd2; border-radius: 10px; padding: 18px 20px 26px 20px;
    font-family: 'Cascadia Mono', 'Consolas', ui-monospace, monospace; font-size: .78rem;
    color: #2a2a24; line-height: 28px; direction: ltr; text-align: left;
  }}
  .cai-report .stamp {{
    display: inline-block; transform: rotate(-6deg); border: 2px solid #a2273a; color: #a2273a;
    padding: 1px 8px; border-radius: 4px; font-weight: 700; font-size: .72rem; letter-spacing: .08em;
  }}
  .cai-role-pill {{
    display: inline-flex; align-items: center; gap: 7px; border-radius: 999px; padding: 4px 12px;
    font-size: .78rem; font-weight: 650; border: 1px solid var(--cai-line); background: var(--cai-paper);
  }}

  /* ---------- streamlit widgets ---------- */
  [data-testid="stSidebar"] {{ background: #ffffff; border-inline-end: 1px solid var(--cai-line); }}
  [data-testid="stSidebar"] .stRadio label {{ font-size: .9rem; }}
  .stButton > button {{
    border-radius: 9px; border: 1px solid var(--cai-line); font-weight: 620; padding: .38rem .9rem;
  }}
  .stButton > button[kind="primary"] {{
    background: var(--cai-navy); border-color: var(--cai-navy); color: #fff;
  }}
  .stButton > button[kind="primary"]:hover {{ background: #14375a; border-color: #14375a; }}
  [data-testid="stExpander"] details {{
    border: 1px solid var(--cai-line); border-radius: 12px; background: var(--cai-paper);
  }}
  [data-testid="stExpander"] summary {{ font-weight: 620; font-size: .9rem; }}
  [data-testid="stMetricValue"] {{ font-size: 1.3rem; }}
  .cai-lang-indicator {{
    font-size: .76rem; color: var(--cai-muted); background: var(--cai-paper);
    border: 1px solid var(--cai-line); border-radius: 8px; padding: 4px 9px; display: inline-block;
  }}
</style>
"""
