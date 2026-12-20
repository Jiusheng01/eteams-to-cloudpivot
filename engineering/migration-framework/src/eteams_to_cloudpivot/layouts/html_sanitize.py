"""Safe, deterministic rich-text handling for eteams Paragraph content.

The eteams ``Paragraph`` component carries an HTML fragment (``content``) plus
an alert style (``alert-success`` / ``alert-info`` / ``alert-warning`` /
``alert-danger`` / ``alert-e-default``).  CloudPivot's native ``202``
Description control stores an HTML document list; the source fragment must be
reduced to a safe allow-list before it is placed in that payload.

This module uses only :mod:`html.parser` from the standard library:

* allowed tags are re-serialised from a parsed tree (never copied verbatim);
* ``script`` / ``style`` / ``iframe`` / form controls etc. are dropped with
  their content; other unknown tags are unwrapped (their text is preserved);
* only a small allow-list of CSS declarations survives, validated by regex;
* all ``on*`` attributes, ``class`` / ``id`` and unsafe URLs are removed;
* ``<a href>`` is kept only for http(s)/mailto and gains ``target=_blank`` and
  ``rel="noopener noreferrer"``.

Business text is preserved: text inside script/style and other explicitly
dropped elements is not business text, everything else is kept and escaped.
"""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Any

# ---------------------------------------------------------------------------
# Allow-lists
# ---------------------------------------------------------------------------
ALLOWED_TAGS = frozenset(
    {
        "p", "br", "strong", "b", "em", "i", "u", "s", "span", "div",
        "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6",
        "blockquote", "pre", "code", "sub", "sup", "hr",
        "table", "thead", "tbody", "tfoot", "tr", "th", "td", "a",
    }
)
BLOCK_TAGS = frozenset(
    {
        "p", "div", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6",
        "blockquote", "pre", "table", "thead", "tbody", "tfoot", "tr", "hr",
    }
)
VOID_TAGS = frozenset({"br", "hr"})
#: Elements dropped together with everything inside them.  ``script`` and
#: ``style`` contents are code/CSS, not business text.
DROP_CONTENT_TAGS = frozenset(
    {
        "script", "style", "noscript", "template", "iframe", "object", "embed",
        "applet", "svg", "math", "form", "input", "button", "select",
        "textarea", "option", "optgroup", "head", "title", "link", "meta",
        "base", "canvas", "audio", "video", "source", "track", "frame",
        "frameset", "noframes", "marquee", "bgsound", "keygen",
    }
)
TRANSPARENT_TAGS = frozenset({"html", "body"})

_COLOR = r"(?:#[0-9a-fA-F]{3,8}|rgba?\([0-9.,\s%]+\)|hsla?\([0-9.,\s%deg]+\)|[a-zA-Z]{3,20})"
_LENGTH = r"-?\d{1,4}(?:\.\d+)?(?:px|pt|em|rem|%)"
_LENGTH4 = _LENGTH + r"(?:\s+" + _LENGTH + r"){0,3}"

#: property -> fullmatch regex.  Values are validated against these patterns
#: *and* screened for dangerous tokens before they are kept.
STYLE_PATTERNS: dict[str, re.Pattern[str]] = {
    p: re.compile(rx, re.IGNORECASE)
    for p, rx in {
        "text-align": r"(?:left|center|right|justify|start|end)",
        "font-size": r"\d{1,3}(?:\.\d+)?(?:px|pt|em|rem|%)",
        "font-weight": r"(?:normal|bold|bolder|lighter|[1-9]00)",
        "font-style": r"(?:normal|italic|oblique)",
        "text-decoration": r"(?:none|underline|line-through|overline)(?:\s+(?:underline|line-through|overline))*",
        "color": _COLOR,
        "background-color": _COLOR,
        "line-height": r"\d{1,3}(?:\.\d+)?(?:px|em|rem|%)?",
        "letter-spacing": r"-?\d{1,2}(?:\.\d+)?(?:px|em|rem)",
        "text-indent": r"-?\d{1,3}(?:\.\d+)?(?:px|em|rem|%)",
        "vertical-align": r"(?:top|middle|bottom|baseline|sub|super|text-top|text-bottom|-?\d{1,3}(?:\.\d+)?(?:px|em|%))",
        "width": r"\d{1,4}(?:\.\d+)?(?:px|%|em|rem)",
        "max-width": r"\d{1,4}(?:\.\d+)?(?:px|%|em|rem)",
        "border-collapse": r"(?:collapse|separate)",
        "border": r"\d{1,2}px\s+(?:solid|dashed|dotted)\s+" + _COLOR,
        "border-top": r"\d{1,2}px\s+(?:solid|dashed|dotted)\s+" + _COLOR,
        "border-right": r"\d{1,2}px\s+(?:solid|dashed|dotted)\s+" + _COLOR,
        "border-bottom": r"\d{1,2}px\s+(?:solid|dashed|dotted)\s+" + _COLOR,
        "border-left": r"\d{1,2}px\s+(?:solid|dashed|dotted)\s+" + _COLOR,
        "margin": _LENGTH4,
        "margin-top": _LENGTH,
        "margin-right": _LENGTH,
        "margin-bottom": _LENGTH,
        "margin-left": _LENGTH,
        "padding": _LENGTH4,
        "padding-top": _LENGTH,
        "padding-right": _LENGTH,
        "padding-bottom": _LENGTH,
        "padding-left": _LENGTH,
    }.items()
}
_DANGEROUS_STYLE_TOKENS = (
    "url(", "expression", "javascript", "vbscript", "@import", "behavior",
    "-moz-binding", "\\", "/*", "<", ">", "{", "}",
)
_SAFE_URL_SCHEMES = ("http://", "https://", "mailto:")


def _clean_style(value: str) -> tuple[str, list[str]]:
    """Return ``(safe_style_text, removed_declaration_names)``."""
    kept: list[str] = []
    removed: list[str] = []
    for declaration in str(value).split(";"):
        declaration = declaration.strip()
        if not declaration:
            continue
        if ":" not in declaration:
            removed.append(declaration[:40])
            continue
        prop, raw_val = declaration.split(":", 1)
        prop = prop.strip().lower()
        val = raw_val.strip()
        pattern = STYLE_PATTERNS.get(prop)
        if pattern is None or not val:
            removed.append(prop or declaration[:40])
            continue
        lowered = val.lower()
        if any(token in lowered for token in _DANGEROUS_STYLE_TOKENS):
            removed.append(prop)
            continue
        if not pattern.fullmatch(val):
            removed.append(prop)
            continue
        kept.append(f"{prop}:{val}")
    return ";".join(kept), removed


def _safe_href(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    v = value.strip()
    if not v or any(ch in v for ch in "\r\n\t\x00"):
        return None
    if not v.lower().startswith(_SAFE_URL_SCHEMES):
        return None
    return v


class _TreeBuilder(HTMLParser):
    """Parse an HTML fragment into a small tree of allowed elements/text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root: dict[str, Any] = {"tag": None, "attrs": [], "children": []}
        self._stack: list[dict[str, Any]] = [self.root]
        self._drop_stack: list[str] = []
        self.stats: dict[str, Any] = {
            "removedTags": [],
            "droppedTags": [],
            "removedAttributes": [],
            "removedStyleDeclarations": [],
            "droppedElements": 0,
            "removedUrls": 0,
            "commentsRemoved": 0,
        }

    # -- helpers ---------------------------------------------------------
    def _current_children(self) -> list[Any]:
        return self._stack[-1]["children"]

    def _append(self, value: Any) -> None:
        kids = self._current_children()
        if isinstance(value, str) and kids and isinstance(kids[-1], str):
            kids[-1] += value
        else:
            kids.append(value)

    def _report_unique(self, key: str, value: str) -> None:
        bucket = self.stats[key]
        if value not in bucket:
            bucket.append(value)

    def _emit_element(self, tag: str, attrs: list[tuple[str, str | None]], *, selfclosing: bool) -> None:
        if tag in TRANSPARENT_TAGS:
            return
        if tag not in ALLOWED_TAGS:
            self._report_unique("removedTags", tag)
            return

        out_attrs: list[tuple[str, str]] = []
        href: str | None = None
        for raw_name, raw_value in attrs:
            name = (raw_name or "").strip().lower()
            if not name:
                continue
            value = "" if raw_value is None else str(raw_value)
            if name == "href" and tag == "a":
                href = _safe_href(value)
                continue
            if name.startswith("on"):
                self._report_unique("removedAttributes", name)
                continue
            if name == "style":
                cleaned, removed = _clean_style(value)
                for item in removed:
                    self._report_unique("removedStyleDeclarations", item)
                if cleaned:
                    out_attrs.append(("style", cleaned))
                continue
            if name in ("colspan", "rowspan") and tag in ("td", "th"):
                if re.fullmatch(r"[1-9]\d?", value.strip()):
                    out_attrs.append((name, value.strip()))
                else:
                    self._report_unique("removedAttributes", name)
                continue
            self._report_unique("removedAttributes", name)

        if tag == "a":
            if href is None:
                # Unsafe / missing link: unwrap, keep the text.
                if attrs:
                    self._report_unique("removedAttributes", "href")
                    self.stats["removedUrls"] += 1
                return
            out_attrs = [("href", href), ("target", "_blank"), ("rel", "noopener noreferrer")]

        node: dict[str, Any] = {"tag": tag, "attrs": out_attrs, "children": []}
        self._append(node)
        if not selfclosing and tag not in VOID_TAGS:
            self._stack.append(node)

    # -- HTMLParser callbacks -------------------------------------------
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = (tag or "").lower()
        if self._drop_stack:
            if tag not in VOID_TAGS:
                self._drop_stack.append(tag)
            return
        if tag in DROP_CONTENT_TAGS:
            self.stats["droppedElements"] += 1
            self._report_unique("droppedTags", tag)
            if tag not in VOID_TAGS:
                self._drop_stack.append(tag)
            return
        self._emit_element(tag, attrs, selfclosing=False)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = (tag or "").lower()
        if self._drop_stack:
            return
        if tag in DROP_CONTENT_TAGS:
            self.stats["droppedElements"] += 1
            self._report_unique("droppedTags", tag)
            return
        self._emit_element(tag, attrs, selfclosing=True)

    def handle_endtag(self, tag: str) -> None:
        tag = (tag or "").lower()
        if self._drop_stack:
            if tag in self._drop_stack:
                while self._drop_stack:
                    popped = self._drop_stack.pop()
                    if popped == tag:
                        break
            return
        if tag in TRANSPARENT_TAGS or tag in VOID_TAGS or tag not in ALLOWED_TAGS:
            return
        for idx in range(len(self._stack) - 1, 0, -1):
            if self._stack[idx]["tag"] == tag:
                del self._stack[idx:]
                return
        # Stray closing tag: ignored.

    def handle_data(self, data: str) -> None:
        if self._drop_stack or not data:
            return
        self._append(data)

    def handle_comment(self, data: str) -> None:
        self.stats["commentsRemoved"] += 1

    def handle_decl(self, decl: str) -> None:
        self.stats["commentsRemoved"] += 1

    def handle_pi(self, data: str) -> None:
        self.stats["commentsRemoved"] += 1

    def unknown_decl(self, data: str) -> None:
        self.stats["commentsRemoved"] += 1


def _serialize(node: dict[str, Any]) -> str:
    out: list[str] = []

    def emit(n: Any) -> None:
        if isinstance(n, str):
            out.append(html.escape(n, quote=False))
            return
        tag = n["tag"]
        if tag is None:  # document root
            for child in n["children"]:
                emit(child)
            return
        attrs = "".join(
            f' {name}="{html.escape(str(value), quote=True)}"' for name, value in n["attrs"]
        )
        out.append(f"<{tag}{attrs}>")
        if tag in VOID_TAGS:
            return
        for child in n["children"]:
            emit(child)
        out.append(f"</{tag}>")

    emit(node)
    return "".join(out)


def _plain_text(root: dict[str, Any]) -> str:
    parts: list[str] = []

    def emit(n: Any) -> None:
        if isinstance(n, str):
            parts.append(n)
            return
        tag = n["tag"]
        if tag == "br":
            parts.append("\n")
            return
        for child in n["children"]:
            emit(child)
        if tag in BLOCK_TAGS:
            parts.append("\n")
        elif tag in ("td", "th"):
            parts.append(" ")

    for child in root["children"]:
        emit(child)
    raw = "".join(parts).replace("\xa0", " ")
    lines: list[str] = []
    for line in raw.splitlines():
        line = re.sub(r"[ \t\r\f\v]+", " ", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def _parse_fragment(source_html: str) -> tuple[_TreeBuilder, dict[str, Any]]:
    parser = _TreeBuilder()
    parser.feed(source_html or "")
    parser.close()
    return parser, parser.root


def sanitize_rich_text(source_html: Any) -> dict[str, Any]:
    """Sanitise one eteams Paragraph HTML fragment.

    Returns a dict with the safe fragment (``html``), its whitespace-normalised
    text (``plainText``), and a deterministic record of everything removed:

    ``{"html", "plainText", "changed", "removedTags", "droppedTags",
       "removedAttributes", "removedStyleDeclarations", "droppedElements",
       "removedUrls", "commentsRemoved"}``.
    """
    source = source_html if isinstance(source_html, str) else ("" if source_html is None else str(source_html))
    parser, root = _parse_fragment(source)
    safe_html = _serialize(root)
    stats = parser.stats
    return {
        "html": safe_html,
        "plainText": _plain_text(root),
        "changed": bool(
            stats["removedTags"]
            or stats["droppedTags"]
            or stats["removedAttributes"]
            or stats["removedStyleDeclarations"]
            or stats["removedUrls"]
            or stats["commentsRemoved"]
        ),
        "removedTags": list(stats["removedTags"]),
        "droppedTags": list(stats["droppedTags"]),
        "removedAttributes": list(stats["removedAttributes"]),
        "removedStyleDeclarations": list(stats["removedStyleDeclarations"]),
        "droppedElements": int(stats["droppedElements"]),
        "removedUrls": int(stats["removedUrls"]),
        "commentsRemoved": int(stats["commentsRemoved"]),
    }


def _has_own_color(node: dict[str, Any]) -> bool:
    for name, value in node.get("attrs") or []:
        if name == "style":
            for declaration in str(value).split(";"):
                if declaration.split(":", 1)[0].strip().lower() == "color":
                    return True
    return False


def _add_color_attr(node: dict[str, Any], color: str) -> None:
    """Add ``color`` to a sanitised element's inline style unless it has one."""
    attrs = node["attrs"]
    for idx, (name, value) in enumerate(attrs):
        if name == "style":
            existing = [d.strip() for d in str(value).split(";") if d.strip()]
            if not any(d.split(":", 1)[0].strip().lower() == "color" for d in existing):
                existing.append(f"color:{color}")
            attrs[idx] = ("style", ";".join(existing))
            return
    attrs.append(("style", f"color:{color}"))


def _span_node(color: str, child: Any) -> dict[str, Any]:
    return {"tag": "span", "attrs": [("style", f"color:{color}")], "children": [child]}


def rich_text_blocks(html_text: Any) -> list[str]:
    """Return the visible top-level block texts of *already sanitised* rich text.

    A top-level block element (``p``, ``div``, ``li``, heading, ``tr``,
    ``blockquote``, ``pre``, ``hr``...) is one entry; consecutive top-level
    inline nodes / text runs are grouped into one entry.  A ``<br>`` or a
    nested block splits text inside an entry with newline characters.  Entries
    without visible text are dropped.

    This helper is intentionally small and deterministic so the 202 height
    estimator (in :mod:`eteams_to_cloudpivot.layouts.target`) can base its
    calculation on the same sanitised content that is written into the
    target payload.
    """
    if not html_text:
        return []
    source = html_text if isinstance(html_text, str) else str(html_text)
    _, root = _parse_fragment(source)
    blocks: list[str] = []
    inline: list[Any] = []

    def flush_inline() -> None:
        if not inline:
            return
        text = _plain_text({"tag": None, "children": list(inline)}).strip()
        if text:
            blocks.append(text)
        inline.clear()

    for child in root["children"]:
        if isinstance(child, dict) and child.get("tag") in BLOCK_TAGS:
            flush_inline()
            text = _plain_text({"tag": None, "children": [child]}).strip()
            if text:
                blocks.append(text)
        else:
            inline.append(child)
    flush_inline()
    return blocks


def apply_severity_style(html_text: str, color: str | None) -> str:
    """Apply a semantic foreground colour to *already sanitised* description HTML.

    Top-level block elements get ``color`` merged into their inline style
    (unless they already declare their own ``color``); top-level inline nodes
    and text runs are wrapped in a coloured ``<span>``.  The input is re-parsed
    through the same allow-list, so the output remains safe HTML.
    """
    if not html_text or not color:
        return html_text or ""
    _, root = _parse_fragment(html_text)
    new_children: list[Any] = []
    for child in root["children"]:
        if isinstance(child, str) and not child.strip():
            # Whitespace-only formatting text between blocks carries no
            # business content; drop it instead of wrapping it in a colour span.
            continue
        if isinstance(child, dict) and child.get("tag") in BLOCK_TAGS:
            if not _has_own_color(child):
                _add_color_attr(child, color)
            new_children.append(child)
        else:
            new_children.append(_span_node(color, child))
    root["children"] = new_children
    return _serialize(root)
