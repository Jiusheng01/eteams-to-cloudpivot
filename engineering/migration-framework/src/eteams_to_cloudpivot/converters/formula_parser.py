"""Deterministic tokenizer + recursive-descent parser for eteams formula text.

This module is deliberately self contained (stdlib only). It accepts exactly the
constructs observed in the 50 eteams formula bodies (see formula-registry.json):
numbers, quoted strings, {form.title} field references, function calls,
arithmetic/comparison operators, parentheses, boolean literals, AND/OR/NOT and
the legacy list literal used as DATEDIFF(..., ['D']).

It does NOT eval() source text and has no dependency on the host language.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator


class FormulaSyntaxError(ValueError):
    """A deterministic, position carrying syntax error."""

    def __init__(self, code: str, message: str, position: int):
        super().__init__(f"{code}: {message} (at {position})")
        self.code = code
        self.message = message
        self.position = position

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "position": self.position}


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    start: int
    end: int
    value: Any = None


_TWO_CHAR = {"==", "!=", "<>", "<=", ">="}
_ONE_CHAR = "+-*/=<>()[],"


def tokenize(text: str) -> list[Token]:
    if not isinstance(text, str):
        raise FormulaSyntaxError("NOT_A_STRING", "formula text must be a string", 0)
    out: list[Token] = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
            continue
        if c == "{":
            j = text.find("}", i + 1)
            if j < 0:
                raise FormulaSyntaxError("UNCLOSED_FIELD_REF", "missing }", i)
            inner = text[i + 1:j]
            if not inner.strip():
                raise FormulaSyntaxError("EMPTY_FIELD_REF", "empty {field} reference", i)
            out.append(Token("FIELD", text[i:j + 1], i, j + 1, inner))
            i = j + 1
            continue
        if c in "'\"":
            quote = c
            j = i + 1
            buf: list[str] = []
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                    continue
                if text[j] == quote:
                    break
                buf.append(text[j])
                j += 1
            if j >= n or text[j] != quote:
                raise FormulaSyntaxError("UNCLOSED_STRING", "unterminated string literal", i)
            out.append(Token("STRING", text[i:j + 1], i, j + 1, "".join(buf)))
            i = j + 1
            continue
        if c.isdigit() or (c == "." and i + 1 < n and text[i + 1].isdigit()):
            j = i
            dot = False
            while j < n and (text[j].isdigit() or (text[j] == "." and not dot)):
                if text[j] == ".":
                    dot = True
                j += 1
            if j < n and text[j] in "eE":
                k = j + 1
                if k < n and text[k] in "+-":
                    k += 1
                while k < n and text[k].isdigit():
                    k += 1
                if k > j + 1:
                    j = k
            raw = text[i:j]
            try:
                value = float(raw) if any(x in raw for x in ".eE") else int(raw)
            except ValueError:
                raise FormulaSyntaxError("BAD_NUMBER", raw, i)
            out.append(Token("NUMBER", raw, i, j, value))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word = text[i:j]
            out.append(Token("IDENT", word, i, j, word))
            i = j
            continue
        two = text[i:i + 2]
        if two in _TWO_CHAR:
            out.append(Token("OP", two, i, i + 2, two))
            i += 2
            continue
        if c in _ONE_CHAR:
            kind = "OP" if c in "+-*/=<>" else ("LPAREN" if c == "(" else "RPAREN" if c == ")" else "LBRACKET" if c == "[" else "RBRACKET" if c == "]" else "COMMA")
            out.append(Token(kind, c, i, i + 1, c))
            i += 1
            continue
        if c == "!":
            raise FormulaSyntaxError("BAD_OPERATOR", "single ! is not a formula operator", i)
        raise FormulaSyntaxError("UNKNOWN_CHAR", repr(c), i)
    return out


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> Token | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def advance(self) -> Token:
        t = self.peek()
        if t is None:
            raise FormulaSyntaxError("UNEXPECTED_EOF", "unexpected end of formula", len(self.tokens))
        self.pos += 1
        return t

    def match_text(self, texts: set[str]) -> Token | None:
        t = self.peek()
        if t is not None and (t.text.upper() if t.kind == "IDENT" else t.text) in texts:
            self.pos += 1
            return t
        return None

    def expect(self, kind: str) -> Token:
        t = self.peek()
        if t is None or t.kind != kind:
            raise FormulaSyntaxError("EXPECTED_" + kind, f"expected {kind}", t.start if t else 0)
        return self.advance()

    def parse(self) -> dict:
        expr = self.parse_or()
        t = self.peek()
        if t is not None:
            raise FormulaSyntaxError("TRAILING_TOKEN", f"unexpected token {t.text!r}", t.start)
        return {"kind": "Program", "irVersion": "1.0.0", "expression": expr}

    def parse_or(self) -> dict:
        left = self.parse_and()
        while True:
            t = self.match_text({"OR"})
            if t is None:
                break
            right = self.parse_and()
            left = {"kind": "Logical", "operator": "OR", "left": left, "right": right,
                    "span": [left.get("span", [t.start, t.end])[0], right.get("span", [t.start, t.end])[1]]}
        return left

    def parse_and(self) -> dict:
        left = self.parse_not()
        while True:
            t = self.match_text({"AND"})
            if t is None:
                break
            right = self.parse_not()
            left = {"kind": "Logical", "operator": "AND", "left": left, "right": right,
                    "span": [left.get("span", [t.start, t.end])[0], right.get("span", [t.start, t.end])[1]]}
        return left

    def parse_not(self) -> dict:
        t = self.match_text({"NOT"})
        if t is not None:
            node = self.parse_not()
            return {"kind": "Unary", "operator": "NOT", "operand": node, "span": [t.start, node.get("span", [t.start, t.end])[1]]}
        return self.parse_comparison()

    def parse_comparison(self) -> dict:
        left = self.parse_additive()
        while True:
            t = self.peek()
            if t is None or t.kind != "OP" or t.text not in {"=", "==", "!=", "<>", "<", "<=", ">", ">="}:
                break
            self.advance()
            right = self.parse_additive()
            left = {"kind": "Binary", "operator": t.text, "left": left, "right": right,
                    "span": [left.get("span", [t.start, t.end])[0], right.get("span", [t.start, t.end])[1]]}
        return left

    def parse_additive(self) -> dict:
        left = self.parse_multiplicative()
        while True:
            t = self.peek()
            if t is None or t.kind != "OP" or t.text not in {"+", "-"}:
                break
            self.advance()
            right = self.parse_multiplicative()
            left = {"kind": "Binary", "operator": t.text, "left": left, "right": right,
                    "span": [left.get("span", [t.start, t.end])[0], right.get("span", [t.start, t.end])[1]]}
        return left

    def parse_multiplicative(self) -> dict:
        left = self.parse_unary()
        while True:
            t = self.peek()
            if t is None or t.kind != "OP" or t.text not in {"*", "/"}:
                break
            self.advance()
            right = self.parse_unary()
            left = {"kind": "Binary", "operator": t.text, "left": left, "right": right,
                    "span": [left.get("span", [t.start, t.end])[0], right.get("span", [t.start, t.end])[1]]}
        return left

    def parse_unary(self) -> dict:
        t = self.peek()
        if t is not None and t.kind == "OP" and t.text in {"+", "-"}:
            self.advance()
            node = self.parse_unary()
            return {"kind": "Unary", "operator": t.text, "operand": node, "span": [t.start, node.get("span", [t.start, t.end])[1]]}
        return self.parse_primary()

    def parse_primary(self) -> dict:
        t = self.peek()
        if t is None:
            raise FormulaSyntaxError("UNEXPECTED_EOF", "expected an expression", len(self.tokens))
        if t.kind == "NUMBER":
            self.advance()
            return {"kind": "Number", "value": t.value, "raw": t.text, "span": [t.start, t.end]}
        if t.kind == "STRING":
            self.advance()
            return {"kind": "String", "value": t.value, "raw": t.text, "span": [t.start, t.end]}
        if t.kind == "FIELD":
            self.advance()
            inner = t.value
            if "." in inner:
                form, field = inner.rsplit(".", 1)
            else:
                form, field = None, inner
            return {"kind": "FieldRef", "ref": t.text, "formName": form, "fieldName": field, "span": [t.start, t.end]}
        if t.kind == "IDENT":
            self.advance()
            upper = t.value.upper()
            if upper in {"TRUE", "FALSE"}:
                return {"kind": "Boolean", "value": upper == "TRUE", "span": [t.start, t.end]}
            nxt = self.peek()
            if nxt is not None and nxt.kind == "LPAREN":
                self.advance()
                args: list[dict] = []
                if self.peek() is not None and self.peek().kind != "RPAREN":
                    while True:
                        args.append(self.parse_or())
                        c = self.peek()
                        if c is not None and c.kind == "COMMA":
                            self.advance()
                            continue
                        break
                end = self.expect("RPAREN")
                return {"kind": "Call", "name": upper, "args": args, "span": [t.start, end.end]}
            return {"kind": "Name", "name": upper, "span": [t.start, t.end]}
        if t.kind == "LPAREN":
            self.advance()
            inner = self.parse_or()
            end = self.expect("RPAREN")
            return {"kind": "Group", "expression": inner, "span": [t.start, end.end]}
        if t.kind == "LBRACKET":
            self.advance()
            items: list[dict] = []
            if self.peek() is not None and self.peek().kind != "RBRACKET":
                while True:
                    items.append(self.parse_or())
                    c = self.peek()
                    if c is not None and c.kind == "COMMA":
                        self.advance()
                        continue
                    break
            end = self.expect("RBRACKET")
            return {"kind": "Array", "items": items, "span": [t.start, end.end]}
        raise FormulaSyntaxError("UNEXPECTED_TOKEN", f"unexpected token {t.text!r}", t.start)


def parse_formula(text: str) -> dict:
    """Return a JSON-serialisable Program AST or raise FormulaSyntaxError."""
    tokens = tokenize(text)
    if not tokens:
        raise FormulaSyntaxError("EMPTY_FORMULA", "formula text is empty", 0)
    return Parser(tokens).parse()


def iter_nodes(node: Any) -> Iterator[dict]:
    """Yield every AST node dict in a stable pre-order traversal."""
    if isinstance(node, dict):
        if "kind" in node:
            yield node
        for key, value in node.items():
            if key == "span":
                continue
            if isinstance(value, (dict, list)):
                yield from iter_nodes(value)
    elif isinstance(node, list):
        for item in node:
            yield from iter_nodes(item)


def strip_span(node: Any) -> Any:
    """Return a span-free copy useful for structural equality tests."""
    if isinstance(node, dict):
        return {k: strip_span(v) for k, v in node.items() if k != "span"}
    if isinstance(node, list):
        return [strip_span(v) for v in node]
    return node