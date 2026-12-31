---
title: "模型当裁判也会偏心：用位置交换与长度统计检查裁判偏差"
date: 2027-01-17
category: ai-tools
tags: [ai-tools, 模型评估, llm-as-judge, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 模型当裁判也会偏心：用位置交换与长度统计检查裁判偏差

## 真实痛点

用大模型当裁判（LLM-as-judge）给两个回答打分或选更好的那个，成本低、速度快，但裁判本身有已知偏差：位置偏差——把 A、B 两个回答调换顺序再评一次，结论可能翻转；长度偏差——更长的回答更容易被判为更好，哪怕内容只是啰嗦；还有自我偏好（偏爱同族模型的输出）和分数集中（总给 8 分）。直接信一次打分，评测结论可能是裁判的偏差而不是模型的差异。把位置交换做两次调用、统计一致率，再统计胜出答案的长度分布，就能量化这两类偏差。

## 核心原理

- **`Pair(question, answer_a, answer_b)`**：一对候选回答。
- **`run_swapped_judge(judge, pair)`**：`judge(question, first, second)` 返回 `"first"`、`"second"` 或 `"tie"`。先按 A/B 顺序调用一次，再按 B/A 顺序调用一次，把两次结果换算回 A/B 视角：第一次 `first` 映射为 `a`，第二次 `first` 映射为 `b`（因为第二次的 first 是 B）。两次映射一致返回 `(选择, True)`，不一致返回 `("inconsistent", False)`。
- **`position_consistency(judge, pairs)`**：对每对做交换评测，返回位置一致率与不一致的样本索引；空列表抛 `ValueError`。
- **`length_bias(pairs, winners)`**：根据每个样本的胜者，统计胜出答案比另一个更长、更短、等长的数量；长度不一致或胜者取值非法抛 `ValueError`。
- **`_map_choice()`**：校验裁判返回值只能是 `first`、`second`、`tie`，其他值抛 `ValueError`，避免静默算错。

## 完整可运行代码

保存为 `judge_bias.py`，要求 Python 3.11+，只使用标准库。测试覆盖 A 胜出且一致、B 胜出且一致、恒选第一个的位置偏差被识别、平局一致、位置一致率与不一致索引、空列表报错、长度偏差计数（更长/更短/等长）、长度不一致与非法胜者报错、全为更长，以及裁判返回未知值报错。

~~~bash
python -m unittest -v judge_bias
~~~

完整代码如下：

~~~python
"""模型裁判偏差检查：位置交换一致性与长度偏好统计。"""

from dataclasses import dataclass

VALID_CHOICES = ("first", "second", "tie")


@dataclass(frozen=True)
class Pair:
    question: str
    answer_a: str
    answer_b: str


def _map_choice(choice, swap):
    if choice not in VALID_CHOICES:
        raise ValueError(f"invalid judge choice: {choice!r}")
    if choice == "tie":
        return "tie"
    if not swap:
        return "a" if choice == "first" else "b"
    return "b" if choice == "first" else "a"


def run_swapped_judge(judge, pair):
    forward = judge(pair.question, pair.answer_a, pair.answer_b)
    backward = judge(pair.question, pair.answer_b, pair.answer_a)
    mapped = _map_choice(forward, swap=False)
    mapped_back = _map_choice(backward, swap=True)
    if mapped != mapped_back:
        return "inconsistent", False
    return mapped, True


def position_consistency(judge, pairs):
    if not pairs:
        raise ValueError("pairs must not be empty")
    inconsistent = []
    for index, pair in enumerate(pairs):
        _, consistent = run_swapped_judge(judge, pair)
        if not consistent:
            inconsistent.append(index)
    total = len(pairs)
    return (total - len(inconsistent)) / total, inconsistent


def length_bias(pairs, winners):
    if len(pairs) != len(winners):
        raise ValueError("pairs and winners must have the same length")
    longer = shorter = equal = 0
    for pair, winner in zip(pairs, winners):
        if winner not in ("a", "b"):
            raise ValueError(f"invalid winner: {winner!r}")
        winner_text = pair.answer_a if winner == "a" else pair.answer_b
        loser_text = pair.answer_b if winner == "a" else pair.answer_a
        if len(winner_text) > len(loser_text):
            longer += 1
        elif len(winner_text) < len(loser_text):
            shorter += 1
        else:
            equal += 1
    return {"longer": longer, "shorter": shorter, "equal": equal}


if __name__ == "__main__":
    import unittest

    def content_judge(question, first, second):
        if "good" in first and "good" not in second:
            return "first"
        if "good" in second and "good" not in first:
            return "second"
        return "tie"

    class JudgeBiasTest(unittest.TestCase):
        def test_swapped_judge_consistent_a(self):
            pair = Pair("q", "good answer", "bad answer")
            self.assertEqual(run_swapped_judge(content_judge, pair), ("a", True))

        def test_swapped_judge_consistent_b(self):
            pair = Pair("q", "bad answer", "good answer")
            self.assertEqual(run_swapped_judge(content_judge, pair), ("b", True))

        def test_swapped_judge_position_bias_detected(self):
            pair = Pair("q", "good answer", "bad answer")
            always_first = lambda question, first, second: "first"
            self.assertEqual(
                run_swapped_judge(always_first, pair), ("inconsistent", False)
            )

        def test_swapped_judge_tie_consistent(self):
            pair = Pair("q", "same", "same")
            self.assertEqual(run_swapped_judge(content_judge, pair), ("tie", True))

        def test_position_consistency_rate(self):
            def judge(question, first, second):
                if question == "q-bias":
                    return "first"
                return content_judge(question, first, second)

            pairs = [
                Pair("q1", "good a", "bad b"),
                Pair("q-bias", "good a", "bad b"),
                Pair("q3", "bad a", "good b"),
            ]
            rate, inconsistent = position_consistency(judge, pairs)
            self.assertAlmostEqual(rate, 2 / 3)
            self.assertEqual(inconsistent, [1])

        def test_position_consistency_empty_raises(self):
            with self.assertRaises(ValueError):
                position_consistency(content_judge, [])

        def test_length_bias_counts(self):
            pairs = [
                Pair("q1", "long answer text", "short"),
                Pair("q2", "short", "long answer text"),
                Pair("q3", "same", "same"),
            ]
            self.assertEqual(
                length_bias(pairs, ["a", "b", "a"]),
                {"longer": 2, "shorter": 0, "equal": 1},
            )
            self.assertEqual(
                length_bias(pairs, ["b", "a", "b"]),
                {"longer": 0, "shorter": 2, "equal": 1},
            )

        def test_length_bias_mismatch_and_invalid_winner_raise(self):
            pairs = [Pair("q1", "a", "bb")]
            with self.assertRaises(ValueError):
                length_bias(pairs, [])
            with self.assertRaises(ValueError):
                length_bias(pairs, ["c"])

        def test_length_bias_all_longer(self):
            pairs = [Pair("q1", "long text", "x"), Pair("q2", "longer text", "y")]
            self.assertEqual(
                length_bias(pairs, ["a", "a"]),
                {"longer": 2, "shorter": 0, "equal": 0},
            )

        def test_swapped_judge_unknown_choice_raises(self):
            pair = Pair("q", "a", "b")
            with self.assertRaises(ValueError):
                run_swapped_judge(lambda question, first, second: "maybe", pair)

    unittest.main()
~~~

## 工程思考

位置一致率低于 90% 的裁判，结论要谨慎使用：可以把不一致的样本丢给人工复核，或者多次采样取多数。长度统计里如果 `longer` 占绝大多数，说明裁判明显偏爱长答案，可以在裁判提示里明确“简洁完整不扣分”，或者把长度作为对照组分析——比如同一份内容压缩后胜率是否下降。还有两个常见偏差：自我偏好（用同一个模型评自己和别的模型）可以换一个不同家族的裁判交叉验证；分数集中（总给 8/10）则改用 pairwise 比较代替绝对打分，或者要求裁判给出理由与引用证据。

这些检查不能消除偏差，只能发现偏差。LLM-as-judge 适合做大规模初筛，关键结论仍要人工抽检；裁判的提示词版本、模型版本和温度要固定并记录在评测报告里，否则前后两次结果不可比。

## 升级方向

可以多次采样统计一致率、计算胜率的置信区间、按题目类别分析偏差、加入长度归一化对照实验、用多个裁判投票，以及把裁判理由与引用证据一起保存用于人工复核。

## 参考资料

- [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685)
- [Large Language Models are not Fair Evaluators](https://arxiv.org/abs/2305.17926)
- [OpenAI Evals](https://github.com/openai/evals)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
