#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""HTML5-safe site-wide Anti-Claude script injector for assembled docs.cbnv.me pages."""
from __future__ import annotations

import html as html_lib
import ipaddress
from pathlib import Path
import re
import shutil
import unicodedata
from urllib.parse import urlsplit

from contract import require

HTML_INJECT_START = "<!-- anti-claude:start -->"
HTML_INJECT_END = "<!-- anti-claude:end -->"
DEFAULT_IP_ENDPOINT = "https://anti-claude-probe.cbnv.top/check"
MAX_URL_LENGTH = 512

# 'base' is intentionally excluded from HEAD_METADATA_TAGS (kept in IMPLICIT_HEAD_TAGS)
# so <script src="/anti-claude.js"> is always injected before any <base href="...">.
HEAD_METADATA_TAGS = frozenset({"meta", "title", "basefont", "bgsound"})
IMPLICIT_HEAD_TAGS = frozenset({
    "meta", "title", "base", "basefont", "bgsound",
    "link", "style", "script", "noscript", "noframes", "template",
})
HEAD_RAWTEXT_RCDATA_TAGS = frozenset({"script", "style", "title", "noscript", "noframes"})

_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
_COMMENT_END_RE = re.compile(r"--!?>", re.ASCII)
_TAG_NAME_RE = re.compile(r"^<([/!]?)([A-Za-z][^\t\n\f\r />]*)", re.ASCII)
_SCRIPT_TOKEN_RE = re.compile(r"<!--|-->|</?script(?=[\t\n\f\r />])", re.I | re.ASCII)
_RAWTEXT_CLOSE_RES = {
    tag: re.compile(r"</" + re.escape(tag) + r"(?=[\t\n\f\r />])", re.I | re.ASCII)
    for tag in HEAD_RAWTEXT_RCDATA_TAGS
    if tag != "script"
}
_ATTR_ENTITY_RE = re.compile(r"&(?:#([0-9]+);?|#[xX]([0-9A-Fa-f]+);?|([A-Za-z]+);)", re.ASCII)
_NAMED_ATTR_ENTITIES = {
    "amp": "&",
    "AMP": "&",
    "lt": "<",
    "LT": "<",
    "gt": ">",
    "GT": ">",
    "quot": '"',
    "QUOT": '"',
    "apos": "'",
    "sol": "/",
    "plus": "+",
    "colon": ":",
    "Tab": "\t",
    "NewLine": "\n",
}
_ASCII_HOSTNAME_RE = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.?$",
    re.ASCII,
)
_HEX_LABEL_RE = re.compile(r"^0[xX][0-9A-Fa-f]*$", re.ASCII)
_IPV6_NETLOC_RE = re.compile(r"^\[([^\]]+)\](?::(.*))?$", re.ASCII)

_WS_STR = "\t\n\f\r "
_WS_CHARS = frozenset(_WS_STR)
_TAG_STOP_CHARS = frozenset("\t\n\f\r />")
_ATTR_NAME_STOP = frozenset("\t\n\f\r =/>")
_UNQUOTED_STOP = frozenset("\t\n\f\r >")


def _ascii_lower(value: str) -> str:
    return value.translate(_ASCII_LOWER)


def _decode_attr_value(raw: str) -> str:
    if not raw or "&" not in raw:
        return raw

    def _replace(match: re.Match[str]) -> str:
        dec, hex_val, named = match.group(1), match.group(2), match.group(3)
        if dec is not None:
            trimmed = dec.lstrip("0") or "0"
            if len(trimmed) > 7:
                return "\ufffd"
            cp = int(trimmed, 10)
            return chr(cp) if (1 <= cp <= 0x10FFFF and not (0xD800 <= cp <= 0xDFFF)) else "\ufffd"
        if hex_val is not None:
            trimmed = hex_val.lstrip("0") or "0"
            if len(trimmed) > 6:
                return "\ufffd"
            cp = int(trimmed, 16)
            return chr(cp) if (1 <= cp <= 0x10FFFF and not (0xD800 <= cp <= 0xDFFF)) else "\ufffd"
        return _NAMED_ATTR_ENTITIES.get(named, match.group(0))

    return _ATTR_ENTITY_RE.sub(_replace, raw)


def _has_non_ascii_ws(text: str, start: int, end: int) -> bool:
    for idx in range(start, end):
        ch = text[idx]
        if ch in _WS_CHARS:
            continue
        if idx == 0 and ch == "\ufeff":
            continue
        return True
    return False


def _has_forbidden_url_char(value: str) -> bool:
    return any(
        c.isspace()
        or ord(c) < 32
        or 127 <= ord(c) <= 159
        or c == "\\"
        or unicodedata.category(c) == "Cf"
        for c in value
    )


def _parse_tag_attrs(raw_tag: str) -> dict[str, str]:
    """Parse HTML5 start-tag attributes per §13.2.5.32-39, keeping the first occurrence."""
    attrs: dict[str, str] = {}
    length = len(raw_tag)
    j = 1
    while j < length and raw_tag[j] not in _TAG_STOP_CHARS:
        j += 1
    while j < length:
        while j < length and raw_tag[j] in _WS_CHARS:
            j += 1
        if j >= length:
            break
        ch = raw_tag[j]
        if ch == ">":
            break
        if ch == "/":
            j += 1
            continue
        name_start = j
        j += 1
        while j < length and raw_tag[j] not in _ATTR_NAME_STOP:
            j += 1
        attr_name = _ascii_lower(raw_tag[name_start:j])
        while j < length and raw_tag[j] in _WS_CHARS:
            j += 1
        attr_val = ""
        if j < length and raw_tag[j] == "=":
            j += 1
            while j < length and raw_tag[j] in _WS_CHARS:
                j += 1
            if j < length and raw_tag[j] in ('"', "'"):
                quote = raw_tag[j]
                val_start = j + 1
                close_q = raw_tag.find(quote, val_start)
                if close_q == -1:
                    break
                attr_val = raw_tag[val_start:close_q]
                j = close_q + 1
            else:
                val_start = j
                while j < length and raw_tag[j] not in _UNQUOTED_STOP:
                    j += 1
                attr_val = raw_tag[val_start:j]
        if attr_name not in attrs:
            attrs[attr_name] = _decode_attr_value(attr_val)
    return attrs


def _scan_tag_end(doc: str, name_start: int) -> int:
    """Scan HTML5 start or alpha end tag end position (§13.2.5.32-40)."""
    length = len(doc)
    j = name_start
    while j < length and doc[j] not in _TAG_STOP_CHARS:
        j += 1
    while j < length:
        while j < length and doc[j] in _WS_CHARS:
            j += 1
        if j >= length:
            return -1
        ch = doc[j]
        if ch == ">":
            return j + 1
        if ch == "/":
            j += 1
            continue
        # HTML5 §13.2.5.32: first non-ws/non-'>'/non-'/' char (including '=') starts attr name.
        j += 1
        while j < length and doc[j] not in _ATTR_NAME_STOP:
            j += 1
        while j < length and doc[j] in _WS_CHARS:
            j += 1
        if j < length and doc[j] == "=":
            j += 1
            while j < length and doc[j] in _WS_CHARS:
                j += 1
            if j < length and doc[j] in ('"', "'"):
                quote = doc[j]
                close_q = doc.find(quote, j + 1)
                if close_q == -1:
                    return -1
                j = close_q + 1
            else:
                while j < length and doc[j] not in _UNQUOTED_STOP:
                    j += 1
    return -1


def _skip_script_data(doc: str, start_idx: int) -> int:
    """Linear-time HTML5 §13.2.5.6 & §13.2.5.17-31 <script> data/escaped/double-escaped skipper."""
    length = len(doc)
    pos = start_idx
    state = 0  # 0 = script data, 1 = escaped, 2 = double escaped

    while True:
        match = _SCRIPT_TOKEN_RE.search(doc, pos)
        if not match:
            return length
        tok = match.group(0)
        pos = match.end()

        if tok == "<!--":
            p = match.start() + 4
            while p < length and doc[p] == "-":
                p += 1
            if p < length and doc[p] == ">":
                state = 0
                pos = p + 1
            elif state == 0:
                state = 1
        elif tok == "-->":
            if state in (1, 2):
                state = 0
        elif tok[1] == "/":
            if state == 2:
                state = 1
            else:
                end = _scan_tag_end(doc, match.start() + 2)
                return length if end == -1 else end
        else:
            if state == 1:
                state = 2


def _skip_rawtext(doc: str, name: str, start_idx: int) -> int:
    if name == "script":
        return _skip_script_data(doc, start_idx)
    close_re = _RAWTEXT_CLOSE_RES[name]
    match = close_re.search(doc, start_idx)
    if not match:
        return len(doc)
    end = _scan_tag_end(doc, match.start() + 2)
    return len(doc) if end == -1 else end


def _scan_head(doc: str):
    """Scan HTML5 prologue + <head> window, detecting head-scoped anti-claude markers.
    Stops scanning at <template> (which starts full HTML5 document-fragment tree construction)
    and at body-opening tags; managed guards are always inserted before <template>."""
    length = len(doc)
    i = 0
    doctype_end = -1
    html_open_end = -1
    head_open_end = -1
    implicit_head = False
    in_head = False
    insert_window_open = False
    head_insert_end = -1
    bom_offset = 1 if doc.startswith("\ufeff") else 0

    marker_start = -1
    marker_end = -1
    in_marker = False
    marker_script_seen = False

    while i < length:
        lt = doc.find("<", i)
        if lt == -1:
            break
        if _has_non_ascii_ws(doc, i, lt):
            require(not in_marker, "corrupted anti-claude HTML markers")
            break

        if doc.startswith("<!--", lt):
            if doc.startswith(HTML_INJECT_START, lt):
                require(not in_marker and marker_start == -1, "duplicated or nested anti-claude HTML markers")
                marker_start = lt
                in_marker = True
                marker_script_seen = False
                i = lt + len(HTML_INJECT_START)
                continue
            if doc.startswith(HTML_INJECT_END, lt):
                require(in_marker and marker_script_seen and marker_end == -1, "unbalanced or duplicated anti-claude HTML markers")
                marker_end = lt + len(HTML_INJECT_END)
                in_marker = False
                i = marker_end
                continue
            require(not in_marker, "unexpected comment inside anti-claude HTML markers")
            if doc.startswith("<!-->", lt):
                i = lt + 5
                continue
            if doc.startswith("<!--->", lt):
                i = lt + 6
                continue
            close_m = _COMMENT_END_RE.search(doc, lt + 4)
            i = close_m.end() if close_m else length
            continue

        if lt + 1 >= length:
            break
        next_ch = doc[lt + 1]
        if not (next_ch.isascii() and (next_ch.isalpha() or next_ch in "/!?")):
            require(not in_marker, "corrupted anti-claude HTML markers")
            break

        if next_ch == "?":
            require(not in_marker, "corrupted anti-claude HTML markers")
            gt = doc.find(">", lt + 2)
            i = length if gt == -1 else gt + 1
            continue

        if next_ch == "!":
            require(not in_marker, "corrupted anti-claude HTML markers")
            gt = doc.find(">", lt + 2)
            if gt == -1:
                break
            tag_end = gt + 1
        elif next_ch == "/":
            if lt + 2 < length and doc[lt + 2].isascii() and doc[lt + 2].isalpha():
                tag_end = _scan_tag_end(doc, lt + 2)
                if tag_end == -1:
                    break
            else:
                gt = doc.find(">", lt + 2)
                if gt == -1:
                    break
                tag_end = gt + 1
        else:
            tag_end = _scan_tag_end(doc, lt + 1)
            if tag_end == -1:
                break

        raw_tag = doc[lt:tag_end]
        match = _TAG_NAME_RE.match(raw_tag)

        if in_marker:
            require(
                match is not None and match.group(1) == "" and _ascii_lower(match.group(2)) == "script" and not marker_script_seen,
                "corrupted anti-claude HTML markers",
            )
            if not in_head:
                implicit_head = True
                in_head = True
                insert_window_open = False
            marker_script_seen = True
            i = _skip_rawtext(doc, "script", tag_end)
            continue

        if match:
            prefix = match.group(1)
            name = _ascii_lower(match.group(2))
            if prefix == "!" and name == "doctype":
                if doctype_end == -1 and html_open_end == -1 and head_open_end == -1 and not implicit_head:
                    doctype_end = tag_end
            elif prefix == "":
                if name == "html":
                    if html_open_end == -1 and not in_head and head_open_end == -1 and not implicit_head:
                        html_open_end = tag_end
                elif name == "head":
                    if head_open_end == -1 and not implicit_head:
                        head_open_end = tag_end
                        head_insert_end = tag_end
                        in_head = True
                        insert_window_open = True
                else:
                    if not in_head:
                        initial = (
                            html_open_end if html_open_end != -1
                            else doctype_end if doctype_end != -1
                            else bom_offset
                        )
                        if name not in IMPLICIT_HEAD_TAGS:
                            break
                        implicit_head = True
                        in_head = True
                        insert_window_open = name in HEAD_METADATA_TAGS
                        head_insert_end = initial

                    if name == "template":
                        in_head = False
                        insert_window_open = False
                        break

                    if name == "meta":
                        if insert_window_open:
                            attrs = _parse_tag_attrs(raw_tag)
                            http_equiv = _ascii_lower(attrs.get("http-equiv", "").strip(_WS_STR))
                            meta_name = _ascii_lower(attrs.get("name", "").strip(_WS_STR))
                            if (
                                "charset" in attrs
                                or http_equiv == "content-type"
                                or meta_name.startswith("anti-claude-")
                            ):
                                head_insert_end = tag_end
                    elif name not in IMPLICIT_HEAD_TAGS:
                        in_head = False
                        insert_window_open = False
                        break
                    elif name not in HEAD_METADATA_TAGS:
                        insert_window_open = False

                    if name in HEAD_RAWTEXT_RCDATA_TAGS:
                        i = _skip_rawtext(doc, name, tag_end)
                        continue
            elif prefix == "/":
                if name in ("head", "body", "html", "br"):
                    in_head = False
                    insert_window_open = False
                    break

        i = tag_end

    require(not in_marker, "unbalanced anti-claude HTML markers")
    return doctype_end, html_open_end, head_open_end, implicit_head, head_insert_end, marker_start, marker_end


def _validate_https_netloc(netloc: str) -> None:
    require(
        bool(netloc)
        and netloc.isascii()
        and "@" not in netloc
        and all(33 <= ord(c) <= 126 for c in netloc),
        "invalid guard ip endpoint",
    )
    port_str: str | None = None
    if netloc.startswith("["):
        match = _IPV6_NETLOC_RE.fullmatch(netloc)
        require(match is not None, "invalid guard ip endpoint")
        host, port_str = match.group(1), match.group(2)
        require("%" not in host, "invalid guard ip endpoint")
        ipaddress.IPv6Address(host)
    else:
        colon_count = netloc.count(":")
        require(colon_count <= 1, "invalid guard ip endpoint")
        if colon_count == 1:
            host, port_str = netloc.split(":", 1)
        else:
            host = netloc
        require(
            bool(host) and len(host) <= 253 and _ASCII_HOSTNAME_RE.fullmatch(host) is not None,
            "invalid guard ip endpoint",
        )
        last_label = (host[:-1] if host.endswith(".") else host).rsplit(".", 1)[-1]
        if last_label.isdigit() or _HEX_LABEL_RE.fullmatch(last_label) is not None:
            ipaddress.IPv4Address(host)
    if port_str is not None:
        require(
            bool(port_str) and port_str.isascii() and port_str.isdigit(),
            "invalid guard ip endpoint",
        )
        port_num = int(port_str)
        require(1 <= port_num <= 65535, "invalid guard ip endpoint")


def build_script_tag(src: str = "/anti-claude.js", ip_endpoint: str = DEFAULT_IP_ENDPOINT) -> str:
    require(
        isinstance(src, str)
        and 0 < len(src) <= MAX_URL_LENGTH
        and src.startswith("/")
        and not src.startswith("//")
        and not _has_forbidden_url_char(src),
        "invalid guard script src",
    )
    require(
        isinstance(ip_endpoint, str)
        and 0 < len(ip_endpoint) <= MAX_URL_LENGTH
        and not _has_forbidden_url_char(ip_endpoint),
        "invalid guard ip endpoint",
    )
    parts = urlsplit(ip_endpoint)
    require(parts.scheme == "https" and parts.username is None and parts.password is None, "invalid guard ip endpoint")
    _validate_https_netloc(parts.netloc)
    return (
        f'{HTML_INJECT_START}<script src="{html_lib.escape(src, quote=True)}" '
        f'data-anti-claude="1" data-ip-endpoint="{html_lib.escape(ip_endpoint, quote=True)}">'
        f"</script>{HTML_INJECT_END}"
    )


def inject_into_html(doc: str, src: str = "/anti-claude.js", ip_endpoint: str = DEFAULT_IP_ENDPOINT) -> str:
    tag = build_script_tag(src=src, ip_endpoint=ip_endpoint)
    has_bom = doc.startswith("\ufeff")
    bom_offset = 1 if has_bom else 0
    (
        doctype_end,
        html_open_end,
        head_open_end,
        implicit_head,
        head_insert_end,
        marker_start,
        marker_end,
    ) = _scan_head(doc)

    if marker_start != -1 and marker_end != -1:
        return doc[:marker_start] + tag + doc[marker_end:]

    if head_open_end != -1 or implicit_head:
        if head_insert_end > bom_offset:
            return doc[:head_insert_end] + "\n" + tag + doc[head_insert_end:]
        return ("\ufeff" + tag + "\n" + doc[1:]) if has_bom else (tag + "\n" + doc)

    if html_open_end != -1:
        return doc[:html_open_end] + f"\n<head>{tag}</head>" + doc[html_open_end:]

    if doctype_end != -1:
        return doc[:doctype_end] + "\n" + tag + doc[doctype_end:]

    return ("\ufeff" + tag + "\n" + doc[1:]) if has_bom else (tag + "\n" + doc)


def install_site_guard(site: Path, script_asset: Path, ip_endpoint: str = DEFAULT_IP_ENDPOINT) -> int:
    require(
        script_asset.is_file() and not script_asset.is_symlink() and script_asset.stat().st_size > 0,
        "missing or empty anti-claude guard script asset",
    )
    require(site.is_dir() and not site.is_symlink(), "invalid site directory")
    build_script_tag(src="/anti-claude.js", ip_endpoint=ip_endpoint)
    site_root = site.resolve()
    target = site / "anti-claude.js"
    require(
        not target.exists()
        and not target.is_symlink()
        and not any(p.name.casefold() == "anti-claude.js" for p in site.iterdir()),
        "anti-claude.js collision in assembled site",
    )

    pending: list[tuple[Path, str]] = []
    for entry in sorted(site.rglob("*")):
        require(not entry.is_symlink(), "unsafe symlink during anti-claude injection")
        if entry.is_dir():
            continue
        if entry.suffix.lower() != ".html":
            continue
        require(
            entry.is_file() and entry.resolve().is_relative_to(site_root),
            "unsafe HTML entry during anti-claude injection",
        )
        updated = inject_into_html(entry.read_text(encoding="utf-8"), src="/anti-claude.js", ip_endpoint=ip_endpoint)
        pending.append((entry, updated))

    require(len(pending) > 0, "no HTML pages found for anti-claude injection")
    shutil.copyfile(script_asset, target)
    for entry, updated in pending:
        entry.write_text(updated, encoding="utf-8")
    return len(pending)
