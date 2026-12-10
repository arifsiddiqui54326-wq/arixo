import html
from typing import Any, Dict, List, Optional
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name, TextLexer


def _pygments_css() -> str:
    fmt = HtmlFormatter(style="monokai")
    return fmt.get_style_defs(".codehilite")


def _highlight_code(code: str, lang: str = "bash") -> str:
    try:
        lexer = get_lexer_by_name((lang or "bash").strip().lower(), stripall=True)
    except Exception:
        lexer = TextLexer(stripall=True)
    fmt = HtmlFormatter(style="monokai", cssclass="codehilite", linenos=False)
    return highlight(code or "", lexer, fmt)


def _esc(val: Any) -> str:
    return html.escape(str(val or ""))


def render_thumbnail_html(
    thumb_spec: Dict[str, Any],
    topic_title: str,
    screenshot_data_uri: Optional[str] = None,
) -> str:
    accent = _esc(thumb_spec.get("accentHex") or "#00E5FF")
    hook = _esc(thumb_spec.get("hookHeadline") or "AI AGENTS HACKED?").upper()
    badge = _esc(thumb_spec.get("topicChip") or "AI TUTORIAL 2026").upper()
    sub = _esc(thumb_spec.get("subBadge") or "STEP-BY-STEP 4K GUIDE")
    code_preview = _esc(
        thumb_spec.get("codePreview")
        or "$ pyrit --red-team\n[WARN] Prompt Injection\n[FIX] Guardrails Active"
    )

    words = hook.split()
    if len(words) >= 3:
        split_at = max(1, len(words) // 2)
        line1 = " ".join(words[:split_at])
        line2 = " ".join(words[split_at:])
    else:
        line1 = hook
        line2 = ""

    if screenshot_data_uri:
        right_panel = f"""
        <div class="preview-card screenshot-wrap">
          <div class="win-dots"><span></span><span></span><span></span><small>LIVE DEMO</small></div>
          <img src="{screenshot_data_uri}" alt="preview" />
          <div class="alert-tag">4K DEMO INSIDE</div>
        </div>
        """
    else:
        right_panel = f"""
        <div class="preview-card code-wrap">
          <div class="win-dots"><span></span><span></span><span></span><small>terminal — zsh</small></div>
          <pre>{code_preview}</pre>
          <div class="alert-tag">FULL SETUP</div>
        </div>
        """

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1280px; height: 720px; overflow: hidden;
    font-family: 'Segoe UI', 'Inter', 'DejaVu Sans', system-ui, sans-serif;
    background: #060913;
    color: #F8FAFC;
    position: relative;
  }}
  .bg-grid {{
    position: absolute; inset: 0;
    background-image:
      radial-gradient(circle at 20% 25%, {accent}33 0%, transparent 48%),
      radial-gradient(circle at 82% 72%, #FF2E6333 0%, transparent 50%),
      linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px);
    background-size: 100% 100%, 100% 100%, 44px 44px, 44px 44px;
  }}
  .container {{
    position: relative; z-index: 2;
    width: 100%; height: 100%;
    padding: 52px 58px;
    display: flex; align-items: center; justify-content: space-between; gap: 38px;
  }}
  .left {{
    flex: 1.15;
    display: flex; flex-direction: column; justify-content: center; gap: 24px;
  }}
  .chip {{
    display: inline-flex; align-items: center; gap: 10px;
    align-self: flex-start;
    padding: 10px 22px; border-radius: 999px;
    background: #FF2E63; color: #FFFFFF;
    font-weight: 900; font-size: 23px; letter-spacing: 1.5px;
    box-shadow: 0 8px 30px rgba(255,46,99,0.5);
  }}
  .headline {{ display: flex; flex-direction: column; gap: 10px; }}
  .line1 {{
    font-size: 92px; font-weight: 950; line-height: 0.98;
    letter-spacing: -2px; color: #FFFFFF;
    text-shadow: 0 8px 32px rgba(0,0,0,0.85);
  }}
  .line2 {{
    display: inline-block; align-self: flex-start;
    font-size: 86px; font-weight: 950; line-height: 1.02;
    letter-spacing: -2px;
    background: #FACC15; color: #090D16;
    padding: 8px 22px; border-radius: 16px;
    box-shadow: 0 12px 35px rgba(250,204,21,0.45);
    transform: rotate(-1deg);
  }}
  .sub {{
    font-size: 28px; font-weight: 700; color: {accent};
    letter-spacing: 1px; margin-top: 6px;
    display: flex; align-items: center; gap: 12px;
  }}
  .right {{ flex: 0.92; display: flex; justify-content: center; align-items: center; }}
  .preview-card {{
    width: 100%; height: 470px;
    background: #0F172A;
    border: 3px solid {accent};
    border-radius: 24px;
    box-shadow: 0 24px 70px rgba(0,0,0,0.75), 0 0 40px {accent}44;
    overflow: hidden; position: relative;
    transform: rotate(1.5deg);
    display: flex; flex-direction: column;
  }}
  .win-dots {{
    height: 44px; background: #1E293B; padding: 0 18px;
    display: flex; align-items: center; gap: 10px;
    border-bottom: 1px solid rgba(255,255,255,0.08);
  }}
  .win-dots span {{ width: 13px; height: 13px; border-radius: 50%; background: #EF4444; display: inline-block; }}
  .win-dots span:nth-child(2) {{ background: #F59E0B; }}
  .win-dots span:nth-child(3) {{ background: #22C55E; }}
  .win-dots small {{ margin-left: auto; color: #94A3B8; font-size: 16px; font-weight: 700; font-family: monospace; }}
  .screenshot-wrap img {{ width: 100%; height: calc(100% - 44px); object-fit: cover; object-position: top center; }}
  .code-wrap pre {{
    padding: 28px; font-family: 'Consolas', 'DejaVu Sans Mono', monospace;
    font-size: 26px; line-height: 1.55; color: #E2E8F0; white-space: pre-wrap;
  }}
  .alert-tag {{
    position: absolute; bottom: 18px; right: 18px;
    background: #22C55E; color: #052E16;
    font-weight: 900; font-size: 20px; padding: 8px 18px; border-radius: 12px;
    box-shadow: 0 6px 20px rgba(34,197,94,0.45);
  }}
</style>
</head>
<body>
  <div class="bg-grid"></div>
  <div class="container">
    <div class="left">
      <div class="chip">⚡ {badge}</div>
      <div class="headline">
        <div class="line1">{line1}</div>
        {f'<div class="line2">{line2}</div>' if line2 else ''}
      </div>
      <div class="sub">▶ {sub}</div>
    </div>
    <div class="right">{right_panel}</div>
  </div>
</body>
</html>"""


def _card_state_class(item_idx: int, total_items: int, beat_idx: int) -> str:
    if total_items <= 1:
        return "active-focus"
    active_slot = min(total_items - 1, round((beat_idx / 2.0) * (total_items - 1)))
    if item_idx == active_slot:
        return "active-focus"
    if item_idx < active_slot:
        return "completed-item"
    return "upcoming-item"


def _build_spotlight_panel(
    stat: str,
    code: str,
    code_lang: str,
    bullets: List[str],
    screenshot_data_uri: Optional[str],
    beat_idx: int,
    headline: str,
    topic_title: str,
) -> str:
    """Right-hand visual spotlight so 16:9 4K slides are balanced and dynamic on every beat."""
    if screenshot_data_uri and beat_idx >= 0:
        scroll_offset = f"-{beat_idx * 8}%"
        return f"""
        <div class="browser-frame {'active-focus' if beat_idx == 1 else ''}">
          <div class="browser-top"><i></i><i></i><i></i><span>LIVE REFERENCE • 4K VIEW</span></div>
          <div class="browser-viewport">
            <img src="{screenshot_data_uri}" style="transform: translateY({scroll_offset}) scale({1.0 + beat_idx * 0.03:.2f});" alt="live source"/>
          </div>
        </div>"""
    if code:
        code_html = _highlight_code(code, code_lang)
        return f"""
        <div class="terminal-window {'active-focus' if beat_idx == 1 else ''}">
          <div class="browser-top"><i></i><i></i><i></i><span>{_esc(code_lang)} — live config</span></div>
          <div class="code-body">{code_html}</div>
        </div>"""

    # Animated Insight / Signal Card when neither screenshot nor terminal code is specified
    highlight_txt = _esc(stat or (bullets[min(beat_idx, len(bullets) - 1)] if bullets else headline))
    steps_mini = "".join(
        f"<div class='mini-signal {_card_state_class(i, max(1, len(bullets)), beat_idx)}'>"
        f"<span class='dot'></span><span>{_esc(b)}</span></div>"
        for i, b in enumerate(bullets[:3])
    )
    return f"""
    <div class="spotlight-card {'active-focus' if beat_idx >= 1 else ''}">
      <div class="spot-header"><span>⚡ KEY IMPACT</span><small>BEAT 0{beat_idx + 1}/03</small></div>
      <div class="spot-metric">{highlight_txt}</div>
      <div class="spot-signals">{steps_mini or f"<div class='mini-signal active-focus'><span class='dot'></span><span>{_esc(topic_title)}</span></div>"}</div>
    </div>"""


def render_slide_html(
    section: Dict[str, Any],
    idx: int,
    total: int,
    topic_title: str,
    accent_hex: str = "#38BDF8",
    is_short: bool = False,
    screenshot_data_uri: Optional[str] = None,
    beat_idx: int = 0,
) -> str:
    beat_idx = max(0, min(2, int(beat_idx)))
    vtype = str(section.get("visualType") or "step_card").strip().lower()
    badge = _esc(section.get("badge") or f"STEP {idx + 1}")
    headline = _esc(section.get("headline") or section.get("sectionTitle") or topic_title)
    sub = _esc(section.get("subheadline") or "")
    stat = _esc(section.get("highlightStat") or "")
    bullets: List[str] = [str(b) for b in (section.get("bullets") or []) if str(b).strip()][:5]
    code = str(section.get("codeSnippet") or "").strip()
    code_lang = str(section.get("codeLang") or "python")
    flow_nodes: List[str] = [str(n) for n in (section.get("flowNodes") or []) if str(n).strip()][:4]

    vw, vh = (540, 960) if is_short else (1920, 1080)
    base_pct = idx / max(1, total)
    beat_pct = ((beat_idx + 1) / 3.0) / max(1, total)
    progress_pct = min(100, int((base_pct + beat_pct) * 100))
    pyg_css = _pygments_css()

    if vtype == "live_site_preview" and screenshot_data_uri:
        bullets_html = "".join(
            f"<li class='{_card_state_class(i, len(bullets), beat_idx)}'><span>▸</span>{_esc(b)}</li>"
            for i, b in enumerate(bullets)
        )
        scroll_offset = f"-{beat_idx * 9}%"
        body_html = f"""
        <div class="{'col-stack' if is_short else 'split-grid'}">
          <div class="glass-card info-pane">
            {f'<div class="big-stat">{stat}</div>' if stat else ''}
            <ul class="bullet-list">{bullets_html}</ul>
          </div>
          <div class="browser-frame active-focus">
            <div class="browser-top"><i></i><i></i><i></i><span>LIVE SOURCE VIEW</span></div>
            <div class="browser-viewport">
              <img src="{screenshot_data_uri}" style="transform: translateY({scroll_offset}) scale({1.0 + beat_idx * 0.03:.2f});" alt="live source"/>
            </div>
          </div>
        </div>"""
    elif vtype == "code_terminal" or (code and not bullets):
        code_html = _highlight_code(code or "# Step-by-step setup\npip install -r requirements.txt", code_lang)
        bullets_html = "".join(
            f"<li class='{_card_state_class(i, len(bullets), beat_idx)}'><span>✓</span>{_esc(b)}</li>"
            for i, b in enumerate(bullets)
        )
        if bullets and not is_short:
            body_html = f"""
            <div class="split-grid">
              <div class="terminal-window {'active-focus' if beat_idx >= 1 else ''}">
                <div class="browser-top"><i></i><i></i><i></i><span>{_esc(code_lang)} — studio</span></div>
                <div class="code-body">{code_html}</div>
              </div>
              <div class="glass-card info-pane">
                {f'<div class="big-stat">{stat}</div>' if stat else ''}
                <ul class="bullet-list">{bullets_html}</ul>
              </div>
            </div>"""
        else:
            body_html = f"""
            <div class="terminal-window full active-focus">
              <div class="browser-top"><i></i><i></i><i></i><span>{_esc(code_lang)} — implementation</span></div>
              <div class="code-body">{code_html}</div>
            </div>"""
    elif vtype == "architecture_flow" and (flow_nodes or bullets):
        nodes = flow_nodes if flow_nodes else bullets[:4]
        cards = []
        for n_idx, node_txt in enumerate(nodes):
            st_cls = _card_state_class(n_idx, len(nodes), beat_idx)
            cards.append(
                f'<div class="flow-node {st_cls}"><div class="flow-num">0{n_idx + 1}</div><div class="flow-txt">{_esc(node_txt)}</div></div>'
            )
            if n_idx < len(nodes) - 1:
                cards.append('<div class="flow-arrow">' + ("↓" if is_short else "→") + "</div>")
        body_html = f"""
        <div class="flow-wrap {'vertical' if is_short else 'horizontal'}">
          {''.join(cards)}
        </div>
        {f'<div class="metric-banner {"active-focus" if beat_idx == 2 else ""}">⚡ {stat}</div>' if stat else ''}
        """
    elif vtype in ("hero_hook", "cta_outro"):
        bullets_html = "".join(
            f"<div class='pill-item {_card_state_class(i, len(bullets[:3]), beat_idx)}'>{_esc(b)}</div>"
            for i, b in enumerate(bullets[:3])
        )
        left_col = f"""
        <div class="hero-box">
          {f'<div class="hero-stat">{stat}</div>' if stat else ''}
          <div class="hero-pills">{bullets_html}</div>
        </div>"""
        if is_short:
            body_html = left_col
        else:
            spot = _build_spotlight_panel(
                stat=stat, code=code, code_lang=code_lang, bullets=bullets,
                screenshot_data_uri=screenshot_data_uri if vtype == "hero_hook" else None,
                beat_idx=beat_idx, headline=headline, topic_title=topic_title,
            )
            body_html = f'<div class="split-grid">{left_col}{spot}</div>'
    else:
        rows_html = "".join(
            f"<div class='step-row {_card_state_class(i, len(bullets), beat_idx)}'>"
            f"<div class='step-badge'>{'✓' if _card_state_class(i, len(bullets), beat_idx) == 'completed-item' else (i + 1)}</div>"
            f"<div class='step-text'>{_esc(b)}</div></div>"
            for i, b in enumerate(bullets)
        )
        left_steps = f"<div class='steps-grid'>{rows_html}</div>"
        if is_short:
            body_html = f"""
            <div class="steps-grid">
              {f'<div class="metric-banner">{stat}</div>' if stat else ''}
              {rows_html}
            </div>"""
        else:
            spot = _build_spotlight_panel(
                stat=stat, code=code, code_lang=code_lang, bullets=bullets,
                screenshot_data_uri=None, beat_idx=beat_idx,
                headline=headline, topic_title=topic_title,
            )
            body_html = f'<div class="split-grid">{left_steps}{spot}</div>'

    if is_short:
        pad = "34px 28px 180px 28px"
        h1_size = "34px"
        sub_size = "18px"
        chip_size = "13px"
        bullet_size = "19px"
        code_size = "17px"
        flow_size = "18px"
        stat_size = "34px"
    else:
        pad = "58px 88px 190px 88px"
        h1_size = "64px"
        sub_size = "30px"
        chip_size = "22px"
        bullet_size = "30px"
        code_size = "24px"
        flow_size = "29px"
        stat_size = "60px"

    beat_dots = "".join(
        f"<i class='{'on' if b <= beat_idx else ''}'></i>" for b in range(3)
    )
    glow_x = 18 + beat_idx * 28

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  {pyg_css}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {vw}px; height: {vh}px; overflow: hidden;
    font-family: 'Segoe UI', 'Inter', 'DejaVu Sans', system-ui, sans-serif;
    background: #060A14; color: #F8FAFC;
    position: relative;
  }}
  .ambient {{
    position: absolute; inset: 0;
    background:
      radial-gradient(circle at {glow_x}% 22%, {accent_hex}33 0%, transparent 46%),
      radial-gradient(circle at 86% 78%, #8B5CF630 0%, transparent 50%),
      linear-gradient(rgba(255,255,255,0.03) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255,255,255,0.03) 1px, transparent 1px);
    background-size: 100% 100%, 100% 100%, 54px 54px, 54px 54px;
  }}
  .stage {{
    position: relative; z-index: 2;
    width: 100%; height: 100%;
    padding: {pad};
    display: flex; flex-direction: column; justify-content: flex-start; gap: {'18px' if is_short else '28px'};
  }}
  .topbar {{ display: flex; align-items: center; justify-content: space-between; gap: 16px; }}
  .badge {{
    padding: {'6px 14px' if is_short else '10px 24px'};
    border-radius: 999px;
    background: {accent_hex}24; border: 1.5px solid {accent_hex};
    color: {accent_hex}; font-weight: 800; font-size: {chip_size}; letter-spacing: 1.4px;
    text-transform: uppercase;
    box-shadow: 0 0 24px {accent_hex}30;
  }}
  .chapter-meta {{ display: flex; align-items: center; gap: 14px; color: #94A3B8; font-weight: 700; font-size: {chip_size}; }}
  .beat-dots {{ display: flex; gap: 6px; }}
  .beat-dots i {{ display: inline-block; width: {'14px' if is_short else '22px'}; height: {'5px' if is_short else '7px'}; border-radius: 999px; background: rgba(148,163,184,0.28); }}
  .beat-dots i.on {{ background: {accent_hex}; box-shadow: 0 0 10px {accent_hex}; }}
  .head {{ display: flex; flex-direction: column; gap: {'8px' if is_short else '12px'}; }}
  h1 {{ font-size: {h1_size}; font-weight: 900; line-height: 1.1; letter-spacing: -1px; color: #FFFFFF; }}
  .subhead {{ font-size: {sub_size}; color: #CBD5E1; font-weight: 500; line-height: 1.32; }}
  .content {{ flex: 1; display: flex; flex-direction: column; justify-content: center; min-height: 0; }}
  .split-grid {{ display: grid; grid-template-columns: 1.05fr 0.95fr; gap: 38px; height: 100%; align-items: center; }}
  .col-stack {{ display: flex; flex-direction: column; gap: 16px; height: 100%; }}
  .glass-card {{
    background: rgba(15, 23, 42, 0.88);
    border: 1.5px solid rgba(148, 163, 184, 0.25);
    border-radius: {'18px' if is_short else '28px'};
    padding: {'18px' if is_short else '38px'};
    box-shadow: 0 24px 60px rgba(0,0,0,0.45);
    display: flex; flex-direction: column; justify-content: center; gap: 22px;
  }}
  .big-stat {{ font-size: {stat_size}; font-weight: 900; color: {accent_hex}; line-height: 1.05; letter-spacing: -1px; }}
  .bullet-list {{ list-style: none; display: flex; flex-direction: column; gap: {'12px' if is_short else '20px'}; }}
  .bullet-list li {{
    font-size: {bullet_size}; line-height: 1.35; font-weight: 600; color: #CBD5E1;
    display: flex; align-items: flex-start; gap: 14px;
    padding: {'6px 10px' if is_short else '12px 18px'}; border-radius: 14px;
    transition: all 0.2s;
  }}
  .bullet-list li span {{ color: {accent_hex}; font-weight: 900; }}
  .bullet-list li.active-focus {{
    background: {accent_hex}20; border: 1.5px solid {accent_hex}; color: #FFFFFF;
    box-shadow: 0 0 28px {accent_hex}33;
  }}
  .bullet-list li.upcoming-item {{ opacity: 0.62; }}
  .browser-frame, .terminal-window, .spotlight-card {{
    background: #0B1120; border: 2px solid {accent_hex}66;
    border-radius: {'16px' if is_short else '26px'}; overflow: hidden;
    box-shadow: 0 25px 65px rgba(0,0,0,0.65);
    display: flex; flex-direction: column; height: {'auto' if is_short else '100%'}; max-height: 540px;
  }}
  .spotlight-card {{
    padding: 36px; justify-content: space-between; gap: 22px;
    background: linear-gradient(155deg, rgba(15,23,42,0.95), rgba(11,17,32,0.95));
  }}
  .spot-header {{ display: flex; justify-content: space-between; align-items: center; color: {accent_hex}; font-weight: 800; font-size: 20px; letter-spacing: 1px; }}
  .spot-header small {{ color: #64748B; font-family: monospace; }}
  .spot-metric {{ font-size: 46px; font-weight: 900; color: #FFFFFF; line-height: 1.15; text-shadow: 0 0 30px {accent_hex}33; }}
  .spot-signals {{ display: flex; flex-direction: column; gap: 14px; }}
  .mini-signal {{
    display: flex; align-items: center; gap: 14px; padding: 14px 18px;
    border-radius: 14px; background: rgba(30,41,59,0.55); font-size: 22px; font-weight: 600; color: #94A3B8;
  }}
  .mini-signal .dot {{ width: 12px; height: 12px; border-radius: 50%; background: #475569; flex-shrink: 0; }}
  .mini-signal.active-focus {{ background: {accent_hex}22; border: 1.5px solid {accent_hex}; color: #FFFFFF; }}
  .mini-signal.active-focus .dot {{ background: {accent_hex}; box-shadow: 0 0 12px {accent_hex}; }}
  .mini-signal.completed-item {{ color: #CBD5E1; }}
  .mini-signal.completed-item .dot {{ background: #22C55E; }}
  .active-focus {{ border-color: {accent_hex} !important; box-shadow: 0 0 36px {accent_hex}44 !important; }}
  .terminal-window.full {{ width: 100%; max-height: none; }}
  .browser-top {{
    height: {'32px' if is_short else '50px'}; background: #1E293B;
    padding: 0 {'12px' if is_short else '22px'}; display: flex; align-items: center; gap: 10px;
    border-bottom: 1px solid rgba(255,255,255,0.08); flex-shrink: 0;
  }}
  .browser-top i {{ width: {'9px' if is_short else '14px'}; height: {'9px' if is_short else '14px'}; border-radius: 50%; background: #EF4444; display: inline-block; }}
  .browser-top i:nth-child(2) {{ background: #F59E0B; }}
  .browser-top i:nth-child(3) {{ background: #22C55E; }}
  .browser-top span {{ margin-left: 10px; color: #94A3B8; font-family: monospace; font-size: {'12px' if is_short else '20px'}; }}
  .browser-viewport {{ flex: 1; overflow: hidden; position: relative; }}
  .browser-viewport img {{ width: 100%; height: 100%; object-fit: cover; object-position: top center; transform-origin: center top; }}
  .code-body {{ padding: {'16px' if is_short else '32px'}; overflow: hidden; }}
  .codehilite {{ background: transparent !important; }}
  .codehilite pre {{
    font-family: 'Consolas', 'DejaVu Sans Mono', monospace;
    font-size: {code_size}; line-height: 1.5; white-space: pre-wrap; word-break: break-word;
  }}
  .flow-wrap {{ display: flex; align-items: center; justify-content: center; gap: {'10px' if is_short else '22px'}; }}
  .flow-wrap.vertical {{ flex-direction: column; align-items: stretch; }}
  .flow-node {{
    flex: 1; background: rgba(15, 23, 42, 0.92);
    border: 2px solid rgba(148,163,184,0.28); border-radius: {'14px' if is_short else '24px'};
    padding: {'14px 16px' if is_short else '38px 26px'};
    display: flex; flex-direction: {'row' if is_short else 'column'}; align-items: center; gap: 16px; text-align: {'left' if is_short else 'center'};
    box-shadow: 0 12px 35px rgba(0,0,0,0.4);
  }}
  .flow-node.upcoming-item {{ opacity: 0.62; }}
  .flow-node.completed-item {{ border-color: #22C55E88; }}
  .flow-num {{
    width: {'34px' if is_short else '64px'}; height: {'34px' if is_short else '64px'};
    border-radius: 50%; background: {accent_hex}; color: #050811;
    font-weight: 900; font-size: {'16px' if is_short else '28px'};
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  }}
  .flow-txt {{ font-size: {flow_size}; font-weight: 700; color: #F1F5F9; line-height: 1.3; }}
  .flow-arrow {{ font-size: {'24px' if is_short else '48px'}; font-weight: 900; color: {accent_hex}; text-align: center; }}
  .steps-grid {{ display: flex; flex-direction: column; gap: {'12px' if is_short else '20px'}; }}
  .step-row {{
    background: rgba(15, 23, 42, 0.88);
    border: 1.5px solid rgba(148, 163, 184, 0.22);
    border-left: 6px solid rgba(148, 163, 184, 0.35);
    border-radius: {'14px' if is_short else '20px'};
    padding: {'14px 16px' if is_short else '24px 30px'};
    display: flex; align-items: center; gap: {'14px' if is_short else '24px'};
  }}
  .step-row.active-focus {{
    background: rgba(15, 23, 42, 0.98);
    border-left: 8px solid {accent_hex};
  }}
  .step-row.upcoming-item {{ opacity: 0.58; }}
  .step-badge {{
    width: {'32px' if is_short else '52px'}; height: {'32px' if is_short else '52px'};
    border-radius: 12px; background: {accent_hex}25; border: 1.5px solid {accent_hex};
    color: {accent_hex}; font-weight: 900; font-size: {'16px' if is_short else '24px'};
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  }}
  .step-text {{ font-size: {bullet_size}; font-weight: 600; color: #E2E8F0; line-height: 1.3; }}
  .metric-banner {{
    align-self: flex-start; margin-top: {'14px' if is_short else '24px'};
    padding: {'8px 14px' if is_short else '14px 28px'}; border-radius: 14px;
    background: #FACC1520; border: 1.5px solid #FACC15; color: #FACC15;
    font-weight: 800; font-size: {'16px' if is_short else '28px'};
  }}
  .hero-box {{ display: flex; flex-direction: column; align-items: flex-start; gap: {'16px' if is_short else '30px'}; }}
  .hero-stat {{
    font-size: {'42px' if is_short else '88px'}; font-weight: 950; color: {accent_hex};
    text-shadow: 0 0 40px {accent_hex}55; line-height: 1.05;
  }}
  .hero-pills {{ display: flex; flex-direction: column; width: 100%; gap: {'10px' if is_short else '16px'}; }}
  .pill-item {{
    padding: {'10px 16px' if is_short else '18px 28px'};
    background: rgba(30, 41, 59, 0.85); border: 1.5px solid rgba(148,163,184,0.28);
    border-radius: 16px; font-size: {'16px' if is_short else '28px'}; font-weight: 700; color: #CBD5E1;
  }}
  .pill-item.active-focus {{ background: {accent_hex}22; color: #FFFFFF; }}
  .pill-item.upcoming-item {{ opacity: 0.65; }}
  .progress-track {{
    position: absolute; bottom: 0; left: 0; right: 0;
    height: {'6px' if is_short else '10px'}; background: rgba(255,255,255,0.08); z-index: 5;
  }}
  .progress-fill {{ height: 100%; width: {progress_pct}%; background: {accent_hex}; box-shadow: 0 0 18px {accent_hex}; }}
</style>
</head>
<body>
  <div class="ambient"></div>
  <div class="stage">
    <div class="topbar">
      <div class="badge">{badge}</div>
      <div class="chapter-meta"><div class="beat-dots">{beat_dots}</div><span>{idx + 1} / {total}</span></div>
    </div>
    <div class="head">
      <h1>{headline}</h1>
      {f'<p class="subhead">{sub}</p>' if sub else ''}
    </div>
    <div class="content">{body_html}</div>
  </div>
  <div class="progress-track"><div class="progress-fill"></div></div>
</body>
</html>"""
