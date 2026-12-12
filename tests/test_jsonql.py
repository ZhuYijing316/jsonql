import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from jsonql import query, Query, parse, tokenize, QueryError, ParseError, get_path

DATA = {
    "users": [
        {"name": "Ann", "age": 30, "city": "NY", "score": 90},
        {"name": "Bob", "age": 20, "city": "LA", "score": 70},
        {"name": "Cid", "age": 25, "city": "NY", "score": 85},
        {"name": "Dee", "age": 35, "city": "SF", "score": 60},
    ],
    "meta": {"total": 4},
}


class LexerTests(unittest.TestCase):
    def test_tokenize(self):
        toks = tokenize("SELECT a FROM b WHERE x >= 2")
        vals = [t.value for t in toks]
        self.assertIn("SELECT", vals)
        self.assertIn(">=", vals)
        self.assertEqual(vals[-1], "")

    def test_string_escapes(self):
        toks = tokenize("'a\\nb'")
        self.assertEqual(toks[0].value, "a\nb")


class ParserTests(unittest.TestCase):
    def test_parse_select(self):
        ast = parse("SELECT a, b FROM t WHERE a > 1")
        self.assertEqual(ast["type"], "select")
        self.assertEqual(len(ast["fields"]), 2)
        self.assertEqual(ast["from"]["parts"], ["t"])

    def test_parse_error(self):
        with self.assertRaises(ParseError):
            parse("SELECT FROM")
        with self.assertRaises(ParseError):
            parse("SELECT a FROM t WHERE")


class QueryTests(unittest.TestCase):
    def test_select_all(self):
        out = query("SELECT * FROM users", DATA)
        self.assertEqual(len(out), 4)
        self.assertEqual(out[0]["name"], "Ann")

    def test_projection(self):
        out = query("SELECT name, age FROM users", DATA)
        self.assertEqual(set(out[0].keys()), {"name", "age"})

    def test_where(self):
        out = query("SELECT name FROM users WHERE age >= 25", DATA)
        self.assertEqual([r["name"] for r in out], ["Ann", "Cid", "Dee"])

    def test_where_and_or(self):
        out = query("SELECT name FROM users WHERE city == 'NY' AND age > 20", DATA)
        self.assertEqual([r["name"] for r in out], ["Ann", "Cid"])
        out = query("SELECT name FROM users WHERE age < 22 OR age > 30", DATA)
        self.assertEqual([r["name"] for r in out], ["Bob", "Dee"])

    def test_where_not(self):
        out = query("SELECT name FROM users WHERE NOT city == 'NY'", DATA)
        self.assertEqual([r["name"] for r in out], ["Bob", "Dee"])

    def test_arithmetic_and_alias(self):
        out = query("SELECT age + 5 AS next FROM users LIMIT 1", DATA)
        self.assertEqual(out[0]["next"], 35)

    def test_order_limit(self):
        out = query("SELECT name, age FROM users ORDER BY age DESC LIMIT 2", DATA)
        self.assertEqual([r["name"] for r in out], ["Dee", "Ann"])

    def test_group_aggregate(self):
        out = query("SELECT city, COUNT AS n, AVG(score) AS avg FROM users GROUP BY city", DATA)
        by_city = {r["city"]: r for r in out}
        self.assertEqual(by_city["NY"]["n"], 2)
        self.assertAlmostEqual(by_city["NY"]["avg"], 87.5)
        self.assertEqual(by_city["LA"]["n"], 1)

    def test_functions(self):
        out = query("SELECT LOWER(name) AS low, ABS(age - 30) AS d FROM users LIMIT 1", DATA)
        self.assertEqual(out[0]["low"], "ann")
        self.assertEqual(out[0]["d"], 0)

    def test_in_operator(self):
        out = query("SELECT name FROM users WHERE city IN ['NY', 'SF']", DATA)
        self.assertEqual(len(out), 3)

    def test_contains_operator(self):
        out = query("SELECT name FROM users WHERE name ~= 'n'", DATA)
        self.assertEqual([r["name"] for r in out], ["Ann"])  # only Ann contains 'n'

    def test_get_path(self):
        self.assertEqual(get_path({"a": {"b": 1}}, ["a", "b"]), 1)
        self.assertEqual(get_path({"xs": [{"v": 1}, {"v": 2}]}, ["xs", "v"]), [1, 2])

    def test_compiled_query_reuse(self):
        q = Query("SELECT name FROM users WHERE age > 22")
        r1 = q.execute(DATA)
        r2 = q.execute(DATA)
        self.assertEqual(r1, r2)

    def test_error_bad_query(self):
        with self.assertRaises(QueryError):
            Query("SELEC a FROM b")
        with self.assertRaises(QueryError):
            query("SELECT UNKNOWN(a) FROM users", DATA)


if __name__ == "__main__":
    unittest.main(verbosity=2)
