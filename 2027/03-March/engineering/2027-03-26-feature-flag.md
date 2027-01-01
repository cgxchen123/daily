---
title: "特性开关求值：白名单、百分比分桶与默认值"
date: 2027-03-26
category: engineering
tags: [engineering, feature-flag, rollout, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 特性开关求值：白名单、百分比分桶与默认值

## 真实痛点

新功能想先给内部用户看，再按 5%、50% 逐步放量——同一个用户每次刷新必须看到一致的结果，不能这次有、下次没有。用随机数决定开关会抖动；用「用户 ID 取模」在放量时会把已经命中的用户重新洗牌。正确做法是**哈希分桶**：把「盐 + 用户 ID」做 SHA-256，取前 8 位十六进制对 100 取模得到 0–99 的桶号；`bucket < percentage` 就命中。放量时只改百分比，桶号不变，已命中的用户仍然命中。再加上白名单（强制命中）、总开关 `enabled` 与匿名用户默认值，就是一个完整的开关求值器。

## 核心原理

- **`bucket_of(key, salt="")`**：`sha256(f"{salt}:{key}")` 的十六进制前 8 位转整数再 `% 100`，返回 0–99 的稳定桶号；同 key 同 salt 永远同桶。
- **`evaluate_flag(flag, user, default=False)`**：
  - 配置必须是字典；`percentage` 必须是 0–100 的非布尔整数，否则抛 `FlagError`；
  - `user is None`（匿名）直接返回 `default`；
  - `allow` 白名单里的用户总是返回 `True`（不受 `enabled` 与百分比限制，方便内测）；
  - `enabled` 为假返回 `False`（总开关）；
  - 否则返回 `bucket_of(user, salt) < percentage`。
- 不同的 `salt` 让同一批用户在不同实验里独立分桶；修改 salt 会重新洗牌，只应在实验切换时使用。

## 完整可运行代码

保存为 `feature_flag.py`，要求 Python 3.11+，只使用标准库。测试覆盖分桶确定性、白名单优先、关闭状态、100% 全量与 0% 全关、50% 在 1000 个用户上的命中数在 400–600 之间、桶边界（`percentage = bucket + 1` 命中、`= bucket` 不命中）、匿名用户默认值、非法百分比（-1、101、字符串、布尔）、非字典配置、白名单与 0% 组合，以及同盐重复调用一致。

~~~bash
python -m unittest -v feature_flag
~~~

完整代码如下：

~~~python
"""特性开关求值：白名单、百分比分桶与默认值。"""

import hashlib


class FlagError(ValueError):
    """开关配置不合法。"""


def bucket_of(key, salt=""):
    digest = hashlib.sha256(f"{salt}:{key}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 100


def evaluate_flag(flag, user, default=False):
    if not isinstance(flag, dict):
        raise FlagError("flag config must be a dict")
    percentage = flag.get("percentage", 0)
    if not isinstance(percentage, int) or isinstance(percentage, bool) or not 0 <= percentage <= 100:
        raise FlagError("percentage must be between 0 and 100")
    if user is None:
        return default
    allow = flag.get("allow", [])
    if user in allow:
        return True
    if not flag.get("enabled", False):
        return False
    return bucket_of(user, flag.get("salt", "")) < percentage


if __name__ == "__main__":
    import unittest

    class FeatureFlagTest(unittest.TestCase):
        def test_bucket_is_deterministic(self):
            self.assertEqual(bucket_of("user-1", "exp"), bucket_of("user-1", "exp"))
            self.assertGreaterEqual(bucket_of("user-1"), 0)
            self.assertLess(bucket_of("user-1"), 100)

        def test_allow_list_wins(self):
            flag = {"enabled": False, "allow": ["alice"], "percentage": 0}
            self.assertTrue(evaluate_flag(flag, "alice"))

        def test_disabled_flag_returns_false(self):
            self.assertFalse(evaluate_flag({"enabled": False, "percentage": 100}, "bob"))

        def test_full_rollout(self):
            flag = {"enabled": True, "percentage": 100}
            for index in range(20):
                self.assertTrue(evaluate_flag(flag, f"user-{index}"))

        def test_zero_percentage(self):
            flag = {"enabled": True, "percentage": 0}
            for index in range(20):
                self.assertFalse(evaluate_flag(flag, f"user-{index}"))

        def test_half_rollout_is_roughly_uniform(self):
            flag = {"enabled": True, "percentage": 50, "salt": "exp-1"}
            hits = sum(1 for index in range(1000) if evaluate_flag(flag, f"user-{index}"))
            self.assertGreater(hits, 400)
            self.assertLess(hits, 600)

        def test_bucket_boundary(self):
            user = "boundary-user"
            bucket = bucket_of(user, "s")
            self.assertTrue(evaluate_flag({"enabled": True, "percentage": bucket + 1, "salt": "s"}, user))
            self.assertFalse(evaluate_flag({"enabled": True, "percentage": bucket, "salt": "s"}, user))

        def test_anonymous_user_uses_default(self):
            flag = {"enabled": True, "percentage": 100}
            self.assertFalse(evaluate_flag(flag, None))
            self.assertTrue(evaluate_flag(flag, None, default=True))

        def test_invalid_percentage_raises(self):
            for bad in (-1, 101, "50", True):
                with self.assertRaises(FlagError):
                    evaluate_flag({"enabled": True, "percentage": bad}, "u")

        def test_non_dict_flag_raises(self):
            with self.assertRaises(FlagError):
                evaluate_flag(["enabled"], "u")

        def test_allow_list_with_zero_percentage(self):
            flag = {"enabled": True, "allow": ["alice"], "percentage": 0}
            self.assertTrue(evaluate_flag(flag, "alice"))
            self.assertFalse(evaluate_flag(flag, "bob"))

        def test_salt_is_consistent_per_call(self):
            flag = {"enabled": True, "percentage": 50, "salt": "a"}
            self.assertEqual(evaluate_flag(flag, "u"), evaluate_flag(flag, "u"))

    unittest.main()
~~~

## 工程思考

分桶用哈希而不是取模 `int(user_id) % 100`，是因为用户 ID 可能是自增整数——取模会让「前 50 个用户」集中命中，而且改变放量比例时分布不均。哈希分桶的均匀性由 SHA-256 保证，放量时命中集合单调增长（百分比从 5 调到 10，原来的 5% 仍然命中）。`salt` 相当于实验编号：不同实验用不同 salt，避免同一批用户总是当「小白鼠」。

真实系统里开关配置应该放在配置中心（数据库、etcd、LaunchDarkly/Unleash 等），求值在 SDK 本地完成并缓存；要记录「本次请求为什么命中」（白名单/百分比/默认），方便排查。注意匿名用户不参与百分比分桶（无法保证一致性），只能走默认值或白名单。

## 升级方向

可以加规则表达式（按地区/版本定向）、用户属性分段、求值原因（reason）输出、配置变更监听与热更新、实验指标埋点，以及与 OpenFeature SDK 对接。

## 参考资料

- [Martin Fowler: Feature Toggles (aka Feature Flags)](https://martinfowler.com/articles/feature-toggles.html)
- [OpenFeature Documentation](https://openfeature.dev/docs/reference/intro/)
- [Unleash Documentation](https://docs.getunleash.io/)
- [Python hashlib — Secure hashes and message digests](https://docs.python.org/3/library/hashlib.html)
