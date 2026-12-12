"""Tokenizer for the JSON query language."""
from dataclasses import dataclass
from enum import Enum, auto


class TokenType(Enum):
    IDENT = auto()
    NUMBER = auto()
    STRING = auto()
    OP = auto()
    DOT = auto()
    COMMA = auto()
    LPAREN = auto()
    RPAREN = auto()
    LBRACKET = auto()
    RBRACKET = auto()
    LBRACE = auto()
    RBRACE = auto()
    STAR = auto()
    EOF = auto()


@dataclass
class Token:
    type: TokenType
    value: str
    pos: int

    def __repr__(self):
        return f"Token({self.type.name}, {self.value!r})"


KEYWORDS = {"SELECT", "FROM", "WHERE", "GROUP", "BY", "ORDER", "ASC", "DESC",
            "LIMIT", "AS", "AND", "OR", "NOT", "IN", "TRUE", "FALSE", "NULL"}
# multi-char operators first
OPERATORS = ["==", "!=", ">=", "<=", ">", "<", "+", "-", "/", "=", "~="]


class LexError(ValueError):
    pass


def tokenize(text):
    tokens = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
            continue
        if c.isalpha() or c == "_":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word = text[i:j]
            if word.upper() in KEYWORDS:
                tokens.append(Token(TokenType.OP, word.upper(), i))
            else:
                tokens.append(Token(TokenType.IDENT, word, i))
            i = j
            continue
        if c.isdigit() or (c == "-" and i + 1 < n and text[i + 1].isdigit()):
            j = i + 1
            while j < n and (text[j].isdigit() or text[j] in ".eE+-"):
                # only allow sign after e/E
                if text[j] in "+-" and text[j - 1] not in "eE":
                    break
                j += 1
            tokens.append(Token(TokenType.NUMBER, text[i:j], i))
            i = j
            continue
        if c in "\"'":
            quote = c
            j = i + 1
            buf = []
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    nxt = text[j + 1]
                    buf.append({"n": "\n", "t": "\t"}.get(nxt, nxt))
                    j += 2
                elif text[j] == quote:
                    break
                else:
                    buf.append(text[j])
                    j += 1
            if j >= n:
                raise LexError(f"unterminated string at {i}")
            tokens.append(Token(TokenType.STRING, "".join(buf), i))
            i = j + 1
            continue
        if c == "*":
            tokens.append(Token(TokenType.STAR, "*", i)); i += 1; continue
        if c == ".":
            tokens.append(Token(TokenType.DOT, ".", i)); i += 1; continue
        if c == ",":
            tokens.append(Token(TokenType.COMMA, ",", i)); i += 1; continue
        if c == "(":
            tokens.append(Token(TokenType.LPAREN, "(", i)); i += 1; continue
        if c == ")":
            tokens.append(Token(TokenType.RPAREN, ")", i)); i += 1; continue
        if c == "[":
            tokens.append(Token(TokenType.LBRACKET, "[", i)); i += 1; continue
        if c == "]":
            tokens.append(Token(TokenType.RBRACKET, "]", i)); i += 1; continue
        if c == "{":
            tokens.append(Token(TokenType.LBRACE, "{", i)); i += 1; continue
        if c == "}":
            tokens.append(Token(TokenType.RBRACE, "}", i)); i += 1; continue
        matched = None
        for op in OPERATORS:
            if text.startswith(op, i):
                matched = op
                break
        if matched:
            tokens.append(Token(TokenType.OP, matched, i))
            i += len(matched)
            continue
        raise LexError(f"unexpected character {c!r} at {i}")
    tokens.append(Token(TokenType.EOF, "", n))
    return tokens
