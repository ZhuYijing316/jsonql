"""AST evaluator and query executor over Python dict/list data."""
from collections import defaultdict
from .parser import parse, ParseError
from .lexer import LexError


class QueryError(ValueError):
    pass


# ---- path resolution ----------------------------------------------------
def get_path(obj, parts):
    """Resolve a dotted path; '*' expands over dict values or list items."""
    cur = [obj]
    for part in parts:
        nxt = []
        for item in cur:
            if part == "*":
                if isinstance(item, dict):
                    nxt.extend(item.values())
                elif isinstance(item, list):
                    nxt.extend(item)
            elif isinstance(item, dict):
                if part in item:
                    nxt.append(item[part])
            elif isinstance(item, list):
                for sub in item:
                    if isinstance(sub, dict) and part in sub:
                        nxt.append(sub[part])
        cur = nxt
    return cur[0] if len(cur) == 1 else cur


def row_get(row, parts):
    """Get a scalar from one row; lists (from *) are joined for comparisons."""
    v = get_path(row, parts)
    return v


# ---- expression evaluation ---------------------------------------------
def eval_expr(node, row, ctx=None):
    t = node["type"]
    if t == "literal":
        return node["value"]
    if t == "path":
        return row_get(row, node["parts"])
    if t == "star":
        return row
    if t == "list":
        return [eval_expr(x, row, ctx) for x in node["items"]]
    if t == "and":
        return bool(eval_expr(node["left"], row, ctx)) and bool(eval_expr(node["right"], row, ctx))
    if t == "or":
        return bool(eval_expr(node["left"], row, ctx)) or bool(eval_expr(node["right"], row, ctx))
    if t == "not":
        return not bool(eval_expr(node["expr"], row, ctx))
    if t == "arith":
        a, b = eval_expr(node["left"], row, ctx), eval_expr(node["right"], row, ctx)
        try:
            return a + b if node["op"] == "+" else a - b
        except TypeError:
            return None
    if t == "compare":
        a = eval_expr(node["left"], row, ctx)
        b = eval_expr(node["right"], row, ctx)
        return _compare(a, b, node["op"])
    if t == "call":
        args = [eval_expr(a, row, ctx) for a in node["args"]]
        return _call(node["name"], args, row, ctx)
    raise QueryError(f"unknown expression node: {t}")


def _compare(a, b, op):
    if isinstance(a, list) and not isinstance(b, list):
        return any(_compare(x, b, op) for x in a)
    if isinstance(b, list) and not isinstance(a, list):
        return any(_compare(a, x, op) for x in b)
    try:
        if op == "==": return a == b
        if op == "!=": return a != b
        if op == ">": return a > b
        if op == "<": return a < b
        if op == ">=": return a >= b
        if op == "<=": return a <= b
        if op == "IN": return a in b
        if op == "~=": return str(b) in str(a)
    except TypeError:
        return False
    return False


def _call(name, args, row, ctx):
    if name == "COUNT":
        if args and isinstance(args[0], list):
            return len(args[0])
        return 1 if args else 0
    if name == "LEN":
        return len(args[0]) if args and hasattr(args[0], "__len__") else 0
    if name == "SUM":
        vals = args[0] if args and isinstance(args[0], list) else args
        return sum(v for v in vals if isinstance(v, (int, float)))
    if name == "AVG":
        vals = args[0] if args and isinstance(args[0], list) else args
        nums = [v for v in vals if isinstance(v, (int, float))]
        return sum(nums) / len(nums) if nums else None
    if name == "MIN":
        vals = args[0] if args and isinstance(args[0], list) else args
        return min(vals) if vals else None
    if name == "MAX":
        vals = args[0] if args and isinstance(args[0], list) else args
        return max(vals) if vals else None
    if name == "LOWER":
        return str(args[0]).lower() if args else ""
    if name == "UPPER":
        return str(args[0]).upper() if args else ""
    if name == "ABS":
        return abs(args[0]) if args else 0
    if name == "CONTAINS":
        return str(args[1]) in str(args[0]) if len(args) >= 2 else False
    raise QueryError(f"unknown function: {name}")


# ---- executor -----------------------------------------------------------
class Query:
    """A compiled query that can be executed against different datasets."""

    def __init__(self, text):
        self.text = text
        try:
            self.ast = parse(text)
        except (ParseError, LexError) as e:
            raise QueryError(str(e)) from e

    def execute(self, data):
        ast = self.ast
        rows = self._source(data, ast["from"])
        if ast["where"] is not None:
            rows = [r for r in rows if eval_expr(ast["where"], r)]
        # grouping / aggregation
        if ast["group_by"]:
            groups = defaultdict(list)
            for row in rows:
                key = tuple(str(eval_expr(p, row)) for p in ast["group_by"])
                groups[key].append(row)
            out = []
            for key, grow in groups.items():
                ctxrow = grow[0]
                out.append(self._project(ctxrow, ast["fields"], group=grow, key=key))
            rows_out = out
        else:
            rows_out = [self._project(r, ast["fields"]) for r in rows]
        # projection may have produced list-valued cells; keep as rows
        if ast["order_by"]:
            for path, direction in reversed(ast["order_by"]):
                rows_out.sort(key=lambda r: _sort_key(eval_expr(path, r)),
                              reverse=(direction == "DESC"))
        if ast["limit"] is not None:
            rows_out = rows_out[:ast["limit"]]
        return rows_out

    def _source(self, data, from_ast):
        if from_ast is None:
            return [data] if isinstance(data, dict) else list(data)
        parts = from_ast["parts"]
        value = get_path(data, parts)
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]
        if isinstance(value, dict):
            return [value]
        return []

    def _project(self, row, fields, group=None, key=None):
        if len(fields) == 1 and fields[0]["type"] == "star":
            return dict(row)
        out = {}
        for f in fields:
            if f["type"] == "star":
                out.update(row)
                continue
            name = f["alias"] or _expr_name(f["expr"])
            if group is not None:
                val = eval_expr(f["expr"], row, ctx=group)
                # aggregate functions need the whole group: re-evaluate with list
                val = _eval_group(f["expr"], group, row)
            else:
                val = eval_expr(f["expr"], row)
            out[name] = val
        return out


def _eval_group(node, group, row):
    t = node["type"]
    if t == "call":
        name = node["name"]
        if name == "COUNT":
            return len(group)
        if name in ("SUM", "AVG", "MIN", "MAX"):
            path = None
            if node["args"] and node["args"][0]["type"] == "path":
                path = node["args"][0]["parts"]
            vals = [eval_expr({"type": "path", "parts": path}, r) for r in group] if path else []
            nums = [v for v in vals if isinstance(v, (int, float))]
            if name == "SUM": return sum(nums)
            if name == "AVG": return sum(nums) / len(nums) if nums else None
            if name == "MIN": return min(vals) if vals else None
            if name == "MAX": return max(vals) if vals else None
    return eval_expr(node, row)


def _expr_name(node):
    t = node["type"]
    if t == "path":
        return node["parts"][-1]
    if t == "call":
        return node["name"].lower()
    if t == "literal":
        return "value"
    return "expr"


def _sort_key(v):
    if v is None:
        return (0, "")
    if isinstance(v, (int, float)):
        return (1, v)
    return (2, str(v))


def query(text, data):
    """One-shot helper: compile and execute a query."""
    return Query(text).execute(data)
