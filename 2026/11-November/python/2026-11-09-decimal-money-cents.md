---
title: "金额别用浮点数：用 Decimal 解析、整数分存储与明确的拆分规则"
date: 2026-11-09
category: python
tags: [python, decimal, money, rounding, correctness]
difficulty: beginner
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 金额别用浮点数：用 Decimal 解析、整数分存储与明确的拆分规则

> 补档说明：本文归档日期为 2026-11-09；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

只要涉及钱，浮点数就会带来三类麻烦：`0.1 + 0.2` 不等于 `0.3`，对账时差一分钱；`round(2.675, 2)` 得到 `2.67` 而不是直觉上的 `2.68`；把金额存成 `REAL` 或 `float` 后，订单金额、退款、分账合计经常对不上。更隐蔽的是大额场景：超过 `2^53` 分之后，浮点数连整数都无法精确表示。

另一类问题出在“分账”和“拆单”上：把 100 元分给 3 个人，`100 / 3` 得到无限循环小数，四舍五入后三份加起来可能是 99.99 或 100.01。规则不明确，测试就永远对不上账。

## 核心原理

把金额拆成两层处理：

1. **解析与舍入用 `Decimal`**：`Decimal` 是十进制精确表示，必须从字符串或整数构造（`Decimal("0.1")`），不要从 `float` 构造（`Decimal(0.1)` 会带上二进制误差）。舍入规则显式指定 `ROUND_HALF_UP`，避免 `round()` 的银行家舍入和浮点表示误差。
2. **存储与计算用整数分**：把 `12.34` 存成 `1234`，加减、汇总、拆分全部用整数，天然没有精度问题；展示时再格式化成两位小数。数据库用 `INTEGER`，JSON 接口传整数分或字符串，不传浮点数。

拆分规则也要写清楚：先算商和余数（`divmod(total_cents, people)`），每人先拿商，余数按顺序每人多拿 1 分。这样无论怎么分，合计永远等于原始总额，最多相差 1 分。

输入校验不能省：只接受最多两位小数的十进制字符串，拒绝 `12.345`、`1e3`、`NaN`、千分位逗号和空串，避免不同系统对同一字符串理解不一致。

## 完整可运行代码

保存为 `money.py`，要求 Python 3.11+，只使用标准库。支持 `parse`（规范化为两位小数）、`round`（按 `ROUND_HALF_UP` 舍入到分）与 `split`（按人拆分，余数依次分配）三个子命令；成功返回 `0`，输入非法返回 `2`。

~~~bash
python money.py parse 12.34
python money.py round 2.675
python money.py split 100.00 3
python money.py parse 12.345
python -m unittest -v money
~~~

完整代码如下：

~~~python
from __future__ import annotations

import argparse
import re
import sys
import unittest
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

AMOUNT_RE = re.compile(r"^-?\d+(?:\.\d{1,2})?$")
CENTS = Decimal("0.01")


def parse_amount(text: str) -> int:
    cleaned = text.strip()
    if not AMOUNT_RE.match(cleaned):
        raise ValueError(f"invalid amount: {text!r}")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"invalid amount: {text!r}") from exc
    return int(value * 100)


def format_cents(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def round_amount(text: str) -> int:
    value = Decimal(text.strip())
    return int(value.quantize(CENTS, rounding=ROUND_HALF_UP) * 100)


def split_bill(total_cents: int, people: int) -> list[int]:
    if people <= 0:
        raise ValueError("people must be positive")
    if total_cents < 0:
        raise ValueError("total must be non-negative")
    base, remainder = divmod(total_cents, people)
    return [base + (1 if index < remainder else 0) for index in range(people)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Parse and split money without float rounding errors.")
    sub = parser.add_subparsers(dest="command", required=True)
    parse_cmd = sub.add_parser("parse")
    parse_cmd.add_argument("amount")
    round_cmd = sub.add_parser("round")
    round_cmd.add_argument("amount")
    split_cmd = sub.add_parser("split")
    split_cmd.add_argument("total")
    split_cmd.add_argument("people", type=int)
    args = parser.parse_args(argv)
    try:
        if args.command == "parse":
            print(format_cents(parse_amount(args.amount)))
        elif args.command == "round":
            print(format_cents(round_amount(args.amount)))
        else:
            parts = split_bill(parse_amount(args.total), args.people)
            print(" ".join(format_cents(part) for part in parts))
    except (ValueError, InvalidOperation) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


class MoneyTests(unittest.TestCase):
    def test_float_addition_is_not_exact_but_decimal_is(self) -> None:
        self.assertNotEqual(0.1 + 0.2, 0.3)
        self.assertEqual(Decimal("0.1") + Decimal("0.2"), Decimal("0.3"))

    def test_parse_and_format(self) -> None:
        self.assertEqual(parse_amount("12.34"), 1234)
        self.assertEqual(parse_amount("12"), 1200)
        self.assertEqual(parse_amount("0.05"), 5)
        self.assertEqual(parse_amount("-3.5"), -350)
        self.assertEqual(format_cents(1234), "12.34")
        self.assertEqual(format_cents(5), "0.05")
        self.assertEqual(format_cents(-350), "-3.50")

    def test_large_amounts_keep_precision(self) -> None:
        text = "90071992547409.93"
        self.assertEqual(format_cents(parse_amount(text)), text)

    def test_parse_rejects_invalid_inputs(self) -> None:
        for bad in ["", "12.345", "1e3", "NaN", "abc", "1,000", "--1", "."]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_amount(bad)

    def test_round_half_up_not_bankers_rounding(self) -> None:
        self.assertEqual(round_amount("2.675"), 268)
        self.assertEqual(round_amount("2.665"), 267)
        self.assertEqual(round(2.675, 2), 2.67)

    def test_split_bill_preserves_total(self) -> None:
        self.assertEqual(split_bill(10000, 3), [3334, 3333, 3333])
        self.assertEqual(split_bill(1, 3), [1, 0, 0])
        self.assertEqual(split_bill(0, 4), [0, 0, 0, 0])
        for total in range(0, 100):
            for people in range(1, 8):
                parts = split_bill(total, people)
                self.assertEqual(sum(parts), total)
                self.assertLessEqual(max(parts) - min(parts), 1)

    def test_split_bill_rejects_invalid_arguments(self) -> None:
        with self.assertRaises(ValueError):
            split_bill(100, 0)
        with self.assertRaises(ValueError):
            split_bill(-1, 3)

    def test_cli_exit_codes(self) -> None:
        self.assertEqual(main(["split", "100.00", "3"]), 0)
        self.assertEqual(main(["parse", "12.345"]), 2)


if __name__ == "__main__":
    raise SystemExit(main())
~~~

## 工程思考

为什么不用“解析时也全用整数字符串”？当然可以，但 `Decimal` 已经处理了正负号、前导零和进位细节，`quantize` 也能明确表达“舍入到分”的业务规则；关键是构造入口只有字符串，且舍入模式写死为 `ROUND_HALF_UP`，不依赖 Python 内置 `round()` 的默认行为。测试里专门断言 `round(2.675, 2) == 2.67`，就是为了把“为什么不用 float”变成可复现的证据。

存储层用整数分还有一个好处：与 SQLite 的 `INTEGER`、JSON 整数、gRPC 的 `int64` 都能直接对应，不会出现数据库与程序各自舍入的问题。如果接口必须传字符串，也应在边界统一用 `format_cents` 输出两位小数，而不是让调用方自己拼字符串。

拆分规则需要产品与测试共同确认：余数给谁、是否随机、是否累计到下一次分账。示例采用“前 n 人各多 1 分”的确定性规则，便于测试复现，也便于在日志里解释。真实业务如果涉及手续费或税费，应把每项费用分别用 `Decimal` 计算并显式舍入后再转成分，不要在中途混用浮点。

## 升级方向

需要支持多币种时，可以给金额加币种字段并按币种的小数位数（如 JPY 为 0 位）配置 `quantize` 精度；需要汇率换算时，先按 `Decimal` 乘汇率并明确舍入方向，再落到整数分。更完整的项目可以引入 `money` 类库，但底层原则不变：入口校验、显式舍入、整数存储、拆分守恒。

## 参考资料

- [Python decimal 模块](https://docs.python.org/3/library/decimal.html)
- [Python round 与银行家舍入](https://docs.python.org/3/library/functions.html#round)
- [What Every Programmer Should Know About Floating-Point Arithmetic](https://docs.oracle.com/cd/E19957-01/806-3568/ncg_goldberg.html)
