"""Recursive-descent parser producing an AST of dicts."""
from .lexer import tokenize, Token, TokenType, LexError


class ParseError(ValueError):
    pass


class Parser:
    def __init__(self, text):
        self.tokens = tokenize(text)
        self.i = 0

    def peek(self, offset=0):
        return self.tokens[min(self.i + offset, len(self.tokens) - 1)]

    def at(self, value):
        t = self.peek()
        return t.value == value or (t.type == TokenType.OP and t.value == value)

    def eat(self, value=None):
        t = self.peek()
        if value is not None and t.value != value:
            raise ParseError(f"expected {value!r}, got {t.value!r} at {t.pos}")
        self.i += 1
        return t

    def expect_type(self, *types):
        t = self.peek()
        if t.type not in types:
            raise ParseError(f"unexpected token {t.value!r} at {t.pos}")
        self.i += 1
        return t

    # ---- grammar --------------------------------------------------------
    def parse(self):
        ast = self.parse_select()
        if self.peek().type != TokenType.EOF:
            raise ParseError(f"trailing token {self.peek().value!r}")
        return ast

    def parse_select(self):
        self.eat("SELECT")
        fields = self.parse_field_list()
        ast = {"type": "select", "fields": fields, "from": None,
               "where": None, "group_by": [], "order_by": [], "limit": None}
        if self.at("FROM"):
            self.eat("FROM")
            ast["from"] = self.parse_path()
        if self.at("WHERE"):
            self.eat("WHERE")
            ast["where"] = self.parse_or()
        if self.at("GROUP"):
            self.eat("GROUP"); self.eat("BY")
            ast["group_by"] = [self.parse_path() for _ in range(1)]
            while self.at(","):
                self.eat(",")
                ast["group_by"].append(self.parse_path())
        if self.at("ORDER"):
            self.eat("ORDER"); self.eat("BY")
            while True:
                path = self.parse_path()
                direction = "ASC"
                if self.at("ASC"):
                    self.eat("ASC")
                elif self.at("DESC"):
                    self.eat("DESC"); direction = "DESC"
                ast["order_by"].append((path, direction))
                if not self.at(","):
                    break
                self.eat(",")
        if self.at("LIMIT"):
            self.eat("LIMIT")
            ast["limit"] = int(self.expect_type(TokenType.NUMBER).value)
        return ast

    def parse_field_list(self):
        fields = [self.parse_field()]
        while self.at(","):
            self.eat(",")
            fields.append(self.parse_field())
        return fields

    def parse_field(self):
        if self.peek().type == TokenType.STAR:
            self.eat("*")
            return {"type": "star"}
        expr = self.parse_or()
        alias = None
        if self.at("AS"):
            self.eat("AS")
            alias = self.expect_type(TokenType.IDENT).value
        elif self.peek().type == TokenType.IDENT and not self._expr_terminal():
            alias = self.expect_type(TokenType.IDENT).value
        return {"type": "field", "expr": expr, "alias": alias}

    def _expr_terminal(self):
        v = self.peek().value
        return v in ("FROM", "WHERE", "GROUP", "ORDER", "LIMIT", ",", ")")

    def parse_or(self):
        node = self.parse_and()
        while self.at("OR"):
            self.eat("OR")
            node = {"type": "or", "left": node, "right": self.parse_and()}
        return node

    def parse_and(self):
        node = self.parse_comparison()
        while self.at("AND"):
            self.eat("AND")
            node = {"type": "and", "left": node, "right": self.parse_comparison()}
        return node

    def parse_comparison(self):
        if self.at("NOT"):
            self.eat("NOT")
            return {"type": "not", "expr": self.parse_comparison()}
        node = self.parse_additive()
        ops = ("==", "!=", ">=", "<=", ">", "<", "=", "IN", "~=")
        if any(self.at(op) for op in ops):
            op = self.eat().value
            if op == "=":
                op = "=="
            if op == "IN":
                right = self.parse_primary()
                return {"type": "compare", "op": op, "left": node, "right": right}
            return {"type": "compare", "op": op, "left": node,
                    "right": self.parse_additive()}
        return node

    def parse_additive(self):
        node = self.parse_primary()
        while self.at("+") or self.at("-"):
            op = self.eat().value
            node = {"type": "arith", "op": op, "left": node,
                    "right": self.parse_primary()}
        return node

    def parse_primary(self):
        t = self.peek()
        if t.type == TokenType.NUMBER:
            self.eat()
            v = t.value
            return {"type": "literal", "value": float(v) if "." in v else int(v)}
        if t.type == TokenType.STRING:
            self.eat()
            return {"type": "literal", "value": t.value}
        if t.value == "TRUE":
            self.eat(); return {"type": "literal", "value": True}
        if t.value == "FALSE":
            self.eat(); return {"type": "literal", "value": False}
        if t.value == "NULL":
            self.eat(); return {"type": "literal", "value": None}
        if self.at("("):
            self.eat("(")
            expr = self.parse_or()
            self.eat(")")
            return expr
        # function call or path
        if self.peek().type in (TokenType.IDENT, TokenType.STAR):
            if self.peek(1).type == TokenType.LPAREN:
                name = self.eat().value
                self.eat("(")
                args = []
                if not self.at(")"):
                    args.append(self.parse_or())
                    while self.at(","):
                        self.eat(",")
                        args.append(self.parse_or())
                self.eat(")")
                return {"type": "call", "name": name.upper(), "args": args}
            # Bare aggregate name like COUNT (without parentheses).
            names = {"COUNT", "SUM", "AVG", "MIN", "MAX", "LEN"}
            if t.value.upper() in names and self.peek(1).type != TokenType.DOT:
                self.eat()
                return {"type": "call", "name": t.value.upper(), "args": []}
            return {"type": "path", "parts": self.parse_path_parts()}
        if self.at("["):
            self.eat("[")
            items = []
            if not self.at("]"):
                items.append(self.parse_or())
                while self.at(","):
                    self.eat(",")
                    items.append(self.parse_or())
            self.eat("]")
            return {"type": "list", "items": items}
        raise ParseError(f"unexpected token {t.value!r} at {t.pos}")

    def parse_path(self):
        return {"type": "path", "parts": self.parse_path_parts()}

    def parse_path_parts(self):
        parts = []
        # permit leading field named like keyword? require IDENT or STAR
        if self.peek().type == TokenType.STAR:
            parts.append("*")
            self.eat("*")
        else:
            parts.append(self.expect_type(TokenType.IDENT).value)
        while self.at("."):
            self.eat(".")
            parts.append(self.expect_type(TokenType.IDENT, TokenType.STAR).value)
        return parts


def parse(text):
    return Parser(text).parse()
