---
title: "任务依赖别靠手排顺序：用拓扑排序检测环并生成执行计划"
date: 2027-01-04
category: automation
tags: [automation, dag, 拓扑排序, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 任务依赖别靠手排顺序：用拓扑排序检测环并生成执行计划

## 真实痛点

自动化脚本一多，任务之间就有了先后关系：先拉数据再清洗、先构建再测试再部署、先迁移表结构再回填数据。靠人把步骤排成一列，加一个新任务就要重新想顺序；更怕的是配置里不小心写成 `a` 依赖 `b`、`b` 又依赖 `a`，或者依赖了一个拼错的任务名，跑到一半才报错。把依赖关系写成图，启动前先校验并算出执行顺序，就能把这类问题挡在运行前。

## 核心原理

- **`normalize(deps)`**：把 `{任务: [依赖...]}` 规范成集合，并检查每个依赖都已在图里声明；有未知依赖直接抛 `DependencyError`，消息里列出拼错的任务名。
- **`topological_order(deps)`**：Kahn 算法。先算每个任务的入度（依赖数量），入度为 0 的任务放进最小堆，每次弹出字典序最小的任务追加到结果，并把它的下游入度减一，减到 0 就入堆。最小堆保证同层任务按名称排序，顺序确定、可复现。如果最终结果数量少于任务总数，说明剩下的任务互相依赖，抛 `DependencyError` 并列出剩余任务。
- **`find_cycle(deps)`**：深度优先搜索记录 `visiting` 状态，遇到正在访问的节点就沿当前栈截出具体环路径，例如 `["a", "b", "c", "a"]`；无环返回 `None`。报错时能直接告诉人环在哪里。
- **`execution_levels(deps)`**：按层输出 `[[无依赖任务], [第二层任务], ...]`。同一层任务互不依赖可以并行，层与层之间必须串行；层内同样按名称排序，有环抛 `DependencyError`。

## 完整可运行代码

保存为 `task_dag.py`，要求 Python 3.11+，只使用标准库。测试覆盖链式依赖、独立任务排序与空图、菱形依赖、未知依赖报错、环检测、自依赖、环路径输出、无环返回 `None`、分层并行计划和分层时的环报错。

~~~bash
python -m unittest -v task_dag
~~~

完整代码如下：

~~~python
"""任务依赖图：拓扑排序、环检测与分层执行计划。"""

import heapq


class DependencyError(ValueError):
    """依赖图不合法：未知任务或存在循环依赖。"""


def normalize(deps):
    graph = {task: set(requires) for task, requires in deps.items()}
    for task, requires in graph.items():
        unknown = requires - graph.keys()
        if unknown:
            raise DependencyError(
                f"task {task!r} depends on unknown tasks: {sorted(unknown)}"
            )
    return graph


def _build_graph(deps):
    graph = normalize(deps)
    indegree = {task: len(requires) for task, requires in graph.items()}
    dependents = {task: set() for task in graph}
    for task, requires in graph.items():
        for dep in requires:
            dependents[dep].add(task)
    return graph, indegree, dependents


def topological_order(deps):
    graph, indegree, dependents = _build_graph(deps)
    heap = [task for task, degree in indegree.items() if degree == 0]
    heapq.heapify(heap)
    order = []
    while heap:
        task = heapq.heappop(heap)
        order.append(task)
        for dependent in sorted(dependents[task]):
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                heapq.heappush(heap, dependent)
    if len(order) != len(graph):
        remaining = sorted(task for task, degree in indegree.items() if degree > 0)
        raise DependencyError(f"dependency cycle detected among: {remaining}")
    return order


def find_cycle(deps):
    graph = normalize(deps)
    state = {}
    stack = []

    def visit(task):
        state[task] = "visiting"
        stack.append(task)
        for dep in sorted(graph[task]):
            if state.get(dep) == "visiting":
                start = stack.index(dep)
                return stack[start:] + [dep]
            if state.get(dep) is None:
                cycle = visit(dep)
                if cycle:
                    return cycle
        stack.pop()
        state[task] = "done"
        return None

    for task in sorted(graph):
        if state.get(task) is None:
            cycle = visit(task)
            if cycle:
                return cycle
    return None


def execution_levels(deps):
    graph, indegree, dependents = _build_graph(deps)
    levels = []
    current = sorted(task for task, degree in indegree.items() if degree == 0)
    seen = 0
    while current:
        levels.append(current)
        seen += len(current)
        next_level = []
        for task in current:
            for dependent in dependents[task]:
                indegree[dependent] -= 1
                if indegree[dependent] == 0:
                    next_level.append(dependent)
        current = sorted(next_level)
    if seen != len(graph):
        raise DependencyError("dependency cycle detected")
    return levels


if __name__ == "__main__":
    import unittest

    class TaskDagTest(unittest.TestCase):
        def test_simple_chain(self):
            deps = {"build": [], "test": ["build"], "deploy": ["test"]}
            self.assertEqual(topological_order(deps), ["build", "test", "deploy"])

        def test_independent_tasks_sorted(self):
            self.assertEqual(topological_order({"b": [], "a": [], "c": []}), ["a", "b", "c"])
            self.assertEqual(topological_order({}), [])
            self.assertEqual(execution_levels({}), [])

        def test_diamond_order_respects_dependencies(self):
            deps = {"app": ["lib", "ui"], "lib": [], "ui": ["lib"]}
            self.assertEqual(topological_order(deps), ["lib", "ui", "app"])

        def test_unknown_dependency_raises(self):
            with self.assertRaises(DependencyError) as ctx:
                topological_order({"build": ["missing"]})
            self.assertIn("missing", str(ctx.exception))

        def test_cycle_detected_in_order(self):
            with self.assertRaises(DependencyError):
                topological_order({"a": ["b"], "b": ["a"]})

        def test_self_dependency_is_cycle(self):
            with self.assertRaises(DependencyError):
                topological_order({"a": ["a"]})

        def test_find_cycle_returns_path(self):
            cycle = find_cycle({"a": ["b"], "b": ["c"], "c": ["a"]})
            self.assertEqual(cycle, ["a", "b", "c", "a"])

        def test_find_cycle_none_for_acyclic(self):
            self.assertIsNone(find_cycle({"a": [], "b": ["a"]}))

        def test_execution_levels_groups_parallel_tasks(self):
            deps = {"a": [], "b": [], "c": ["a"], "d": ["a", "b"]}
            self.assertEqual(execution_levels(deps), [["a", "b"], ["c", "d"]])

        def test_execution_levels_cycle_raises(self):
            with self.assertRaises(DependencyError):
                execution_levels({"a": ["b"], "b": ["a"]})

    unittest.main()
~~~

## 工程思考

确定性顺序很重要。用普通队列时，同层任务的先后取决于字典遍历顺序，两次运行日志对不上，排查问题很麻烦；换成最小堆后同层按名称排序，结果稳定可复现。`execution_levels` 给的是并行计划：层内任务可以交给有界线程池同时跑，层与层之间用屏障等待，配合前面写过的批处理执行器就能实现“能并行的并行、该等待的等待”。

Python 3.9+ 标准库有 `graphlib.TopologicalSorter`，也能做拓扑排序和 `get_ready()` 分层；手写这版的好处是能直接给出具体环路径和确定的字典序，报错信息更适合运维看。启动前先跑一遍 `find_cycle()` 和 `topological_order()`，把未知依赖和环挡在任务开始之前，比执行到一半失败再回滚便宜得多。

依赖图还能扩展成执行器：某任务失败时跳过它的所有下游（但继续跑无关分支），或按文件哈希跳过没变化的任务做增量执行。这些都应该建在已经校验过的拓扑序上，而不是在每个任务里自己判断。

## 升级方向

可以从 YAML/JSON 读取任务定义、把 `execution_levels` 接到并行执行器、失败时跳过下游分支、按输入哈希做增量执行、把依赖图输出成 Mermaid 图，以及给每个任务记录耗时与状态生成运行报告。

## 参考资料

- [Wikipedia: Topological sorting](https://en.wikipedia.org/wiki/Topological_sorting)
- [Python heapq](https://docs.python.org/3/library/heapq.html)
- [Python graphlib.TopologicalSorter](https://docs.python.org/3/library/graphlib.html)
- [GNU Make Manual](https://www.gnu.org/software/make/manual/make.html)
