"""
services/agent_runtime/src/state_tree_compiler.py
Studio v11.5: Deterministic Pure-Python JavaScript State-Tree AST Compiler

Replaces brittle regex-based blackboard scraping with a self-contained pure-Python
JavaScript tokenizer + recursive-descent parser (zero Node.js/npm dependency) that:
  - Safely strips single-line (//) and multi-line (/* */) comments.
  - Handles single/double-quoted strings, escaped characters, regex literals, and
    nested backtick template literals (`...${...}...`) without brace-depth drift.
  - Parses `state.player`, `state.world`, and any top-level `state.*` initializers,
    nested object literals, array literals, `.push()`/`.unshift()` element shapes,
    destructuring bindings, and local alias references.
  - Optionally merges additive property extensions from subsequent milestone plugins.
  - Emits a compact, deterministic TypeScript `state.d.ts` contract (`interface StudioState`)
    for injection into `CodebaseEngineerAgent` synthesis prompts, with a clean fallback.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

logger = logging.getLogger("Studio.StateTreeCompiler")


# =============================================================================
# 1. Pure-Python JavaScript Tokenizer (Zero Node/Regex-Scraping Dependency)
# =============================================================================

@dataclass(frozen=True)
class Token:
    kind: str   # IDENT | NUMBER | STRING | TEMPLATE | REGEX | OP | PUNCT | EOF
    value: str
    pos: int
    line: int
    col: int


_THREE_CHAR_OPS = frozenset({
    "===", "!==", ">>>", "**=", "&&=", "||=", "??=", "<<=", ">>=", "...",
})
_TWO_CHAR_OPS = frozenset({
    "=>", "==", "!=", "<=", ">=", "&&", "||", "??", "++", "--", "**",
    "<<", ">>", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "?.",
})
_SINGLE_CHAR_PUNCT = frozenset({"{", "}", "[", "]", "(", ")", ".", ",", ";", ":", "?"})
_SINGLE_CHAR_OPS = frozenset({"=", "+", "-", "*", "/", "%", "!", "~", "<", ">", "&", "|", "^"})

_REGEX_PRECEDING_KEYWORDS = frozenset({
    "return", "case", "throw", "in", "of", "typeof", "void", "delete",
    "new", "yield", "await", "else", "do", "instanceof",
})

_NON_REGEX_PRECEDING_PUNCT_OR_OPS = frozenset({")", "]", "}", "++", "--"})


class JSTokenizer:
    """
    Pure-Python JavaScript lexer handling:
      - // line comments and /* ... */ block comments
      - '...' and "..." string literals with backslash escape sequences
      - `...${...}...` template literals with nested brace/quote/comment tracking
      - /pattern/flags regex literals contextually disambiguated from division /
      - numeric literals (int, float, hex, binary, octal, scientific, underscores)
      - identifiers and multi-character operators
    """

    def __init__(self, source: str) -> None:
        self.src = source
        self.n = len(source)
        self.i = 0
        self.line = 1
        self.col = 1

    def _peek(self, offset: int = 0) -> str:
        idx = self.i + offset
        return self.src[idx] if 0 <= idx < self.n else ""

    def _advance(self, count: int = 1) -> str:
        start = self.i
        for _ in range(count):
            if self.i >= self.n:
                break
            ch = self.src[self.i]
            self.i += 1
            if ch == "\n":
                self.line += 1
                self.col = 1
            else:
                self.col += 1
        return self.src[start:self.i]

    def _skip_line_comment(self) -> None:
        # Consume '//' through end of line (not including '\n' so line tracking stays exact)
        self._advance(2)
        while self.i < self.n and self.src[self.i] != "\n":
            self._advance(1)

    def _skip_block_comment(self) -> None:
        # Consume '/*' through matching '*/' or EOF
        self._advance(2)
        while self.i < self.n:
            if self.src[self.i] == "*" and self._peek(1) == "/":
                self._advance(2)
                return
            self._advance(1)

    def _consume_string(self, quote: str) -> str:
        start = self.i
        self._advance(1)  # opening quote
        while self.i < self.n:
            ch = self.src[self.i]
            if ch == "\\":
                self._advance(2 if self.i + 1 < self.n else 1)
                continue
            if ch == quote:
                self._advance(1)
                break
            if ch == "\n":
                # Unterminated single-line JS string literal: stop safely at newline
                break
            self._advance(1)
        return self.src[start:self.i]

    def _consume_template(self) -> str:
        """
        Consumes a full backtick template literal `` `...${...}...` `` while accurately
        tracking nested `${ ... }` brace depth (including nested quotes, comments,
        regexes, and nested template literals inside interpolations).
        """
        start = self.i
        self._advance(1)  # opening '`'
        while self.i < self.n:
            ch = self.src[self.i]
            if ch == "\\":
                self._advance(2 if self.i + 1 < self.n else 1)
                continue
            if ch == "`":
                self._advance(1)
                break
            if ch == "$" and self._peek(1) == "{":
                self._advance(2)  # consume '${'
                self._consume_template_interpolation()
                continue
            self._advance(1)
        return self.src[start:self.i]

    def _consume_template_interpolation(self) -> None:
        """Consumes tokens inside a `${ ... }` block until its matching closing `}`."""
        depth = 1
        while self.i < self.n and depth > 0:
            ch = self.src[self.i]
            if ch == "/" and self._peek(1) == "/":
                self._skip_line_comment()
            elif ch == "/" and self._peek(1) == "*":
                self._skip_block_comment()
            elif ch in ("'", '"'):
                self._consume_string(ch)
            elif ch == "`":
                self._consume_template()
            elif ch == "{":
                depth += 1
                self._advance(1)
            elif ch == "}":
                depth -= 1
                self._advance(1)
            else:
                self._advance(1)

    def _try_consume_regex(self) -> Optional[str]:
        """Attempts to scan a JS regex literal `/pattern/flags`. Returns None if invalid."""
        saved_i, saved_line, saved_col = self.i, self.line, self.col
        start = self.i
        self._advance(1)  # opening '/'
        in_char_class = False
        closed = False
        while self.i < self.n:
            ch = self.src[self.i]
            if ch == "\n" or ch == "\r":
                break
            if ch == "\\":
                if self.i + 1 >= self.n or self.src[self.i + 1] in ("\n", "\r"):
                    break
                self._advance(2)
                continue
            if ch == "[":
                in_char_class = True
                self._advance(1)
                continue
            if ch == "]" and in_char_class:
                in_char_class = False
                self._advance(1)
                continue
            if ch == "/" and not in_char_class:
                self._advance(1)
                closed = True
                break
            self._advance(1)

        if not closed:
            self.i, self.line, self.col = saved_i, saved_line, saved_col
            return None

        while self.i < self.n and self.src[self.i].isalpha():
            self._advance(1)
        return self.src[start:self.i]

    def _consume_number(self) -> str:
        start = self.i
        if self._peek() == "0" and self._peek(1) in ("x", "X", "b", "B", "o", "O"):
            self._advance(2)
            while self.i < self.n and (self.src[self.i].isalnum() or self.src[self.i] == "_"):
                self._advance(1)
            return self.src[start:self.i]

        seen_dot = False
        if self._peek() == ".":
            seen_dot = True
            self._advance(1)
        while self.i < self.n and (self.src[self.i].isdigit() or self.src[self.i] == "_"):
            self._advance(1)
        if not seen_dot and self._peek() == "." and (self._peek(1).isdigit() or not (self._peek(1).isalpha() or self._peek(1) in ("_", "$"))):
            if self._peek(1) != ".":
                self._advance(1)
                while self.i < self.n and (self.src[self.i].isdigit() or self.src[self.i] == "_"):
                    self._advance(1)
        if self._peek() in ("e", "E"):
            nxt = self._peek(1)
            if nxt.isdigit() or (nxt in ("+", "-") and self._peek(2).isdigit()):
                self._advance(2 if nxt in ("+", "-") else 1)
                while self.i < self.n and (self.src[self.i].isdigit() or self.src[self.i] == "_"):
                    self._advance(1)
        return self.src[start:self.i]

    def _consume_ident(self) -> str:
        start = self.i
        self._advance(1)
        while self.i < self.n and (self.src[self.i].isalnum() or self.src[self.i] in ("_", "$")):
            self._advance(1)
        return self.src[start:self.i]

    @staticmethod
    def _can_start_regex(prev: Optional[Token]) -> bool:
        if prev is None:
            return True
        if prev.kind == "IDENT":
            return prev.value in _REGEX_PRECEDING_KEYWORDS
        if prev.kind in ("OP", "PUNCT"):
            return prev.value not in _NON_REGEX_PRECEDING_PUNCT_OR_OPS
        return False

    def tokenize(self) -> List[Token]:
        tokens: List[Token] = []
        prev: Optional[Token] = None

        while self.i < self.n:
            ch = self.src[self.i]

            # Whitespace
            if ch.isspace():
                self._advance(1)
                continue

            # Comments
            if ch == "/" and self._peek(1) == "/":
                self._skip_line_comment()
                continue
            if ch == "/" and self._peek(1) == "*":
                self._skip_block_comment()
                continue

            pos, line, col = self.i, self.line, self.col

            # Strings & template literals
            if ch in ("'", '"'):
                val = self._consume_string(ch)
                tok = Token("STRING", val, pos, line, col)
                tokens.append(tok)
                prev = tok
                continue

            if ch == "`":
                val = self._consume_template()
                tok = Token("TEMPLATE", val, pos, line, col)
                tokens.append(tok)
                prev = tok
                continue

            # Regex literal vs division operator
            if ch == "/" and self._can_start_regex(prev):
                regex_val = self._try_consume_regex()
                if regex_val is not None:
                    tok = Token("REGEX", regex_val, pos, line, col)
                    tokens.append(tok)
                    prev = tok
                    continue

            # Numbers
            if ch.isdigit() or (ch == "." and self._peek(1).isdigit()):
                val = self._consume_number()
                tok = Token("NUMBER", val, pos, line, col)
                tokens.append(tok)
                prev = tok
                continue

            # Identifiers & keywords
            if ch.isalpha() or ch in ("_", "$"):
                val = self._consume_ident()
                tok = Token("IDENT", val, pos, line, col)
                tokens.append(tok)
                prev = tok
                continue

            # Multi-character operators
            three = self.src[self.i:self.i + 3]
            if three in _THREE_CHAR_OPS:
                self._advance(3)
                tok = Token("OP", three, pos, line, col)
                tokens.append(tok)
                prev = tok
                continue

            two = self.src[self.i:self.i + 2]
            if two in _TWO_CHAR_OPS:
                self._advance(2)
                tok = Token("OP", two, pos, line, col)
                tokens.append(tok)
                prev = tok
                continue

            if ch in _SINGLE_CHAR_PUNCT:
                self._advance(1)
                tok = Token("PUNCT", ch, pos, line, col)
                tokens.append(tok)
                prev = tok
                continue

            if ch in _SINGLE_CHAR_OPS:
                self._advance(1)
                tok = Token("OP", ch, pos, line, col)
                tokens.append(tok)
                prev = tok
                continue

            # Unknown character (e.g. unicode symbol outside strings): advance safely
            self._advance(1)

        tokens.append(Token("EOF", "", self.i, self.line, self.col))
        return tokens


def tokenize_js(source: str) -> List[Token]:
    """Tokenizes raw JavaScript source into a comment-free stream of `Token` objects."""
    return JSTokenizer(source).tokenize()


# =============================================================================
# 2. Lightweight AST Nodes & Recursive-Descent Parser
# =============================================================================

@dataclass
class LiteralNode:
    js_type: str  # number | string | boolean | null | undefined | regex
    raw: str = ""


@dataclass
class IdentifierNode:
    name: str


@dataclass
class MemberExprNode:
    obj: Any
    prop: str
    computed: bool = False


@dataclass
class ObjectLiteralNode:
    properties: Dict[str, Any] = field(default_factory=dict)
    methods: Dict[str, "FunctionExprNode"] = field(default_factory=dict)
    spreads: List[Any] = field(default_factory=list)


@dataclass
class ArrayLiteralNode:
    elements: List[Any] = field(default_factory=list)


@dataclass
class AssignExprNode:
    target: Any
    op: str
    value: Any


@dataclass
class UnaryExprNode:
    op: str
    operand: Any


@dataclass
class BinaryExprNode:
    op: str
    left: Any
    right: Any


@dataclass
class TernaryExprNode:
    test: Any
    consequent: Any
    alternate: Any


@dataclass
class CallExprNode:
    callee: Any
    args: List[Any] = field(default_factory=list)


@dataclass
class NewExprNode:
    callee: Any
    args: List[Any] = field(default_factory=list)


@dataclass
class SeqExprNode:
    expressions: List[Any] = field(default_factory=list)


@dataclass
class FunctionExprNode:
    params: List[str] = field(default_factory=list)
    body: List[Any] = field(default_factory=list)
    name: Optional[str] = None


@dataclass
class UnknownExprNode:
    pass


@dataclass
class VarBinding:
    name: Optional[str] = None
    destructure: Optional[List[Tuple[str, str]]] = None  # [(prop_key, local_alias), ...]
    init: Optional[Any] = None


@dataclass
class VarDeclStmt:
    bindings: List[VarBinding] = field(default_factory=list)


@dataclass
class BlockStmt:
    statements: List[Any] = field(default_factory=list)


@dataclass
class ExprStmt:
    expr: Any


@dataclass
class IfStmt:
    test: Any
    consequent: Any
    alternate: Optional[Any] = None


@dataclass
class LoopStmt:
    init: Optional[Any] = None
    test: Optional[Any] = None
    update: Optional[Any] = None
    body: Any = None


@dataclass
class TryStmt:
    try_block: Any
    catch_param: Optional[str] = None
    catch_block: Optional[Any] = None
    finally_block: Optional[Any] = None


@dataclass
class SwitchStmt:
    discriminant: Any
    cases: List[Any] = field(default_factory=list)


@dataclass
class ReturnStmt:
    argument: Optional[Any] = None


_ASSIGN_OPS = frozenset({"=", "+=", "-=", "*=", "/=", "%=", "**=", "||=", "&&=", "??=", "&=", "|=", "^=", "<<=", ">>="})


class JSStateParser:
    """
    Resilient pure-Python recursive-descent JavaScript parser targeting state assignments,
    object/array initializers, alias bindings, and array mutation calls across full JS files.
    """

    def __init__(self, tokens: List[Token]) -> None:
        self.tokens = tokens
        self.n = len(tokens)
        self.pos = 0

    def _cur(self, offset: int = 0) -> Token:
        idx = self.pos + offset
        if 0 <= idx < self.n:
            return self.tokens[idx]
        return self.tokens[-1]

    def _at(self, kind: str, value: Optional[str] = None) -> bool:
        tok = self._cur()
        if tok.kind != kind:
            return False
        return True if value is None else tok.value == value

    def _eat(self, kind: str, value: Optional[str] = None) -> Optional[Token]:
        if self._at(kind, value):
            tok = self._cur()
            self.pos += 1
            return tok
        return None

    def _next(self) -> Token:
        tok = self._cur()
        if tok.kind != "EOF":
            self.pos += 1
        return tok

    def _skip_semicolons(self) -> None:
        while self._at("PUNCT", ";"):
            self.pos += 1

    def _skip_balanced(self, open_val: str, close_val: str) -> None:
        if not self._at("PUNCT", open_val):
            return
        self.pos += 1
        depth = 1
        while not self._at("EOF") and depth > 0:
            tok = self._next()
            if tok.kind == "PUNCT" and tok.value == open_val:
                depth += 1
            elif tok.kind == "PUNCT" and tok.value == close_val:
                depth -= 1

    def parse_program(self) -> List[Any]:
        stmts: List[Any] = []
        while not self._at("EOF"):
            before = self.pos
            stmt = self.parse_statement()
            if stmt is not None:
                stmts.append(stmt)
            if self.pos == before:
                # Guarantee forward progress on malformed tokens
                self._next()
        return stmts

    def parse_block(self) -> BlockStmt:
        stmts: List[Any] = []
        if not self._eat("PUNCT", "{"):
            stmt = self.parse_statement()
            return BlockStmt([stmt] if stmt is not None else [])
        while not self._at("EOF") and not self._at("PUNCT", "}"):
            before = self.pos
            stmt = self.parse_statement()
            if stmt is not None:
                stmts.append(stmt)
            if self.pos == before:
                self._next()
        self._eat("PUNCT", "}")
        return BlockStmt(stmts)

    def parse_statement(self) -> Optional[Any]:
        self._skip_semicolons()
        tok = self._cur()
        if tok.kind == "EOF" or (tok.kind == "PUNCT" and tok.value == "}"):
            return None

        if tok.kind == "PUNCT" and tok.value == "{":
            return self.parse_block()

        if tok.kind == "IDENT":
            val = tok.value
            if val in ("const", "let", "var"):
                return self._parse_var_decl()
            if val == "function" or (val == "async" and self._cur(1).kind == "IDENT" and self._cur(1).value == "function"):
                return ExprStmt(self._parse_function_expr())
            if val == "if":
                return self._parse_if()
            if val == "for":
                return self._parse_for()
            if val == "while":
                return self._parse_while()
            if val == "do":
                return self._parse_do_while()
            if val == "switch":
                return self._parse_switch()
            if val == "try":
                return self._parse_try()
            if val in ("return", "throw"):
                self._next()
                if self._at("PUNCT", ";") or self._at("PUNCT", "}") or self._at("EOF"):
                    self._eat("PUNCT", ";")
                    return ReturnStmt(None)
                # Prevent newline-separated statement from being consumed as return arg when safe
                if self._cur().line > tok.line and self._cur().value in ("const", "let", "var", "if", "for", "while", "return", "function"):
                    return ReturnStmt(None)
                arg = self.parse_expression()
                self._eat("PUNCT", ";")
                return ReturnStmt(arg)
            if val in ("break", "continue"):
                self._next()
                if self._at("IDENT") and self._cur().line == tok.line:
                    self._next()
                self._eat("PUNCT", ";")
                return None
            if val == "class":
                return self._parse_class_stmt()
            if val in ("import", "export"):
                self._next()
                if val == "export":
                    return self.parse_statement()
                while not self._at("EOF") and not self._at("PUNCT", ";"):
                    if self._cur().line > tok.line and self._at("IDENT"):
                        break
                    self._next()
                self._eat("PUNCT", ";")
                return None

        expr = self.parse_expression()
        self._eat("PUNCT", ";")
        return ExprStmt(expr)

    def _parse_var_decl(self, stop_at_in_of: bool = False) -> VarDeclStmt:
        self._next()  # const / let / var
        bindings: List[VarBinding] = []
        while not self._at("EOF"):
            if self._at("PUNCT", "{"):
                destr = self._parse_object_destructure()
                init = None
                if self._eat("OP", "="):
                    init = self.parse_assignment()
                bindings.append(VarBinding(destructure=destr, init=init))
            elif self._at("PUNCT", "["):
                self._skip_balanced("[", "]")
                init = None
                if self._eat("OP", "="):
                    init = self.parse_assignment()
                bindings.append(VarBinding(init=init))
            elif self._at("IDENT"):
                name = self._next().value
                init = None
                if self._eat("OP", "="):
                    init = self.parse_assignment()
                bindings.append(VarBinding(name=name, init=init))
            else:
                break

            if stop_at_in_of and self._at("IDENT") and self._cur().value in ("in", "of"):
                break
            if not self._eat("PUNCT", ","):
                break
        if not stop_at_in_of:
            self._eat("PUNCT", ";")
        return VarDeclStmt(bindings)

    def _parse_object_destructure(self) -> List[Tuple[str, str]]:
        pairs: List[Tuple[str, str]] = []
        self._eat("PUNCT", "{")
        while not self._at("EOF") and not self._at("PUNCT", "}"):
            if self._eat("OP", "..."):
                if self._at("IDENT"):
                    self._next()
                self._eat("PUNCT", ",")
                continue
            if self._at("IDENT") or self._at("STRING"):
                key_tok = self._next()
                key = key_tok.value.strip("'\"") if key_tok.kind == "STRING" else key_tok.value
                alias = key
                if self._eat("PUNCT", ":"):
                    if self._at("IDENT"):
                        alias = self._next().value
                    elif self._at("PUNCT", "{"):
                        self._skip_balanced("{", "}")
                        alias = ""
                    elif self._at("PUNCT", "["):
                        self._skip_balanced("[", "]")
                        alias = ""
                if self._eat("OP", "="):
                    self.parse_assignment()
                if alias:
                    pairs.append((key, alias))
            else:
                self._next()
            self._eat("PUNCT", ",")
        self._eat("PUNCT", "}")
        return pairs

    def _parse_if(self) -> IfStmt:
        self._next()  # if
        test: Any = UnknownExprNode()
        if self._eat("PUNCT", "("):
            test = self.parse_expression()
            self._eat("PUNCT", ")")
        consequent = self.parse_statement()
        alternate = None
        if self._eat("IDENT", "else"):
            alternate = self.parse_statement()
        return IfStmt(test, consequent, alternate)

    def _parse_for(self) -> LoopStmt:
        self._next()  # for
        self._eat("IDENT", "await")
        init: Any = None
        test: Any = None
        update: Any = None
        if self._eat("PUNCT", "("):
            if not self._at("PUNCT", ";"):
                if self._at("IDENT") and self._cur().value in ("const", "let", "var"):
                    init = self._parse_var_decl(stop_at_in_of=True)
                else:
                    init = self.parse_expression()
            if self._at("IDENT") and self._cur().value in ("in", "of"):
                self._next()
                test = self.parse_expression()
                self._eat("PUNCT", ")")
            else:
                self._eat("PUNCT", ";")
                if not self._at("PUNCT", ";") and not self._at("PUNCT", ")"):
                    test = self.parse_expression()
                self._eat("PUNCT", ";")
                if not self._at("PUNCT", ")"):
                    update = self.parse_expression()
                self._eat("PUNCT", ")")
        body = self.parse_statement()
        return LoopStmt(init=init, test=test, update=update, body=body)

    def _parse_while(self) -> LoopStmt:
        self._next()  # while
        test: Any = UnknownExprNode()
        if self._eat("PUNCT", "("):
            test = self.parse_expression()
            self._eat("PUNCT", ")")
        body = self.parse_statement()
        return LoopStmt(test=test, body=body)

    def _parse_do_while(self) -> LoopStmt:
        self._next()  # do
        body = self.parse_statement()
        test: Any = None
        if self._eat("IDENT", "while"):
            if self._eat("PUNCT", "("):
                test = self.parse_expression()
                self._eat("PUNCT", ")")
        self._eat("PUNCT", ";")
        return LoopStmt(test=test, body=body)

    def _parse_switch(self) -> SwitchStmt:
        self._next()  # switch
        disc: Any = UnknownExprNode()
        if self._eat("PUNCT", "("):
            disc = self.parse_expression()
            self._eat("PUNCT", ")")
        cases: List[Any] = []
        if self._eat("PUNCT", "{"):
            while not self._at("EOF") and not self._at("PUNCT", "}"):
                if self._eat("IDENT", "case"):
                    self.parse_expression()
                    self._eat("PUNCT", ":")
                elif self._eat("IDENT", "default"):
                    self._eat("PUNCT", ":")
                else:
                    before = self.pos
                    st = self.parse_statement()
                    if st is not None:
                        cases.append(st)
                    if self.pos == before:
                        self._next()
            self._eat("PUNCT", "}")
        return SwitchStmt(disc, cases)

    def _parse_try(self) -> TryStmt:
        self._next()  # try
        try_block = self.parse_block()
        catch_param: Optional[str] = None
        catch_block = None
        finally_block = None
        if self._eat("IDENT", "catch"):
            if self._eat("PUNCT", "("):
                if self._at("IDENT"):
                    catch_param = self._next().value
                while not self._at("EOF") and not self._at("PUNCT", ")"):
                    self._next()
                self._eat("PUNCT", ")")
            catch_block = self.parse_block()
        if self._eat("IDENT", "finally"):
            finally_block = self.parse_block()
        return TryStmt(try_block, catch_param, catch_block, finally_block)

    def _parse_class_stmt(self) -> BlockStmt:
        self._next()  # class
        if self._at("IDENT"):
            self._next()
        if self._eat("IDENT", "extends"):
            self.parse_postfix()
        stmts: List[Any] = []
        if self._eat("PUNCT", "{"):
            while not self._at("EOF") and not self._at("PUNCT", "}"):
                before = self.pos
                if self._at("IDENT") and self._cur().value in ("static", "async", "get", "set"):
                    self._next()
                if self._at("IDENT") or self._at("STRING"):
                    mname = self._next().value
                    if self._at("PUNCT", "("):
                        params = self._parse_param_list()
                        body = self.parse_block().statements
                        stmts.append(ExprStmt(FunctionExprNode(params=params, body=body, name=mname)))
                        continue
                if self._pos_stuck(before):
                    self._next()
            self._eat("PUNCT", "}")
        return BlockStmt(stmts)

    def _pos_stuck(self, before: int) -> bool:
        return self.pos == before

    # --- Expressions ---

    def parse_expression(self) -> Any:
        first = self.parse_assignment()
        if not self._at("PUNCT", ","):
            return first
        exprs = [first]
        while self._eat("PUNCT", ","):
            exprs.append(self.parse_assignment())
        return SeqExprNode(exprs)

    def parse_assignment(self) -> Any:
        left = self.parse_ternary()
        tok = self._cur()
        if tok.kind == "OP" and tok.value in _ASSIGN_OPS:
            op = self._next().value
            right = self.parse_assignment()
            return AssignExprNode(target=left, op=op, value=right)
        return left

    def parse_ternary(self) -> Any:
        expr = self.parse_logical_or()
        if self._eat("PUNCT", "?"):
            consequent = self.parse_assignment()
            self._eat("PUNCT", ":")
            alternate = self.parse_assignment()
            return TernaryExprNode(expr, consequent, alternate)
        return expr

    def parse_logical_or(self) -> Any:
        left = self.parse_logical_and()
        while self._cur().kind == "OP" and self._cur().value in ("||", "??"):
            op = self._next().value
            right = self.parse_logical_and()
            left = BinaryExprNode(op, left, right)
        return left

    def parse_logical_and(self) -> Any:
        left = self.parse_bitwise()
        while self._cur().kind == "OP" and self._cur().value == "&&":
            op = self._next().value
            right = self.parse_bitwise()
            left = BinaryExprNode(op, left, right)
        return left

    def parse_bitwise(self) -> Any:
        left = self.parse_equality()
        while self._cur().kind == "OP" and self._cur().value in ("|", "^", "&"):
            op = self._next().value
            right = self.parse_equality()
            left = BinaryExprNode(op, left, right)
        return left

    def parse_equality(self) -> Any:
        left = self.parse_relational()
        while self._cur().kind == "OP" and self._cur().value in ("==", "!=", "===", "!=="):
            op = self._next().value
            right = self.parse_relational()
            left = BinaryExprNode(op, left, right)
        return left

    def parse_relational(self) -> Any:
        left = self.parse_shift()
        while (
            (self._cur().kind == "OP" and self._cur().value in ("<", "<=", ">", ">="))
            or (self._cur().kind == "IDENT" and self._cur().value in ("in", "instanceof"))
        ):
            op = self._next().value
            right = self.parse_shift()
            left = BinaryExprNode(op, left, right)
        return left

    def parse_shift(self) -> Any:
        left = self.parse_additive()
        while self._cur().kind == "OP" and self._cur().value in ("<<", ">>", ">>>"):
            op = self._next().value
            right = self.parse_additive()
            left = BinaryExprNode(op, left, right)
        return left

    def parse_additive(self) -> Any:
        left = self.parse_multiplicative()
        while self._cur().kind == "OP" and self._cur().value in ("+", "-"):
            op = self._next().value
            right = self.parse_multiplicative()
            left = BinaryExprNode(op, left, right)
        return left

    def parse_multiplicative(self) -> Any:
        left = self.parse_unary()
        while self._cur().kind == "OP" and self._cur().value in ("*", "/", "%", "**"):
            op = self._next().value
            right = self.parse_unary()
            left = BinaryExprNode(op, left, right)
        return left

    def parse_unary(self) -> Any:
        tok = self._cur()
        if tok.kind == "OP" and tok.value in ("-", "+", "!", "~", "++", "--"):
            op = self._next().value
            return UnaryExprNode(op, self.parse_unary())
        if tok.kind == "IDENT" and tok.value in ("typeof", "void", "delete", "await"):
            op = self._next().value
            return UnaryExprNode(op, self.parse_unary())
        return self.parse_postfix()

    def parse_postfix(self) -> Any:
        expr = self.parse_primary()
        while True:
            if self._eat("PUNCT", ".") or self._eat("OP", "?."):
                if self._at("IDENT"):
                    prop = self._next().value
                    expr = MemberExprNode(expr, prop, computed=False)
                elif self._at("PUNCT", "("):
                    args = self._parse_arg_list()
                    expr = CallExprNode(expr, args)
                elif self._at("PUNCT", "["):
                    self._next()
                    idx_expr = self.parse_expression()
                    self._eat("PUNCT", "]")
                    prop = idx_expr.raw.strip("'\"") if isinstance(idx_expr, LiteralNode) and idx_expr.js_type == "string" else ""
                    expr = MemberExprNode(expr, prop, computed=True)
                else:
                    break
            elif self._at("PUNCT", "["):
                self._next()
                idx_expr = self.parse_expression()
                self._eat("PUNCT", "]")
                prop = idx_expr.raw.strip("'\"") if isinstance(idx_expr, LiteralNode) and idx_expr.js_type == "string" else ""
                expr = MemberExprNode(expr, prop, computed=True)
            elif self._at("PUNCT", "("):
                args = self._parse_arg_list()
                expr = CallExprNode(expr, args)
            elif self._cur().kind == "OP" and self._cur().value in ("++", "--"):
                op = self._next().value
                expr = UnaryExprNode(op, expr)
            else:
                break
        return expr

    def _parse_arg_list(self) -> List[Any]:
        args: List[Any] = []
        self._eat("PUNCT", "(")
        while not self._at("EOF") and not self._at("PUNCT", ")"):
            before = self.pos
            self._eat("OP", "...")
            args.append(self.parse_assignment())
            if not self._eat("PUNCT", ","):
                break
            if self.pos == before:
                self._next()
        self._eat("PUNCT", ")")
        return args

    def _parse_param_list(self) -> List[str]:
        params: List[str] = []
        self._eat("PUNCT", "(")
        while not self._at("EOF") and not self._at("PUNCT", ")"):
            before = self.pos
            self._eat("OP", "...")
            if self._at("IDENT"):
                params.append(self._next().value)
            elif self._at("PUNCT", "{"):
                for _, alias in self._parse_object_destructure():
                    params.append(alias)
            elif self._at("PUNCT", "["):
                self._skip_balanced("[", "]")
            if self._eat("OP", "="):
                self.parse_assignment()
            if not self._eat("PUNCT", ","):
                break
            if self.pos == before:
                self._next()
        self._eat("PUNCT", ")")
        return params

    def _is_parenthesized_arrow(self) -> bool:
        """Lookahead to distinguish `(a, b) => ...` from `(a || b)`."""
        if not self._at("PUNCT", "("):
            return False
        depth = 0
        idx = self.pos
        while idx < self.n:
            tok = self.tokens[idx]
            if tok.kind == "PUNCT" and tok.value == "(":
                depth += 1
            elif tok.kind == "PUNCT" and tok.value == ")":
                depth -= 1
                if depth == 0:
                    nxt = self.tokens[idx + 1] if idx + 1 < self.n else None
                    return bool(nxt and nxt.kind == "OP" and nxt.value == "=>")
            elif tok.kind == "EOF":
                return False
            idx += 1
        return False

    def _parse_arrow_body(self, params: List[str]) -> FunctionExprNode:
        self._eat("OP", "=>")
        if self._at("PUNCT", "{"):
            body = self.parse_block().statements
        else:
            body = [ReturnStmt(self.parse_assignment())]
        return FunctionExprNode(params=params, body=body)

    def _parse_function_expr(self) -> FunctionExprNode:
        self._eat("IDENT", "async")
        self._eat("IDENT", "function")
        self._eat("OP", "*")
        name = self._next().value if self._at("IDENT") else None
        params = self._parse_param_list()
        body = self.parse_block().statements
        return FunctionExprNode(params=params, body=body, name=name)

    def parse_primary(self) -> Any:
        tok = self._cur()

        if tok.kind == "NUMBER":
            self._next()
            return LiteralNode("number", tok.value)
        if tok.kind == "STRING":
            self._next()
            return LiteralNode("string", tok.value)
        if tok.kind == "TEMPLATE":
            self._next()
            return LiteralNode("string", tok.value)
        if tok.kind == "REGEX":
            self._next()
            return LiteralNode("regex", tok.value)

        if tok.kind == "IDENT":
            if tok.value in ("true", "false"):
                self._next()
                return LiteralNode("boolean", tok.value)
            if tok.value == "null":
                self._next()
                return LiteralNode("null", tok.value)
            if tok.value == "undefined":
                self._next()
                return LiteralNode("undefined", tok.value)
            if tok.value == "function":
                return self._parse_function_expr()
            if tok.value == "async":
                nxt = self._cur(1)
                if nxt.kind == "IDENT" and nxt.value == "function":
                    return self._parse_function_expr()
                if nxt.kind == "PUNCT" and nxt.value == "(":
                    saved = self.pos
                    self._next()
                    if self._is_parenthesized_arrow():
                        params = self._parse_param_list()
                        return self._parse_arrow_body(params)
                    self.pos = saved
                if nxt.kind == "IDENT" and self._cur(2).kind == "OP" and self._cur(2).value == "=>":
                    self._next()
                    p = self._next().value
                    return self._parse_arrow_body([p])
            if tok.value == "new":
                self._next()
                callee = self.parse_primary()
                while self._eat("PUNCT", "."):
                    if self._at("IDENT"):
                        callee = MemberExprNode(callee, self._next().value)
                args = self._parse_arg_list() if self._at("PUNCT", "(") else []
                return NewExprNode(callee, args)
            # Single-parameter arrow function: `x => ...`
            if self._cur(1).kind == "OP" and self._cur(1).value == "=>":
                param = self._next().value
                return self._parse_arrow_body([param])
            self._next()
            return IdentifierNode(tok.value)

        if tok.kind == "PUNCT" and tok.value == "(":
            if self._is_parenthesized_arrow():
                params = self._parse_param_list()
                return self._parse_arrow_body(params)
            self._next()
            expr = self.parse_expression()
            self._eat("PUNCT", ")")
            return expr

        if tok.kind == "PUNCT" and tok.value == "{":
            return self._parse_object_literal()

        if tok.kind == "PUNCT" and tok.value == "[":
            return self._parse_array_literal()

        # Unexpected token: consume safely so parser never stalls
        if tok.kind != "EOF":
            self._next()
        return UnknownExprNode()

    def _parse_object_literal(self) -> ObjectLiteralNode:
        self._eat("PUNCT", "{")
        props: Dict[str, Any] = {}
        methods: Dict[str, FunctionExprNode] = {}
        spreads: List[Any] = []

        while not self._at("EOF") and not self._at("PUNCT", "}"):
            before = self.pos

            if self._eat("OP", "..."):
                spreads.append(self.parse_assignment())
                self._eat("PUNCT", ",")
                continue

            # Optional method modifiers (`async`, `get`, `set`)
            if self._at("IDENT") and self._cur().value in ("async", "get", "set"):
                nxt = self._cur(1)
                if nxt.kind in ("IDENT", "STRING", "NUMBER") or (nxt.kind == "PUNCT" and nxt.value == "["):
                    self._next()

            key: Optional[str] = None
            if self._at("IDENT"):
                key = self._next().value
            elif self._at("STRING"):
                key = self._next().value.strip("'\"")
            elif self._at("NUMBER"):
                key = self._next().value
            elif self._at("PUNCT", "["):
                self._next()
                key_expr = self.parse_assignment()
                self._eat("PUNCT", "]")
                if isinstance(key_expr, LiteralNode) and key_expr.js_type == "string":
                    key = key_expr.raw.strip("'\"")

            if key is not None:
                if self._at("PUNCT", "("):
                    # Method shorthand: `init(state, engine) { ... }`
                    params = self._parse_param_list()
                    body = self.parse_block().statements
                    fn = FunctionExprNode(params=params, body=body, name=key)
                    methods[key] = fn
                    props[key] = fn
                elif self._eat("PUNCT", ":"):
                    val = self.parse_assignment()
                    props[key] = val
                    if isinstance(val, FunctionExprNode):
                        methods[key] = val
                else:
                    # ES6 shorthand property: `{ x, y }`
                    props[key] = IdentifierNode(key)

            self._eat("PUNCT", ",")
            if self.pos == before:
                self._next()

        self._eat("PUNCT", "}")
        return ObjectLiteralNode(properties=props, methods=methods, spreads=spreads)

    def _parse_array_literal(self) -> ArrayLiteralNode:
        self._eat("PUNCT", "[")
        elements: List[Any] = []
        while not self._at("EOF") and not self._at("PUNCT", "]"):
            before = self.pos
            if self._eat("PUNCT", ","):
                continue
            self._eat("OP", "...")
            elements.append(self.parse_assignment())
            self._eat("PUNCT", ",")
            if self.pos == before:
                self._next()
        self._eat("PUNCT", "]")
        return ArrayLiteralNode(elements=elements)


def parse_js_ast(source: str) -> List[Any]:
    """Tokenizes and parses raw JavaScript source into AST statements."""
    tokens = tokenize_js(source)
    return JSStateParser(tokens).parse_program()


# =============================================================================
# 3. Typed State-Tree Model & Scoped Collector
# =============================================================================

@dataclass
class PrimitiveType:
    name: str  # number | string | boolean | null | unknown


@dataclass
class ObjectType:
    fields: Dict[str, "TypeNode"] = field(default_factory=dict)


@dataclass
class ArrayType:
    element: Optional["TypeNode"] = None


@dataclass
class UnionType:
    members: List["TypeNode"] = field(default_factory=list)


TypeNode = Union[PrimitiveType, ObjectType, ArrayType, UnionType]

UNKNOWN_TYPE = PrimitiveType("unknown")
NUMBER_TYPE = PrimitiveType("number")
STRING_TYPE = PrimitiveType("string")
BOOLEAN_TYPE = PrimitiveType("boolean")
NULL_TYPE = PrimitiveType("null")


def merge_types(a: Optional[TypeNode], b: Optional[TypeNode]) -> TypeNode:
    """Deterministically merges two inferred TypeNodes without losing specificity."""
    if a is None:
        return b if b is not None else UNKNOWN_TYPE
    if b is None:
        return a

    if isinstance(a, PrimitiveType) and a.name == "unknown":
        return b
    if isinstance(b, PrimitiveType) and b.name == "unknown":
        return a

    if isinstance(a, PrimitiveType) and isinstance(b, PrimitiveType):
        if a.name == b.name:
            return a
        return _make_union([a, b])

    if isinstance(a, ObjectType) and isinstance(b, ObjectType):
        merged = dict(a.fields)
        for k, v in b.fields.items():
            merged[k] = merge_types(merged[k], v) if k in merged else v
        return ObjectType(merged)

    if isinstance(a, ArrayType) and isinstance(b, ArrayType):
        if a.element is None:
            return ArrayType(b.element)
        if b.element is None:
            return ArrayType(a.element)
        return ArrayType(merge_types(a.element, b.element))

    return _make_union([a, b])


def _flatten_union(nodes: Sequence[TypeNode]) -> List[TypeNode]:
    out: List[TypeNode] = []
    for node in nodes:
        if isinstance(node, UnionType):
            out.extend(_flatten_union(node.members))
        else:
            out.append(node)
    return out


def _make_union(nodes: Sequence[TypeNode]) -> TypeNode:
    flat = _flatten_union(nodes)
    primitives: Dict[str, PrimitiveType] = {}
    obj_acc: Optional[ObjectType] = None
    arr_acc: Optional[ArrayType] = None

    for item in flat:
        if isinstance(item, PrimitiveType):
            if item.name != "unknown":
                primitives[item.name] = item
        elif isinstance(item, ObjectType):
            obj_acc = merge_types(obj_acc, item) if obj_acc else item  # type: ignore[assignment]
        elif isinstance(item, ArrayType):
            arr_acc = merge_types(arr_acc, item) if arr_acc else item  # type: ignore[assignment]

    members: List[TypeNode] = []
    if obj_acc is not None:
        members.append(obj_acc)
    if arr_acc is not None:
        members.append(arr_acc)
    # Place non-null primitives first (alphabetical), null last
    for pname in sorted(k for k in primitives if k != "null"):
        members.append(primitives[pname])
    if "null" in primitives:
        members.append(primitives["null"])

    if not members:
        return UNKNOWN_TYPE
    if len(members) == 1:
        return members[0]
    return UnionType(members)


@dataclass
class _Scope:
    # local variable name -> state path tuple (e.g. `p` -> ("player",), `state` -> ())
    state_aliases: Dict[str, Tuple[str, ...]] = field(default_factory=dict)
    # local variable name -> inferred TypeNode (e.g. `plat` -> ObjectType(...))
    local_types: Dict[str, TypeNode] = field(default_factory=dict)
    # shadowed names that do NOT point to state
    shadowed: Set[str] = field(default_factory=set)


_ROOT_STATE_NAMES = frozenset({"state", "st"})
_ARRAY_MUTATORS = frozenset({"push", "unshift"})
_MATH_NUMBER_FUNCS = frozenset({
    "abs", "acos", "asin", "atan", "atan2", "ceil", "clz32", "cos", "exp",
    "floor", "fround", "hypot", "imul", "log", "log10", "log2", "max", "min",
    "pow", "random", "round", "sign", "sin", "sqrt", "tan", "trunc",
})


class StateTreeCollector:
    """
    Walks a parsed JS AST with lexical scoping to extract a typed `ObjectType` tree
    rooted at `StudioState`. Performs a lightweight 2-pass walk so `this.helper(...)`
    call-site argument types and earlier state assignments inform parameter types.
    """

    def __init__(self, initial_root: Optional[ObjectType] = None) -> None:
        self.root: ObjectType = initial_root if initial_root is not None else ObjectType()
        self.scopes: List[_Scope] = [_Scope()]
        self._method_param_types: Dict[str, Dict[int, TypeNode]] = {}

    def collect(self, stmts: List[Any]) -> ObjectType:
        # Pass 1: discover state bindings, aliases, and `this.<method>(...)` argument types
        self.scopes = [_Scope()]
        self._walk_stmts(stmts)
        # Pass 2: refine inferred field types using discovered state & method parameter types
        self.scopes = [_Scope()]
        self._walk_stmts(stmts)
        return self.root

    def _push_scope(self) -> _Scope:
        sc = _Scope()
        self.scopes.append(sc)
        return sc

    def _pop_scope(self) -> None:
        if len(self.scopes) > 1:
            self.scopes.pop()

    def _bind_state_alias(self, name: str, path: Tuple[str, ...]) -> None:
        sc = self.scopes[-1]
        sc.shadowed.discard(name)
        sc.state_aliases[name] = path

    def _bind_local_type(self, name: str, typ: TypeNode) -> None:
        sc = self.scopes[-1]
        sc.state_aliases.pop(name, None)
        sc.shadowed.add(name)
        existing = sc.local_types.get(name)
        sc.local_types[name] = merge_types(existing, typ)

    def _shadow_name(self, name: str) -> None:
        sc = self.scopes[-1]
        sc.state_aliases.pop(name, None)
        sc.shadowed.add(name)

    def _lookup_state_alias(self, name: str) -> Optional[Tuple[str, ...]]:
        for sc in reversed(self.scopes):
            if name in sc.state_aliases:
                return sc.state_aliases[name]
            if name in sc.shadowed:
                return None
        if name in _ROOT_STATE_NAMES:
            return ()
        return None

    def _lookup_local_type(self, name: str) -> Optional[TypeNode]:
        for sc in reversed(self.scopes):
            if name in sc.local_types:
                return sc.local_types[name]
            if name in sc.state_aliases:
                return self._get_type_at_path(sc.state_aliases[name])
        return None

    def _get_type_at_path(self, path: Tuple[str, ...]) -> Optional[TypeNode]:
        node: TypeNode = self.root
        for seg in path:
            if isinstance(node, ObjectType) and seg in node.fields:
                node = node.fields[seg]
            else:
                return None
        return node

    def _set_type_at_path(self, path: Tuple[str, ...], typ: TypeNode) -> None:
        if not path:
            if isinstance(typ, ObjectType):
                self.root = merge_types(self.root, typ)  # type: ignore[assignment]
            return
        cur = self.root
        for idx, seg in enumerate(path[:-1]):
            existing = cur.fields.get(seg)
            # Writing `.length = N` on an existing array does not convert it into a plain object
            if idx == len(path) - 2 and path[-1] == "length" and isinstance(existing, ArrayType):
                return
            if isinstance(existing, ObjectType):
                cur = existing
            elif isinstance(existing, UnionType):
                if idx == len(path) - 2 and path[-1] == "length" and any(isinstance(m, ArrayType) for m in existing.members):
                    return
                obj_member = next((m for m in existing.members if isinstance(m, ObjectType)), None)
                if obj_member is None:
                    obj_member = ObjectType()
                    cur.fields[seg] = merge_types(existing, obj_member)
                cur = obj_member
            else:
                nxt = ObjectType()
                cur.fields[seg] = nxt
                cur = nxt
        leaf = path[-1]
        if leaf in cur.fields:
            cur.fields[leaf] = merge_types(cur.fields[leaf], typ)
        else:
            cur.fields[leaf] = typ

    def _resolve_state_path(self, node: Any) -> Optional[Tuple[str, ...]]:
        """Resolves an expression like `p.x`, `state.world.lattice`, or `(w.bulkheads || (w.bulkheads = []))` to a state path."""
        if isinstance(node, IdentifierNode):
            return self._lookup_state_alias(node.name)

        if isinstance(node, MemberExprNode):
            if node.computed and not node.prop:
                return None
            # Recognize `window.StudioEngine.state` or `engine.state`
            chain = self._extract_ident_chain(node)
            if chain == ("window", "StudioEngine", "state") or chain == ("StudioEngine", "state") or chain == ("engine", "state"):
                return ()
            base = self._resolve_state_path(node.obj)
            if base is not None and node.prop:
                return base + (node.prop,)
            return None

        if isinstance(node, BinaryExprNode) and node.op in ("||", "??"):
            # Guarded push pattern emitted by `_sanitize_code`: `(w.bulkheads || (w.bulkheads = [])).push(...)`
            left_path = self._resolve_state_path(node.left)
            if left_path is not None:
                return left_path
            if isinstance(node.right, AssignExprNode):
                return self._resolve_state_path(node.right.target)

        if isinstance(node, AssignExprNode):
            return self._resolve_state_path(node.target)

        return None

    def _extract_ident_chain(self, node: Any) -> Optional[Tuple[str, ...]]:
        if isinstance(node, IdentifierNode):
            return (node.name,)
        if isinstance(node, MemberExprNode) and not node.computed and node.prop:
            base = self._extract_ident_chain(node.obj)
            if base is not None:
                return base + (node.prop,)
        return None

    def _infer_type(self, node: Any) -> TypeNode:
        if node is None or isinstance(node, UnknownExprNode):
            return UNKNOWN_TYPE

        if isinstance(node, LiteralNode):
            if node.js_type in ("number", "string", "boolean", "null"):
                return PrimitiveType(node.js_type)
            return UNKNOWN_TYPE

        if isinstance(node, ObjectLiteralNode):
            fields: Dict[str, TypeNode] = {}
            for k, v in node.properties.items():
                if isinstance(v, FunctionExprNode):
                    continue
                fields[k] = self._infer_type(v)
            return ObjectType(fields)

        if isinstance(node, ArrayLiteralNode):
            elem_type: Optional[TypeNode] = None
            for el in node.elements:
                inferred = self._infer_type(el)
                elem_type = merge_types(elem_type, inferred) if elem_type is not None else inferred
            return ArrayType(elem_type)

        if isinstance(node, IdentifierNode):
            st_path = self._lookup_state_alias(node.name)
            if st_path is not None:
                return self._get_type_at_path(st_path) or UNKNOWN_TYPE
            return self._lookup_local_type(node.name) or UNKNOWN_TYPE

        if isinstance(node, MemberExprNode):
            if not node.computed and node.prop == "length":
                return NUMBER_TYPE
            st_path = self._resolve_state_path(node)
            if st_path is not None:
                return self._get_type_at_path(st_path) or UNKNOWN_TYPE
            # Check member access on a typed local object (e.g. `pane.y`, `b.w`)
            if isinstance(node.obj, IdentifierNode):
                lt = self._lookup_local_type(node.obj.name)
                if isinstance(lt, ObjectType) and node.prop in lt.fields:
                    return lt.fields[node.prop]
            return UNKNOWN_TYPE

        if isinstance(node, UnaryExprNode):
            if node.op in ("-", "+", "~", "++", "--"):
                return NUMBER_TYPE
            if node.op == "!":
                return BOOLEAN_TYPE
            if node.op == "typeof":
                return STRING_TYPE
            return UNKNOWN_TYPE

        if isinstance(node, BinaryExprNode):
            if node.op in ("||", "??"):
                # Classic default initializer: `w.palette = w.palette || { ... }`
                lt = self._infer_type(node.left)
                rt = self._infer_type(node.right)
                if isinstance(lt, PrimitiveType) and lt.name in ("unknown", "null"):
                    return rt
                if isinstance(rt, PrimitiveType) and rt.name in ("unknown", "null"):
                    return lt
                return merge_types(lt, rt)
            if node.op == "&&":
                return self._infer_type(node.right)
            if node.op in ("==", "!=", "===", "!==", "<", "<=", ">", ">=", "in", "instanceof"):
                return BOOLEAN_TYPE
            if node.op in ("-", "*", "/", "%", "**", "<<", ">>", ">>>", "&", "|", "^"):
                return NUMBER_TYPE
            if node.op == "+":
                lt = self._infer_type(node.left)
                rt = self._infer_type(node.right)
                if (isinstance(lt, PrimitiveType) and lt.name == "string") or (
                    isinstance(rt, PrimitiveType) and rt.name == "string"
                ):
                    return STRING_TYPE
                if (isinstance(lt, PrimitiveType) and lt.name == "number") or (
                    isinstance(rt, PrimitiveType) and rt.name == "number"
                ):
                    return NUMBER_TYPE
                return UNKNOWN_TYPE
            return UNKNOWN_TYPE

        if isinstance(node, TernaryExprNode):
            return merge_types(self._infer_type(node.consequent), self._infer_type(node.alternate))

        if isinstance(node, AssignExprNode):
            return self._infer_type(node.value)

        if isinstance(node, CallExprNode):
            chain = self._extract_ident_chain(node.callee)
            if chain:
                if len(chain) == 2 and chain[0] == "Math" and chain[1] in _MATH_NUMBER_FUNCS:
                    return NUMBER_TYPE
                if chain in (("Number",), ("parseInt",), ("parseFloat",), ("Date", "now"), ("performance", "now")):
                    return NUMBER_TYPE
                if chain in (("String",),):
                    return STRING_TYPE
                if chain in (("Boolean",), ("Array", "isArray")):
                    return BOOLEAN_TYPE
            return UNKNOWN_TYPE

        return UNKNOWN_TYPE

    def _walk_stmts(self, stmts: List[Any]) -> None:
        for st in stmts:
            self._walk_stmt(st)

    def _walk_stmt(self, stmt: Any) -> None:
        if stmt is None:
            return
        if isinstance(stmt, BlockStmt):
            self._push_scope()
            self._walk_stmts(stmt.statements)
            self._pop_scope()
        elif isinstance(stmt, VarDeclStmt):
            for b in stmt.bindings:
                if b.init is not None:
                    self._walk_expr(b.init)
                if b.destructure is not None and b.init is not None:
                    base_path = self._resolve_state_path(b.init)
                    for prop_key, local_alias in b.destructure:
                        if base_path is not None:
                            self._bind_state_alias(local_alias, base_path + (prop_key,))
                        else:
                            self._shadow_name(local_alias)
                elif b.name is not None:
                    if b.init is not None:
                        st_path = self._resolve_state_path(b.init)
                        # Only bind as state alias if the initializer is directly a state/sub-object reference
                        # (not a primitive/call expression like `const camX = w.cameraX || 0`)
                        if st_path is not None and isinstance(b.init, (IdentifierNode, MemberExprNode)):
                            self._bind_state_alias(b.name, st_path)
                        else:
                            self._bind_local_type(b.name, self._infer_type(b.init))
                    else:
                        self._shadow_name(b.name)
        elif isinstance(stmt, ExprStmt):
            self._walk_expr(stmt.expr)
        elif isinstance(stmt, IfStmt):
            self._walk_expr(stmt.test)
            self._walk_stmt(stmt.consequent)
            if stmt.alternate is not None:
                self._walk_stmt(stmt.alternate)
        elif isinstance(stmt, LoopStmt):
            self._push_scope()
            if isinstance(stmt.init, VarDeclStmt):
                self._walk_stmt(stmt.init)
            elif stmt.init is not None:
                self._walk_expr(stmt.init)
            if stmt.test is not None:
                self._walk_expr(stmt.test)
            if stmt.update is not None:
                self._walk_expr(stmt.update)
            self._walk_stmt(stmt.body)
            self._pop_scope()
        elif isinstance(stmt, TryStmt):
            self._walk_stmt(stmt.try_block)
            if stmt.catch_block is not None:
                self._push_scope()
                if stmt.catch_param:
                    self._shadow_name(stmt.catch_param)
                self._walk_stmt(stmt.catch_block)
                self._pop_scope()
            if stmt.finally_block is not None:
                self._walk_stmt(stmt.finally_block)
        elif isinstance(stmt, SwitchStmt):
            self._walk_expr(stmt.discriminant)
            self._walk_stmts(stmt.cases)
        elif isinstance(stmt, ReturnStmt):
            if stmt.argument is not None:
                self._walk_expr(stmt.argument)

    def _walk_function(self, fn: FunctionExprNode, method_name: Optional[str] = None) -> None:
        self._push_scope()
        known_params = self._method_param_types.get(method_name or fn.name or "", {})
        for idx, pname in enumerate(fn.params):
            if pname in _ROOT_STATE_NAMES:
                self._bind_state_alias(pname, ())
            else:
                self._shadow_name(pname)
                if idx in known_params:
                    self._bind_local_type(pname, known_params[idx])
        self._walk_stmts(fn.body)
        self._pop_scope()

    def _walk_expr(self, expr: Any) -> None:
        if expr is None or isinstance(expr, (LiteralNode, IdentifierNode, UnknownExprNode)):
            return

        if isinstance(expr, SeqExprNode):
            for sub in expr.expressions:
                self._walk_expr(sub)
            return

        if isinstance(expr, FunctionExprNode):
            self._walk_function(expr)
            return

        if isinstance(expr, ObjectLiteralNode):
            for s in expr.spreads:
                self._walk_expr(s)
            for k, v in expr.properties.items():
                if isinstance(v, FunctionExprNode):
                    self._walk_function(v, method_name=k)
                else:
                    self._walk_expr(v)
            return

        if isinstance(expr, ArrayLiteralNode):
            for el in expr.elements:
                self._walk_expr(el)
            return

        if isinstance(expr, AssignExprNode):
            self._walk_expr(expr.value)
            target_path = self._resolve_state_path(expr.target)
            if target_path is not None:
                if expr.op == "=":
                    inferred = self._infer_assignment_rhs(target_path, expr.value)
                    self._set_type_at_path(target_path, inferred)
                elif expr.op in ("||=", "??="):
                    inferred = self._infer_type(expr.value)
                    self._set_type_at_path(target_path, inferred)
                elif expr.op in ("-=", "*=", "/=", "%=", "**="):
                    self._set_type_at_path(target_path, NUMBER_TYPE)
                elif expr.op == "+=":
                    rhs_t = self._infer_type(expr.value)
                    if isinstance(rhs_t, PrimitiveType) and rhs_t.name == "string":
                        self._set_type_at_path(target_path, STRING_TYPE)
                    else:
                        self._set_type_at_path(target_path, NUMBER_TYPE)
            else:
                self._walk_expr(expr.target)
            return

        if isinstance(expr, CallExprNode):
            self._walk_expr(expr.callee)
            for arg in expr.args:
                self._walk_expr(arg)

            # Record `this.<method>(args...)` argument types for sibling method inference
            if isinstance(expr.callee, MemberExprNode) and not expr.callee.computed:
                if isinstance(expr.callee.obj, IdentifierNode) and expr.callee.obj.name == "this":
                    mname = expr.callee.prop
                    bucket = self._method_param_types.setdefault(mname, {})
                    for idx, arg in enumerate(expr.args):
                        arg_t = self._infer_type(arg)
                        if not (isinstance(arg_t, PrimitiveType) and arg_t.name == "unknown"):
                            bucket[idx] = merge_types(bucket.get(idx), arg_t)

                # Capture `.push(...)` / `.unshift(...)` array element shapes on state paths
                if expr.callee.prop in _ARRAY_MUTATORS:
                    arr_path = self._resolve_state_path(expr.callee.obj)
                    if arr_path is not None:
                        elem_acc: Optional[TypeNode] = None
                        for arg in expr.args:
                            arg_t = self._infer_type(arg)
                            elem_acc = merge_types(elem_acc, arg_t) if elem_acc is not None else arg_t
                        self._set_type_at_path(arr_path, ArrayType(elem_acc))
            return

        if isinstance(expr, MemberExprNode):
            self._walk_expr(expr.obj)
            return

        if isinstance(expr, UnaryExprNode):
            self._walk_expr(expr.operand)
            if expr.op in ("++", "--"):
                tpath = self._resolve_state_path(expr.operand)
                if tpath is not None:
                    self._set_type_at_path(tpath, NUMBER_TYPE)
            return

        if isinstance(expr, BinaryExprNode):
            self._walk_expr(expr.left)
            self._walk_expr(expr.right)
            return

        if isinstance(expr, TernaryExprNode):
            self._walk_expr(expr.test)
            self._walk_expr(expr.consequent)
            self._walk_expr(expr.alternate)
            return

        if isinstance(expr, NewExprNode):
            self._walk_expr(expr.callee)
            for arg in expr.args:
                self._walk_expr(arg)
            return

    def _infer_assignment_rhs(self, target_path: Tuple[str, ...], value: Any) -> TypeNode:
        # Special-case `w.foo = w.foo || <default>` and `w.foo = w.foo ?? <default>`
        if isinstance(value, BinaryExprNode) and value.op in ("||", "??"):
            left_path = self._resolve_state_path(value.left)
            if left_path == target_path:
                return self._infer_type(value.right)
        return self._infer_type(value)


# =============================================================================
# 4. Deterministic TypeScript `state.d.ts` Emitter & Public Compiler API
# =============================================================================

_IDENT_RE = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")

SHARED_ENGINE_ALIASES_NOTE = (
    "// Shared Engine Array Aliases & Sync Invariants:\n"
    "//   state.world.lasers === state.world.bullets === state.world.projectiles\n"
    "//   state.world.asteroids === state.world.rocks === state.world.obstacles === state.world.hazards\n"
    "//   state.world.loot === state.world.items === state.world.drops\n"
    "//   state.player.health <-> state.player.shields (bidirectional sync)"
)


def _format_prop_key(key: str) -> str:
    return key if _IDENT_RE.match(key) else f'"{key}"'


def _format_type_inline(node: TypeNode, depth: int = 0, max_depth: int = 4) -> str:
    if isinstance(node, PrimitiveType):
        return node.name
    if isinstance(node, ArrayType):
        if node.element is None:
            return "unknown[]"
        if isinstance(node.element, PrimitiveType):
            return f"{node.element.name}[]"
        inner = _format_type_inline(node.element, depth + 1, max_depth)
        return f"Array<{inner}>"
    if isinstance(node, ObjectType):
        if not node.fields or depth >= max_depth:
            return "Record<string, unknown>"
        parts = [
            f"{_format_prop_key(k)}: {_format_type_inline(v, depth + 1, max_depth)}"
            for k, v in sorted(node.fields.items())
        ]
        return "{ " + "; ".join(parts) + " }"
    if isinstance(node, UnionType):
        parts = [_format_type_inline(m, depth, max_depth) for m in node.members]
        return " | ".join(parts)
    return "unknown"


def _format_type_block(node: TypeNode, indent: int = 2, depth: int = 0, max_depth: int = 4) -> str:
    if isinstance(node, ObjectType):
        if not node.fields or depth >= max_depth:
            return "Record<string, unknown>"
        pad = " " * indent
        close_pad = " " * max(0, indent - 2)
        lines = ["{"]
        for k, v in sorted(node.fields.items()):
            rendered = (
                _format_type_block(v, indent + 2, depth + 1, max_depth)
                if isinstance(v, ObjectType) and v.fields and depth + 1 < max_depth
                else _format_type_inline(v, depth + 1, max_depth)
            )
            lines.append(f"{pad}{_format_prop_key(k)}: {rendered};")
        lines.append(f"{close_pad}}}")
        return "\n".join(lines)
    return _format_type_inline(node, depth, max_depth)


def emit_state_dts(
    root: ObjectType,
    sources: Optional[Sequence[str]] = None,
    include_shared_aliases: bool = True,
) -> str:
    """Renders a compiled `ObjectType` state tree as a deterministic `state.d.ts` contract."""
    header_lines = ["// Auto-compiled Deterministic State Contract (Studio v11.5 AST Compiler)"]
    if sources:
        header_lines.append(f"// Sources: {', '.join(sources)}")

    body_lines = ["interface StudioState {"]
    for key in sorted(root.fields.keys()):
        val = root.fields[key]
        rendered = _format_type_block(val, indent=4, depth=0, max_depth=4)
        body_lines.append(f"  {_format_prop_key(key)}: {rendered};")
    body_lines.append("}")

    sections = ["\n".join(header_lines), "\n".join(body_lines)]
    if include_shared_aliases:
        sections.append(SHARED_ENGINE_ALIASES_NOTE)
    return "\n".join(sections)


@dataclass
class CompiledStateContract:
    root: ObjectType
    dts: str
    sources: List[str] = field(default_factory=list)
    used_fallback: bool = False


class StateTreeCompiler:
    """
    High-level entry point for compiling JavaScript milestone plugins into a deterministic
    TypeScript `state.d.ts` contract.
    """

    @staticmethod
    def compile_source(
        js_source: str,
        source_name: str = "milestone_v0_1_0.js",
        include_shared_aliases: bool = True,
    ) -> CompiledStateContract:
        try:
            stmts = parse_js_ast(js_source)
            collector = StateTreeCollector()
            root = collector.collect(stmts)
            if root.fields:
                dts = emit_state_dts(root, sources=[source_name], include_shared_aliases=include_shared_aliases)
                return CompiledStateContract(root=root, dts=dts, sources=[source_name], used_fallback=False)
        except Exception as exc:
            logger.warning(f"[StateTreeCompiler] AST compile fallback triggered for {source_name}: {exc}")

        return StateTreeCompiler._fallback_compile(js_source, source_name, include_shared_aliases)

    @staticmethod
    def compile_files(
        files: Sequence[Path],
        include_shared_aliases: bool = True,
    ) -> CompiledStateContract:
        existing = [Path(f) for f in files if Path(f).exists()]
        if not existing:
            empty = ObjectType()
            dts = emit_state_dts(empty, sources=[], include_shared_aliases=include_shared_aliases)
            return CompiledStateContract(root=empty, dts=dts, sources=[], used_fallback=True)

        merged_root = ObjectType()
        source_names: List[str] = []
        used_fallback = False

        for fpath in existing:
            code = fpath.read_text(encoding="utf-8")
            source_names.append(fpath.name)
            try:
                stmts = parse_js_ast(code)
                collector = StateTreeCollector(initial_root=merged_root)
                merged_root = collector.collect(stmts)
            except Exception as exc:
                logger.warning(f"[StateTreeCompiler] AST parse failed on {fpath.name}, skipping to fallback: {exc}")
                used_fallback = True

        if not merged_root.fields:
            base_code = existing[0].read_text(encoding="utf-8")
            return StateTreeCompiler._fallback_compile(base_code, existing[0].name, include_shared_aliases)

        dts = emit_state_dts(merged_root, sources=source_names, include_shared_aliases=include_shared_aliases)
        return CompiledStateContract(root=merged_root, dts=dts, sources=source_names, used_fallback=used_fallback)

    @staticmethod
    def _fallback_compile(
        js_source: str,
        source_name: str,
        include_shared_aliases: bool = True,
    ) -> CompiledStateContract:
        """
        Safe token-based fallback for unusual legacy files where no `state.*` AST assignments
        were discovered: scans only non-comment/non-string tokens for `state.<prop>` references.
        """
        root = ObjectType()
        try:
            tokens = tokenize_js(js_source)
            for idx in range(len(tokens) - 2):
                t0, t1, t2 = tokens[idx], tokens[idx + 1], tokens[idx + 2]
                if t0.kind == "IDENT" and t0.value in _ROOT_STATE_NAMES and t1.kind == "PUNCT" and t1.value == "." and t2.kind == "IDENT":
                    prop = t2.value
                    if idx + 4 < len(tokens) and tokens[idx + 3].kind == "PUNCT" and tokens[idx + 3].value == "." and tokens[idx + 4].kind == "IDENT":
                        sub = tokens[idx + 4].value
                        obj = root.fields.get(prop)
                        if not isinstance(obj, ObjectType):
                            obj = ObjectType()
                            root.fields[prop] = obj
                        obj.fields.setdefault(sub, UNKNOWN_TYPE)
                    else:
                        root.fields.setdefault(prop, UNKNOWN_TYPE)
        except Exception:
            pass

        dts = emit_state_dts(root, sources=[f"{source_name} (fallback)"], include_shared_aliases=include_shared_aliases)
        return CompiledStateContract(root=root, dts=dts, sources=[source_name], used_fallback=True)


def compile_js_to_dts(
    js_source: str,
    source_name: str = "milestone_v0_1_0.js",
    include_shared_aliases: bool = True,
) -> str:
    """Convenience helper compiling a single JS source string directly into `state.d.ts`."""
    return StateTreeCompiler.compile_source(
        js_source,
        source_name=source_name,
        include_shared_aliases=include_shared_aliases,
    ).dts


def compile_workspace_state_contract(
    workspace_root: Path,
    include_extensions: bool = True,
) -> str:
    """
    Compiles `web_client/js/milestone_v0_1_0.js` (and optionally merges additive property
    extensions from subsequent `milestone_*.js` plugins) into a prompt-ready `state.d.ts` block.
    """
    js_dir = Path(workspace_root) / "web_client" / "js"
    v1_file = js_dir / "milestone_v0_1_0.js"
    if not v1_file.exists():
        return "Foundational v0.1.0 milestone: establish clean properties on state.player and state.world."

    files: List[Path] = [v1_file]
    if include_extensions and js_dir.exists():
        for candidate in sorted(js_dir.glob("milestone_*.js")):
            if candidate != v1_file:
                files.append(candidate)

    compiled = StateTreeCompiler.compile_files(files, include_shared_aliases=True)
    return (
        "LOCKED STUDIO STATE CONTRACT (`state.d.ts` — YOU MUST REUSE THESE EXACT PROPERTY NAMES & TYPES):\n"
        "```ts\n"
        f"{compiled.dts}\n"
        "```"
    )
