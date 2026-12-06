"""Add the chat assistant to the real WeMentors website file.

    python scripts/embed_chatbot.py ~/Downloads/wementors.html ~/Downloads/WM/wementors-with-chatbot.html

Only adds: a style block before </head>, the chat markup, and one script before
</body>. Not one existing line of the website is edited (the script checks this
and refuses to write the file otherwise). Run it again on a newer copy of the
site to get a new combined file.

The chat code comes from index.html, the test copy of the site, so the widget is
written once. The combined file talks to https://wementors.vercel.app unless
the page sets window.CHATBOT_API_URL first.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "index.html"
DEFAULT_API = "https://wementors.vercel.app"


def between(text: str, start: str, end: str, include_end: bool = True) -> str:
    i = text.index(start)
    j = text.index(end, i + len(start))
    return text[i : j + (len(end) if include_end else 0)]


def build_parts(src: str):
    style = between(src, '<style id="chatbot-styles">', "</style>")
    # The avatar beside each bot message is a CSS background pointing at a logo file that
    # only exists next to index.html. The logo script below supplies the website's own.
    style = style.replace('url("wm_brand_logo.png")', "none")
    markup = between(src, "<!-- WeMentors chatbot: added", "<script>", include_end=False).rstrip() + "\n"
    # index.html serves its own logo file; on another host that path would be a 404.
    # The logo script below fills in the website's own logo.
    markup = markup.replace('href="wm_brand_logo.png"', 'href=""')
    js_start = src.index("/* ---------------- WeMentors chatbot ---------------- */")
    js_end = src.rindex("})();") + len("})();")
    js = src[js_start:js_end]
    old_base = re.search(r"const API_BASE = .*;\n", js)
    if not old_base:
        sys.exit("Could not find the API_BASE line in index.html")
    js = js.replace(
        old_base.group(0),
        f"const API_BASE = (window.CHATBOT_API_URL || '{DEFAULT_API}').replace(/\\/+$/, '');\n",
    )
    logo = (
        "/* The chat uses the website's own logo. */\n"
        "(function () {\n"
        "  var uri = (typeof LOGO_DATA_URI !== 'undefined') ? LOGO_DATA_URI\n"
        "    : (document.querySelector('.brand-logo-img') || {}).src;\n"
        "  if (!uri) return;\n"
        "  var css = document.createElement('style');\n"
        "  css.textContent = '.chatbot-assistant::before,.chatbot-typing::before{background-image:url(\"' + uri + '\")}';\n"
        "  document.head.appendChild(css);\n"
        "  document.querySelectorAll('.chatbot-logo-img-el').forEach(function (el) {\n"
        "    el.setAttribute('href', uri);\n"
        "    el.setAttributeNS('http://www.w3.org/1999/xlink', 'xlink:href', uri);\n"
        "  });\n"
        "})();\n"
    )
    return style, markup, logo + "\n" + js


def embed(site: str, src: str) -> str:
    if "chatbotPanel" in site:
        sys.exit("This file already contains the chat assistant.")
    style, markup, js = build_parts(src)
    head_end = site.index("</head>")
    body_end = site.rindex("</body>")
    preconnect = f'<link rel="preconnect" href="{DEFAULT_API}" crossorigin>\n'
    block = (
        "\n<!-- ===== WeMentors Assistant (chat) =====  Added to the site; no other part of the page is changed. -->\n"
        + markup
        + "<script>\n"
        + js
        + "\n</script>\n"
    )
    return site[:head_end] + preconnect + style + "\n" + site[head_end:body_end] + block + site[body_end:]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("site", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    site = args.site.read_text(encoding="utf-8")
    result = embed(site, SOURCE.read_text(encoding="utf-8"))
    # Removing the three insertions must give back the original file exactly.
    style, _, _ = build_parts(SOURCE.read_text(encoding="utf-8"))
    restored = result.replace(f'<link rel="preconnect" href="{DEFAULT_API}" crossorigin>\n' + style + "\n", "", 1)
    cut = restored.index("\n<!-- ===== WeMentors Assistant (chat) =====")
    restored = restored[:cut] + "</body>" + restored[restored.rindex("</body>") + len("</body>") :]
    if restored != site:
        sys.exit("Safety check failed: the website text would have changed. Nothing written.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(result, encoding="utf-8")
    print(f"Wrote {args.out} ({len(result):,} bytes; website unchanged, {len(result) - len(site):,} bytes added)")


if __name__ == "__main__":
    main()
