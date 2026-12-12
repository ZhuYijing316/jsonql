"""jsonql — a tiny SQL-like query language for JSON data.

    from jsonql import query
    data = {"users": [{"name": "Ann", "age": 30, "city": "NY"},
                      {"name": "Bob", "age": 20, "city": "LA"}]}
    query("SELECT name, age FROM users WHERE age >= 25", data)
    # [{'name': 'Ann', 'age': 30}]
"""
from .lexer import tokenize, Token, TokenType, LexError
from .parser import parse, Parser, ParseError
from .engine import Query, query, QueryError, get_path, eval_expr

__all__ = ["tokenize", "Token", "TokenType", "LexError",
           "parse", "Parser", "ParseError",
           "Query", "query", "QueryError", "get_path", "eval_expr"]
__version__ = "0.1.0"
