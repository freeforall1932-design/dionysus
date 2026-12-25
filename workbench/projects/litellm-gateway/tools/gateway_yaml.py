"""A minimal YAML reader for the gateway deploy bundle.

Standard library only. The workbench gate runs without third-party packages,
so the linter cannot depend on PyYAML. This module reads the exact YAML subset
the deploy bundle uses:

  * block mappings (``key: value``) nested by indentation
  * block sequences (``- item``), including mappings inside a sequence
  * inline flow sequences of scalars (``["a", "b"]``)
  * single- and double-quoted scalars, plain scalars, integers, floats,
    booleans and ``null``
  * ``#`` comments, both whole-line and trailing
  * ``${VAR}`` placeholders, left as plain strings

It is deliberately not a general YAML implementation: anchors, aliases, tags,
multi-document streams, block scalars and complex keys are not supported and
raise ``MiniYamlError`` rather than being silently mis-parsed.

``tests/test_gateway_yaml.py`` proves this reader agrees with PyYAML on the
real deploy bundle, so the stdlib-only constraint costs no accuracy.
"""

from __future__ import annotations

__all__ = ["MiniYamlError", "load", "load_file"]

_TRUE = {"true", "yes", "on"}
_FALSE = {"false", "no", "off"}
_NULL = {"", "null", "~"}


class MiniYamlError(ValueError):
    """Raised when the input uses YAML this reader does not support."""


def load_file(path: str) -> object:
    """Parse the YAML document at *path*."""
    with open(path, "r", encoding="utf-8") as fh:
        return load(fh.read())


def load(text: str) -> object:
    """Parse a YAML document from *text*."""
    lines = _clean(text)
    if not lines:
        return None
    value, index = _parse_block(lines, 0, lines[0][0])
    if index != len(lines):
        raise MiniYamlError(
            f"line {lines[index][2]}: unexpected indentation {lines[index][0]!r}"
        )
    return value


# --------------------------------------------------------------------------
# line preparation
# --------------------------------------------------------------------------

def _clean(text: str) -> list[tuple[int, str, int]]:
    """Return ``(indent, content, line_number)`` for every meaningful line."""
    out: list[tuple[int, str, int]] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        if stripped.lstrip().startswith("---") or stripped.lstrip().startswith("..."):
            raise MiniYamlError(f"line {number}: multi-document streams are unsupported")
        indent = len(stripped) - len(stripped.lstrip(" "))
        if "\t" in stripped[:indent]:
            raise MiniYamlError(f"line {number}: tab indentation is not allowed")
        out.append((indent, stripped.strip(), number))
    return out


def _strip_comment(line: str) -> str:
    """Remove a trailing ``#`` comment, respecting quoted scalars."""
    quote = ""
    for index, char in enumerate(line):
        if quote:
            if char == quote:
                quote = ""
            continue
        if char in "\"'":
            quote = char
            continue
        if char == "#" and (index == 0 or line[index - 1] in " \t"):
            return line[:index]
    return line


# --------------------------------------------------------------------------
# block parsing
# --------------------------------------------------------------------------

def _parse_block(lines: list[tuple[int, str, int]], index: int, indent: int):
    """Parse the block at *indent* starting at *index*; return (value, next)."""
    if lines[index][1].startswith("- "):
        return _parse_sequence(lines, index, indent)
    return _parse_mapping(lines, index, indent)


def _parse_mapping(lines: list[tuple[int, str, int]], index: int, indent: int):
    result: dict[str, object] = {}
    while index < len(lines):
        line_indent, content, number = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise MiniYamlError(f"line {number}: unexpected indentation {line_indent!r}")
        if content.startswith("- "):
            break
        key, sep, rest = content.partition(":")
        if not sep:
            raise MiniYamlError(f"line {number}: expected 'key: value', got {content!r}")
        key = _scalar(key.strip(), number)
        index += 1
        rest = rest.strip()
        if rest:
            result[str(key)] = _parse_flow(rest, number)
        elif index < len(lines) and lines[index][0] > indent:
            value, index = _parse_block(lines, index, lines[index][0])
            result[str(key)] = value
        elif index < len(lines) and lines[index][0] == indent and lines[index][1].startswith("- "):
            value, index = _parse_sequence(lines, index, indent)
            result[str(key)] = value
        else:
            result[str(key)] = None
    return result, index


def _parse_sequence(lines: list[tuple[int, str, int]], index: int, indent: int):
    result: list[object] = []
    while index < len(lines):
        line_indent, content, number = lines[index]
        if line_indent < indent or not content.startswith("- "):
            break
        if line_indent > indent:
            raise MiniYamlError(f"line {number}: unexpected indentation {line_indent!r}")
        item = content[2:].strip()
        index += 1
        if item and _looks_like_key(item):
            # A mapping that starts on the sequence line. Its keys line up at
            # the column where the first key begins, which is past the dash
            # and any spaces that follow it.
            after_dash = content[1:]
            extra = len(after_dash) - len(after_dash.lstrip(" "))
            inner_indent = indent + 1 + extra
            inner = [(inner_indent, item, number)]
            while index < len(lines) and lines[index][0] >= inner_indent:
                inner.append(lines[index])
                index += 1
            value, _ = _parse_mapping(inner, 0, inner_indent)
            result.append(value)
        elif item:
            result.append(_parse_flow(item, number))
        else:
            result.append(None)
    return result, index


def _looks_like_key(item: str) -> bool:
    """True when *item* starts a mapping entry rather than being a scalar.

    A colon only separates a key from a value when it is followed by a space
    or ends the token. ``postgres_data:/var/lib/postgresql/data`` is a plain
    scalar that merely contains a colon, and PyYAML reads it that way too.
    """
    head, sep, rest = item.partition(":")
    if not sep:
        return False
    if not head.strip() or " " in head.strip():
        return False
    return rest == "" or rest.startswith(" ")


def _is_quoted(text: str) -> bool:
    return len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'"


# --------------------------------------------------------------------------
# flow parsing
# --------------------------------------------------------------------------

def _parse_flow(text: str, number: int) -> object:
    text = text.strip()
    if text.startswith("["):
        if not text.endswith("]"):
            raise MiniYamlError(f"line {number}: unterminated flow sequence")
        return [_parse_flow(part, number) for part in _split_flow(text[1:-1], number)]
    if text.startswith("{"):
        if not text.endswith("}"):
            raise MiniYamlError(f"line {number}: unterminated flow mapping")
        out: dict[str, object] = {}
        for part in _split_flow(text[1:-1], number):
            key, sep, rest = part.partition(":")
            if not sep:
                raise MiniYamlError(f"line {number}: expected 'key: value' in flow mapping")
            out[str(_scalar(key.strip(), number))] = _parse_flow(rest, number)
        return out
    return _scalar(text, number)


def _split_flow(text: str, number: int) -> list[str]:
    """Split a flow collection body on top-level commas."""
    parts: list[str] = []
    depth = 0
    quote = ""
    current: list[str] = []
    for char in text:
        if quote:
            current.append(char)
            if char == quote:
                quote = ""
            continue
        if char in "\"'":
            quote = char
            current.append(char)
            continue
        if char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
        if char == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    if quote:
        raise MiniYamlError(f"line {number}: unterminated quoted scalar")
    tail = "".join(current).strip()
    if tail:
        parts.append(tail)
    return [p for p in parts if p != ""]


def _scalar(text: str, number: int) -> object:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        body = text[1:-1]
        if text[0] == '"':
            return body.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")
        return body.replace("''", "'")
    if text.startswith(("&", "*", "!")):
        raise MiniYamlError(f"line {number}: anchors, aliases and tags are unsupported")
    if text.startswith("|") or text.startswith(">"):
        raise MiniYamlError(f"line {number}: block scalars are unsupported")
    lowered = text.lower()
    if lowered in _NULL:
        return None
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    return text
