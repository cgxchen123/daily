---
title: "配置对象别到处传 dict：dataclass 的不可变、校验与替换"
date: 2027-06-12
category: python
tags: [python, dataclasses, config]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 配置对象别到处传 dict：dataclass 的不可变、校验与替换

## 真实痛点

重试配置在代码里到处传：`{"max_attempts": 3, "base_delay_s": 0.5, "retry_on": [429, 500]}`——key 拼错没人拦，值传成 `0` 或 `-1` 到运行时才炸，某个函数顺手改了 dict 另一个函数看到的也变了。用 `dataclass` 把配置建模成类型：`@dataclass(frozen=True, slots=True)` 让实例不可变、省内存；`__post_init__` 集中校验；`dataclasses.replace` 生成修改后的新副本（同时重新校验）；`asdict`/`from_dict` 负责和 JSON 互转。本文以重试配置 `RetryConfig` 为例，把「不可变 + 校验 + 替换」这套模式讲清楚。

## 核心原理

- **`@dataclass(frozen=True, slots=True)`**：`frozen=True` 让属性赋值抛 `FrozenInstanceError`，实例可哈希（能进 set、当 dict key）；`slots=True` 不生成 `__dict__`，内存更省、还能防止手滑加不存在的属性。
- **`__post_init__` 校验**：
  - `max_attempts` 必须是非 `bool` 的 `int` 且 `>= 1`；
  - `base_delay_s` 必须是非 `bool` 的数值且 `> 0`；
  - `retry_on` 必须是非空 `tuple`，每个状态码是 `100..599` 的整数；直接传 list 会被拒绝（`from_dict` 负责把 JSON 的 list 转成 tuple）。
  - 不合法抛 `ConfigError`。
- **`with_overrides(config, **changes)`**：包装 `dataclasses.replace`——返回新实例，原实例不变；替换出来的值同样走 `__post_init__` 校验，`with_overrides(config, max_attempts=0)` 直接报错。
- **`from_dict(data)`**：未知 key 抛 `ConfigError`（把拼错的字段名挡在入口）；`retry_on` 为 list 时自动转 tuple；缺的字段用默认值。
- **`to_dict(config)`**：`asdict` 后把 `retry_on` 转成 list，方便写回 JSON。

## 完整可运行代码

保存为 `config_dataclass.py`，要求 Python 3.11+，只使用标准库。测试覆盖默认值与自定义值、frozen 赋值报错、slots 无 `__dict__`、`replace` 返回新实例且原实例不变、替换时重新校验、`max_attempts` 为 0/`True`/字符串报错、`base_delay_s` 为 0 或负数报错、`retry_on` 为空/状态码越界/传 list 报错、`from_dict` 合法与未知 key 报错、`to_dict` 往返、相等与可哈希，共 19 个用例。

~~~bash
python -m unittest -v config_dataclass
~~~

完整代码如下：

~~~python
"""An immutable, validated retry configuration built with dataclasses."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace


class ConfigError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class RetryConfig:
    max_attempts: int = 3
    base_delay_s: float = 0.5
    retry_on: tuple[int, ...] = (429, 500, 502, 503, 504)

    def __post_init__(self) -> None:
        if isinstance(self.max_attempts, bool) or not isinstance(self.max_attempts, int):
            raise ConfigError("max_attempts must be an integer")
        if self.max_attempts < 1:
            raise ConfigError("max_attempts must be at least 1")
        if isinstance(self.base_delay_s, bool) or not isinstance(self.base_delay_s, (int, float)):
            raise ConfigError("base_delay_s must be a number")
        if self.base_delay_s <= 0:
            raise ConfigError("base_delay_s must be positive")
        if not isinstance(self.retry_on, tuple) or not self.retry_on:
            raise ConfigError("retry_on must be a non-empty tuple")
        for status in self.retry_on:
            if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
                raise ConfigError(f"invalid HTTP status in retry_on: {status!r}")


def with_overrides(config: RetryConfig, **changes) -> RetryConfig:
    return replace(config, **changes)


def from_dict(data: dict) -> RetryConfig:
    allowed = {field.name for field in fields(RetryConfig)}
    unknown = set(data) - allowed
    if unknown:
        raise ConfigError(f"unknown config keys: {sorted(unknown)}")
    if "retry_on" in data and isinstance(data["retry_on"], list):
        data = {**data, "retry_on": tuple(data["retry_on"])}
    return RetryConfig(**data)


def to_dict(config: RetryConfig) -> dict:
    result = asdict(config)
    result["retry_on"] = list(result["retry_on"])
    return result


if __name__ == "__main__":
    import unittest
    from dataclasses import FrozenInstanceError

    class ConfigDataclassTests(unittest.TestCase):
        def test_defaults(self):
            config = RetryConfig()
            self.assertEqual(config.max_attempts, 3)
            self.assertEqual(config.base_delay_s, 0.5)
            self.assertEqual(config.retry_on, (429, 500, 502, 503, 504))

        def test_custom_values(self):
            config = RetryConfig(max_attempts=5, base_delay_s=1.0, retry_on=(500,))
            self.assertEqual(config.max_attempts, 5)
            self.assertEqual(config.retry_on, (500,))

        def test_frozen_assignment_raises(self):
            config = RetryConfig()
            with self.assertRaises(FrozenInstanceError):
                config.max_attempts = 10

        def test_slots_have_no_dict(self):
            config = RetryConfig()
            self.assertFalse(hasattr(config, "__dict__"))

        def test_replace_returns_new_instance(self):
            config = RetryConfig()
            updated = with_overrides(config, max_attempts=5)
            self.assertIsNot(updated, config)
            self.assertEqual(config.max_attempts, 3)
            self.assertEqual(updated.max_attempts, 5)

        def test_replace_revalidates(self):
            with self.assertRaises(ConfigError):
                with_overrides(RetryConfig(), max_attempts=0)

        def test_zero_max_attempts_raises(self):
            with self.assertRaises(ConfigError):
                RetryConfig(max_attempts=0)

        def test_bool_max_attempts_raises(self):
            with self.assertRaises(ConfigError):
                RetryConfig(max_attempts=True)

        def test_string_max_attempts_raises(self):
            with self.assertRaises(ConfigError):
                RetryConfig(max_attempts="3")

        def test_zero_base_delay_raises(self):
            with self.assertRaises(ConfigError):
                RetryConfig(base_delay_s=0)

        def test_negative_base_delay_raises(self):
            with self.assertRaises(ConfigError):
                RetryConfig(base_delay_s=-1.0)

        def test_empty_retry_on_raises(self):
            with self.assertRaises(ConfigError):
                RetryConfig(retry_on=())

        def test_status_too_low_raises(self):
            with self.assertRaises(ConfigError):
                RetryConfig(retry_on=(99,))

        def test_status_too_high_raises(self):
            with self.assertRaises(ConfigError):
                RetryConfig(retry_on=(600,))

        def test_list_retry_on_rejected_directly(self):
            with self.assertRaises(ConfigError):
                RetryConfig(retry_on=[500])

        def test_from_dict_valid(self):
            config = from_dict({"max_attempts": 2, "retry_on": [500, 503]})
            self.assertEqual(config.max_attempts, 2)
            self.assertEqual(config.retry_on, (500, 503))
            self.assertEqual(config.base_delay_s, 0.5)

        def test_from_dict_unknown_key_raises(self):
            with self.assertRaises(ConfigError):
                from_dict({"max_attempts": 2, "typo_field": 1})

        def test_to_dict_roundtrip(self):
            config = RetryConfig(max_attempts=4, retry_on=(500,))
            data = to_dict(config)
            self.assertEqual(data, {"max_attempts": 4, "base_delay_s": 0.5, "retry_on": [500]})
            self.assertEqual(from_dict(data), config)

        def test_equality_and_hashability(self):
            self.assertEqual(RetryConfig(), RetryConfig())
            self.assertEqual(len({RetryConfig(), RetryConfig()}), 1)

    unittest.main()
~~~

## 工程思考

为什么用 `frozen=True` 而不是普通 dataclass？配置对象被多个函数共享，一旦有人写了 `config.max_attempts = 10`，其他持有同一引用的代码看到的配置也变了——这种 bug 很难追。冻结后想改只能 `with_overrides` 生成新对象，变化显式、可追踪，而且旧对象还能安全地留在日志或缓存里。附带好处是 frozen dataclass 自动可哈希，能当缓存 key。

为什么要 `slots=True`？配置对象数量不多时差别不大，但它能防止「给实例动态挂属性」——`config.typo = 1` 会直接报错而不是悄悄成功，等于多一层拼写保护。Python 3.10+ 的 dataclass 才支持 `slots=True`，3.11 里用没问题。

为什么校验放在 `__post_init__` 而不是工厂函数？这样**任何**构造路径——直接 `RetryConfig(...)`、`replace`、`from_dict`——都会经过校验，不会出现「某条路径绕过了检查」。`__post_init__` 里注意 `bool` 是 `int` 的子类，`isinstance(True, int)` 为真，所以要先排除 `bool` 再检查 `int`。

`from_dict` 为什么要拒绝未知 key？JSON 配置里把 `max_attempts` 拼成 `max_attempt`，如果静默忽略，程序会用默认值 3 跑——看起来一切正常，实际配置没生效。显式报错能让拼写问题立刻暴露。

## 升级方向

可以支持从环境变量加载配置、嵌套的 dataclass 配置节、`__post_init__` 里做跨字段约束（比如 `max_attempts` 与总超时预算的关系），或者用 `Literal`/枚举约束 `retry_on` 的取值。

## 参考资料

- [Python dataclasses — Data Classes](https://docs.python.org/3/library/dataclasses.html)
- [PEP 557 — Data Classes](https://peps.python.org/pep-0557/)
- [Python dataclasses.replace](https://docs.python.org/3/library/dataclasses.html#dataclasses.replace)
