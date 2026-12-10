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
  .headline {{
    display: flex; flex-direction: column; gap: 10px;
  }}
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
  .right {{
    flex: 0.92; display: flex; justify-content: center; align-items: center;
  }}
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
  .screenshot-wrap img {{
    width: 100%; height: calc(100% - 44px); object-fit: cover; object-position: top center;
  }}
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


def render_slide_html(
    section: Dict[str, Any],
    idx: int,
    total: int,
    topic_title: str,
    accent_hex: str = "#38BDF8",
    is_short: bool = False,
    screenshot_data_uri: Optional[str] = None,
) -> str:
    vtype = str(section.get("visualType") or "step_card").strip().lower()
    badge = _esc(section.get("badge") or f"STEP {idx + 1}")
    headline = _esc(section.get("headline") or section.get("sectionTitle") or topic_title)
    sub = _esc(section.get("subheadline") or "")
    stat = _esc(section.get("highlightStat") or "")
    bullets: List[str] = [str(b) for b in (section.get("bullets") or []) if str(b).strip()][:5]
    code = str(section.get("codeSnippet") or "").strip()
    code_lang = str(section.get("codeLang") or "python")
    flow_nodes: List[str] = [str(n) for n in (section.get("flowNodes") or []) if str(n).strip()][:4]

    # Layout dims in CSS px (rendered at device_scale_factor=2 -> 3840x2160 for 16:9, 1080x1920 for 9:16!)
    vw, vh = (540, 960) if is_short else (1920, 1080)
    progress_pct = int(((idx + 1) / max(1, total)) * 100)
    pyg_css = _pygments_css()

    # Build primary visual body
    if vtype == "live_site_preview" and screenshot_data_uri:
        bullets_html = "".join(f"<li><span>▸</span>{_esc(b)}</li>" for b in bullets)
        body_html = f"""
        <div class="{'col-stack' if is_short else 'split-grid'}">
          <div class="glass-card info-pane">
            {f'<div class="big-stat">{stat}</div>' if stat else ''}
            <ul class="bullet-list">{bullets_html}</ul>
          </div>
          <div class="browser-frame">
            <div class="browser-top"><i></i><i></i><i></i><span>LIVE SOURCE VIEW</span></div>
            <img src="{screenshot_data_uri}" alt="live source"/>
          </div>
        </div>"""
    elif vtype == "code_terminal" or (code and not bullets):
        code_html = _highlight_code(code or "# Step-by-step setup\npip install -r requirements.txt", code_lang)
        bullets_html = "".join(f"<li><span>✓</span>{_esc(b)}</li>" for b in bullets)
        if bullets and not is_short:
            body_html = f"""
            <div class="split-grid">
              <div class="terminal-window">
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
            <div class="terminal-window full">
              <div class="browser-top"><i></i><i></i><i></i><span>{_esc(code_lang)} — implementation</span></div>
              <div class="code-body">{code_html}</div>
            </div>"""
    elif vtype == "architecture_flow" and (flow_nodes or bullets):
        nodes = flow_nodes if flow_nodes else bullets[:4]
        cards = []
        for n_idx, node_txt in enumerate(nodes):
            cards.append(
                f'<div class="flow-node"><div class="flow-num">0{n_idx + 1}</div><div class="flow-txt">{_esc(node_txt)}</div></div>'
            )
            if n_idx < len(nodes) - 1:
                cards.append('<div class="flow-arrow">' + ("↓" if is_short else "→") + "</div>")
        body_html = f"""
        <div class="flow-wrap {'vertical' if is_short else 'horizontal'}">
          {''.join(cards)}
        </div>
        {f'<div class="metric-banner">{stat}</div>' if stat else ''}
        """
    elif vtype == "hero_hook" or vtype == "cta_outro":
        bullets_html = "".join(f"<div class='pill-item'>{_esc(b)}</div>" for b in bullets[:3])
        body_html = f"""
        <div class="hero-box">
          {f'<div class="hero-stat">{stat}</div>' if stat else ''}
          <div class="hero-pills">{bullets_html}</div>
        </div>"""
    else:
        bullets_html = "".join(
            f"<div class='step-row'><div class='step-badge'>{i + 1}</div><div class='step-text'>{_esc(b)}</div></div>"
            for i, b in enumerate(bullets)
        )
        body_html = f"""
        <div class="steps-grid">
          {f'<div class="metric-banner">{stat}</div>' if stat else ''}
          {bullets_html}
        </div>"""

    # Responsive sizing: clean CSS pixels at 1920x1080 (scaled 2x to 4K!) vs 540x960 (scaled 2x to 1080x1920!)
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
        pad = "64px 96px 190px 96px"
        h1_size = "68px"
        sub_size = "32px"
        chip_size = "22px"
        bullet_size = "32px"
        code_size = "25px"
        flow_size = "30px"
        stat_size = "64px"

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
    background: #070B14; color: #F8FAFC;
    position: relative;
  }}
  .ambient {{
    position: absolute; inset: 0;
    background:
      radial-gradient(circle at 15% 18%, {accent_hex}29 0%, transparent 45%),
      radial-gradient(circle at 86% 80%, #8B5CF629 0%, transparent 48%),
      linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px);
    background-size: 100% 100%, 100% 100%, 56px 56px, 56px 56px;
  }}
  .stage {{
    position: relative; z-index: 2;
    width: 100%; height: 100%;
    padding: {pad};
    display: flex; flex-direction: column; justify-content: flex-start; gap: {'18px' if is_short else '32px'};
  }}
  .topbar {{
    display: flex; align-items: center; justify-content: space-between; gap: 16px;
  }}
  .badge {{
    padding: {'6px 14px' if is_short else '10px 24px'};
    border-radius: 999px;
    background: {accent_hex}22; border: 1.5px solid {accent_hex};
    color: {accent_hex}; font-weight: 800; font-size: {chip_size}; letter-spacing: 1.4px;
    text-transform: uppercase;
  }}
  .chapter-meta {{
    color: #94A3B8; font-weight: 700; font-size: {chip_size};
  }}
  .head {{ display: flex; flex-direction: column; gap: {'8px' if is_short else '14px'}; }}
  h1 {{
    font-size: {h1_size}; font-weight: 900; line-height: 1.1; letter-spacing: -1px;
    color: #FFFFFF;
  }}
  .subhead {{ font-size: {sub_size}; color: #CBD5E1; font-weight: 500; line-height: 1.35; }}
  .content {{ flex: 1; display: flex; flex-direction: column; justify-content: center; min-height: 0; }}
  .split-grid {{ display: grid; grid-template-columns: 1.08fr 0.92fr; gap: 36px; height: 100%; align-items: stretch; }}
  .col-stack {{ display: flex; flex-direction: column; gap: 16px; height: 100%; }}
  .glass-card {{
    background: rgba(15, 23, 42, 0.86);
    border: 1.5px solid rgba(148, 163, 184, 0.22);
    border-radius: {'18px' if is_short else '28px'};
    padding: {'18px' if is_short else '40px'};
    box-shadow: 0 24px 60px rgba(0,0,0,0.45);
    display: flex; flex-direction: column; justify-content: center; gap: 22px;
  }}
  .big-stat {{
    font-size: {stat_size}; font-weight: 900; color: {accent_hex};
    line-height: 1.05; letter-spacing: -1px;
  }}
  .bullet-list {{ list-style: none; display: flex; flex-direction: column; gap: {'12px' if is_short else '24px'}; }}
  .bullet-list li {{
    font-size: {bullet_size}; line-height: 1.35; font-weight: 600; color: #E2E8F0;
    display: flex; align-items: flex-start; gap: 14px;
  }}
  .bullet-list li span {{ color: {accent_hex}; font-weight: 900; }}
  .browser-frame, .terminal-window {{
    background: #0B1120; border: 2px solid {accent_hex}66;
    border-radius: {'16px' if is_short else '24px'}; overflow: hidden;
    box-shadow: 0 25px 65px rgba(0,0,0,0.6);
    display: flex; flex-direction: column;
  }}
  .terminal-window.full {{ width: 100%; }}
  .browser-top {{
    height: {'32px' if is_short else '52px'}; background: #1E293B;
    padding: 0 {'12px' if is_short else '22px'}; display: flex; align-items: center; gap: 10px;
    border-bottom: 1px solid rgba(255,255,255,0.08);
  }}
  .browser-top i {{ width: {'9px' if is_short else '14px'}; height: {'9px' if is_short else '14px'}; border-radius: 50%; background: #EF4444; display: inline-block; }}
  .browser-top i:nth-child(2) {{ background: #F59E0B; }}
  .browser-top i:nth-child(3) {{ background: #22C55E; }}
  .browser-top span {{ margin-left: 10px; color: #94A3B8; font-family: monospace; font-size: {'12px' if is_short else '20px'}; }}
  .browser-frame img {{ width: 100%; flex: 1; object-fit: cover; object-position: top center; }}
  .code-body {{ padding: {'16px' if is_short else '36px'}; overflow: hidden; }}
  .codehilite {{ background: transparent !important; }}
  .codehilite pre {{
    font-family: 'Consolas', 'DejaVu Sans Mono', monospace;
    font-size: {code_size}; line-height: 1.5; white-space: pre-wrap; word-break: break-word;
  }}
  .flow-wrap {{ display: flex; align-items: center; justify-content: center; gap: {'10px' if is_short else '22px'}; }}
  .flow-wrap.vertical {{ flex-direction: column; align-items: stretch; }}
  .flow-node {{
    flex: 1; background: rgba(15, 23, 42, 0.92);
    border: 2px solid {accent_hex}88; border-radius: {'14px' if is_short else '24px'};
    padding: {'14px 16px' if is_short else '36px 28px'};
    display: flex; flex-direction: {'row' if is_short else 'column'}; align-items: center; gap: 14px; text-align: {'left' if is_short else 'center'};
    box-shadow: 0 12px 35px rgba(0,0,0,0.4);
  }}
  .flow-num {{
    width: {'34px' if is_short else '62px'}; height: {'34px' if is_short else '62px'};
    border-radius: 50%; background: {accent_hex}; color: #050811;
    font-weight: 900; font-size: {'16px' if is_short else '28px'};
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  }}
  .flow-txt {{ font-size: {flow_size}; font-weight: 700; color: #F1F5F9; line-height: 1.3; }}
  .flow-arrow {{ font-size: {'24px' if is_short else '48px'}; font-weight: 900; color: {accent_hex}; text-align: center; }}
  .steps-grid {{ display: flex; flex-direction: column; gap: {'12px' if is_short else '22px'}; }}
  .step-row {{
    background: rgba(15, 23, 42, 0.88);
    border: 1.5px solid rgba(148, 163, 184, 0.22);
    border-left: 6px solid {accent_hex};
    border-radius: {'14px' if is_short else '20px'};
    padding: {'14px 16px' if is_short else '26px 34px'};
    display: flex; align-items: center; gap: {'14px' if is_short else '26px'};
  }}
  .step-badge {{
    width: {'32px' if is_short else '54px'}; height: {'32px' if is_short else '54px'};
    border-radius: 12px; background: {accent_hex}25; border: 1.5px solid {accent_hex};
    color: {accent_hex}; font-weight: 900; font-size: {'16px' if is_short else '26px'};
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  }}
  .step-text {{ font-size: {bullet_size}; font-weight: 600; color: #E2E8F0; line-height: 1.3; }}
  .metric-banner {{
    align-self: flex-start; margin-top: {'14px' if is_short else '24px'};
    padding: {'8px 14px' if is_short else '14px 28px'}; border-radius: 14px;
    background: #FACC1520; border: 1.5px solid #FACC15; color: #FACC15;
    font-weight: 800; font-size: {'16px' if is_short else '28px'};
  }}
  .hero-box {{ display: flex; flex-direction: column; align-items: flex-start; gap: {'16px' if is_short else '34px'}; }}
  .hero-stat {{
    font-size: {'42px' if is_short else '96px'}; font-weight: 950; color: {accent_hex};
    text-shadow: 0 0 40px {accent_hex}55; line-height: 1.05;
  }}
  .hero-pills {{ display: flex; flex-wrap: wrap; gap: {'10px' if is_short else '20px'}; }}
  .pill-item {{
    padding: {'10px 16px' if is_short else '18px 32px'};
    background: rgba(30, 41, 59, 0.9); border: 1.5px solid {accent_hex}55;
    border-radius: 16px; font-size: {'16px' if is_short else '30px'}; font-weight: 700; color: #F1F5F9;
  }}
  .progress-track {{
    position: absolute; bottom: 0; left: 0; right: 0;
    height: {'6px' if is_short else '10px'}; background: rgba(255,255,255,0.08); z-index: 5;
  }}
  .progress-fill {{ height: 100%; width: {progress_pct}%; background: {accent_hex}; }}
</style>
</head>
<body>
  <div class="ambient"></div>
  <div class="stage">
    <div class="topbar">
      <div class="badge">{badge}</div>
      <div class="chapter-meta">{idx + 1} / {total}</div>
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
