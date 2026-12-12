# jsonql

A tiny SQL-like query language for JSON data — pure Python, zero dependencies.

## 用途

给一批 JSON 数据做筛选、投影、排序、分组聚合时，手写列表推导容易出错且难维护。jsonql 提供类 SQL 语法 `SELECT ... FROM ... WHERE ... GROUP BY ... ORDER BY ... LIMIT ...`，把词法分析、递归下降解析、AST 求值器完整实现了一遍，可以直接查询嵌套结构。

## 支持的语法

```sql
SELECT name, age FROM users WHERE age >= 25 ORDER BY age DESC LIMIT 10
SELECT city, COUNT AS n, AVG(score) AS avg FROM users GROUP BY city
SELECT name FROM users WHERE city IN ['NY', 'SF'] AND NOT age < 20
SELECT LOWER(name) AS low, age + 5 AS next FROM users
```

- **投影** — 字段、路径（嵌套用 `.`）、`*`、算术表达式、别名 `AS`
- **过滤** — `== != > < >= <= IN ~=`（包含）、`AND OR NOT`、括号
- **聚合** — `COUNT SUM AVG MIN MAX LEN LOWER UPPER ABS`
- **分组排序** — `GROUP BY` 多字段、`ORDER BY ASC/DESC`、`LIMIT`
- **嵌套数据** — `FROM users.scores`、`users.*.name` 通配路径

## 示例

```python
from jsonql import query, Query

data = {"users": [
    {"name": "Ann", "age": 30, "city": "NY"},
    {"name": "Bob", "age": 20, "city": "LA"},
]}
query("SELECT name FROM users WHERE age > 25", data)
# [{'name': 'Ann'}]

q = Query("SELECT city, COUNT AS n FROM users GROUP BY city")
q.execute(data)  # 可复用编译结果查询不同数据
```

## 架构

```
text -> Lexer -> Token 流 -> Parser -> AST -> Engine(求值/执行) -> 结果
```

- `lexer.py` — 关键字、数字、字符串、操作符、标点
- `parser.py` — 递归下降，产出 select/compare/call/path 等 AST 节点
- `engine.py` — 路径解析、表达式求值、聚合、分组、排序、执行器

## 测试

```bash
python -m unittest discover -s tests -v   # 18 tests
```

MIT License.
