---
title: "对象 ID 不是权限：用 owner_id 把每次数据库读取绑定到当前用户"
date: 2026-11-04
category: security
tags: [security, idor, authorization, multi-tenant, sqlite]
difficulty: intermediate
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Web 应用对象级授权实践"
---

# 对象 ID 不是权限：用 owner_id 把每次数据库读取绑定到当前用户

> 补档说明：本文归档日期为 2026-11-04；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

多租户应用常把资源 ID 放在 URL 中，例如 `/tasks/101`。登录用户把 101 改成 102，如果后端只按主键查询，就可能读到其他人的任务、订单或文件。这类问题通常称为 IDOR（不安全的直接对象引用）。把整数 ID 换成 UUID 只能降低猜测难度，不能代替授权；只要攻击者拿到别人的有效引用，缺少对象级检查仍然会越权。

## 核心原理

把身份与资源标识分开：`task_id` 来自请求，只表示“想访问哪个对象”；`owner_id` 必须来自服务端已经验证的登录身份，不能信任请求体、查询参数或隐藏表单字段。读取时把两者放进同一条 SQL 条件：`WHERE task_id = ? AND owner_id = ?`。数据库只返回当前用户拥有的记录，避免先查出对象、再由某个容易遗漏的分支补做检查。

示例用 SQLite 演示最小仓储层。它不实现登录、会话或 HTTP 服务；调用者必须把认证中间件确认的用户 ID 传入。找不到记录与记录属于其他用户时都返回 `None`，上层可统一映射为 404，减少资源是否存在的信息差异。参数使用占位符绑定，避免把输入拼进 SQL。

## 完整可运行代码

保存为 `object_access.py`。要求 Python 3.11 或更高版本，只使用标准库，无需安装依赖。运行演示和测试：

```bash
python object_access.py
python -m unittest -v object_access
```

代码内置五项测试，覆盖所有者读取、跨用户拒绝、缺失与越权结果一致、非法标识拒绝，以及精确主键查询。

```python
from __future__ import annotations

import sqlite3
import unittest
from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    task_id: int
    owner_id: int
    title: str


class TaskRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def get_for_owner(self, task_id: int, owner_id: int) -> Task | None:
        if type(task_id) is not int or task_id <= 0:
            raise ValueError("task_id must be a positive integer")
        if type(owner_id) is not int or owner_id <= 0:
            raise ValueError("owner_id must be a positive integer")

        row = self.connection.execute(
            """
            SELECT task_id, owner_id, title
            FROM tasks
            WHERE task_id = ? AND owner_id = ?
            """,
            (task_id, owner_id),
        ).fetchone()
        if row is None:
            return None
        return Task(task_id=row[0], owner_id=row[1], title=row[2])


def create_database() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.execute(
        """
        CREATE TABLE tasks (
            task_id INTEGER PRIMARY KEY,
            owner_id INTEGER NOT NULL,
            title TEXT NOT NULL
        )
        """
    )
    connection.executemany(
        "INSERT INTO tasks(task_id, owner_id, title) VALUES (?, ?, ?)",
        [
            (101, 1, "Alice's private task"),
            (202, 2, "Bob's private task"),
        ],
    )
    return connection


class AuthorizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = create_database()
        self.repository = TaskRepository(self.connection)

    def tearDown(self) -> None:
        self.connection.close()

    def test_owner_can_read_own_task(self) -> None:
        task = self.repository.get_for_owner(101, 1)
        self.assertEqual(task, Task(101, 1, "Alice's private task"))

    def test_other_owner_cannot_read_task(self) -> None:
        self.assertIsNone(self.repository.get_for_owner(101, 2))

    def test_missing_and_foreign_task_have_same_result(self) -> None:
        missing = self.repository.get_for_owner(999, 1)
        foreign = self.repository.get_for_owner(202, 1)
        self.assertIsNone(missing)
        self.assertIsNone(foreign)

    def test_rejects_invalid_identifiers(self) -> None:
        for task_id, owner_id in ((0, 1), (-1, 1), (True, 1), (1, 0), (1, "1")):
            with self.subTest(task_id=task_id, owner_id=owner_id):
                with self.assertRaises(ValueError):
                    self.repository.get_for_owner(task_id, owner_id)

    def test_query_returns_only_exact_primary_key(self) -> None:
        result = self.repository.get_for_owner(101, 1)
        self.assertEqual(result.title, "Alice's private task")


def main() -> None:
    connection = create_database()
    repository = TaskRepository(connection)
    print(repository.get_for_owner(101, 1))
    print(repository.get_for_owner(101, 2))
    connection.close()


if __name__ == "__main__":
    main()
```

## 工程思考

对象级授权不只发生在详情页。更新、删除、下载、导出、批量查询和后台任务都要检查资源归属；列表接口也不能先返回全量数据再在客户端过滤。对于团队共享、组织管理员或委托访问，应把规则扩展成明确的策略查询，而不是简单地把 `owner_id` 替换成客户端提交的 `tenant_id`。

统一返回 404 可以减少资源枚举线索，但不等于完整防护。仍需在服务端验证身份、限制请求速率、记录必要的授权失败审计，并避免日志泄露资源内容。数据库事务和并发更新也应纳入写操作的授权设计。特别注意：不要把“用户能看到按钮”当成授权，也不要只在前端隐藏其他租户的 ID。直接请求接口、重放旧请求或构造批量 ID 都能绕过界面限制。授权判断必须在每次服务端操作执行时重新完成；缓存命中、导出任务和异步队列消费者也不能跳过这一步。

## 升级方向

生产项目可以把“按当前用户范围查询”封装进 Repository 基类或 ORM Manager，并为每种资源建立跨租户负向测试。对批量操作，逐项验证所有资源都属于当前主体；对后台任务，持久化可信的发起者身份和授权范围。每新增一个资源入口，都应增加“用户 A 不能访问用户 B 资源”的回归用例。

## 参考资料

- [OWASP：Insecure Direct Object Reference Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Insecure_Direct_Object_Reference_Prevention_Cheat_Sheet.html)
- [Python：sqlite3 参数占位符](https://docs.python.org/3.11/library/sqlite3.html#how-to-use-placeholders-to-bind-values-in-sql-queries)
