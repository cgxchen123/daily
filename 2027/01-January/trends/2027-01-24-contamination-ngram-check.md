---
title: "评测分数突然变高？先查评测集污染：用 n-gram 重叠做近似检测"
date: 2027-01-24
category: trends
tags: [trends, 评测, 数据污染, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 评测分数突然变高？先查评测集污染：用 n-gram 重叠做近似检测

## 真实痛点

新模型在公开评测集上分数涨了一大截，换个私有评测集却原地踏步。常见原因之一是评测集污染：评测题目或答案本来就在训练语料里（网页抓取、GitHub 代码、公开题库），模型“见过答案”而不是“会做”。公开基准的题目流传越广，污染风险越高。在信分数之前，先拿评测样本和手头能拿到的训练语料做一次重叠检查——把文本切成 n-gram，看评测样本的 n-gram 有多少出现在语料里，就是 GPT-3 论文用过的 13-gram 近似方法。

## 核心原理

- **`normalize(text)`**：小写化并把连续空白折叠成单个空格，减少大小写和排版差异带来的漏检。
- **`ngrams(text, n=13)`**：按空白分词后取连续 n 个词组成字符串集合；不足 n 个词返回空集合（短样本无法判定）。
- **`contamination_report(eval_texts, corpus_texts, n=13)`**：先把所有语料文本的 n-gram 收进 `Counter`，再对每个评测样本计算 `matched`（命中的 n-gram 数）、`total`（样本 n-gram 总数）、`ratio` 与 `hit`（是否至少命中一个）；`total` 为 0 的短样本标记为未命中。
- **`contamination_rate(eval_texts, corpus_texts, n=13)`**：命中样本占比；空评测集返回 0.0。
- **阈值选择**：n 越大假阳性越少、但对改写越不敏感；13 是常用折中，短文本或中文场景可以调小或换分词方式。

## 完整可运行代码

保存为 `contamination.py`，要求 Python 3.11+，只使用标准库。测试覆盖 n-gram 生成与数量、短于 n 返回空、大小写与空白规范化、完全匹配命中、部分重叠比例、无重叠未命中、短评测样本不标记、污染率、空评测集，以及多段语料合并。

~~~bash
python -m unittest -v contamination
~~~

完整代码如下：

~~~python
"""评测集污染检测：用 n-gram 重叠近似判断评测样本是否出现在语料里。"""

from collections import Counter


def normalize(text):
    return " ".join(text.lower().split())


def ngrams(text, n=13):
    tokens = normalize(text).split()
    if len(tokens) < n:
        return set()
    return {" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def contamination_report(eval_texts, corpus_texts, n=13):
    corpus = Counter()
    for text in corpus_texts:
        corpus.update(ngrams(text, n))
    report = []
    for text in eval_texts:
        sample_ngrams = ngrams(text, n)
        if not sample_ngrams:
            report.append({"hit": False, "matched": 0, "total": 0, "ratio": 0.0})
            continue
        matched = sum(1 for gram in sample_ngrams if gram in corpus)
        report.append(
            {
                "hit": matched > 0,
                "matched": matched,
                "total": len(sample_ngrams),
                "ratio": matched / len(sample_ngrams),
            }
        )
    return report


def contamination_rate(eval_texts, corpus_texts, n=13):
    report = contamination_report(eval_texts, corpus_texts, n)
    if not report:
        return 0.0
    return sum(1 for item in report if item["hit"]) / len(report)


if __name__ == "__main__":
    import unittest

    class ContaminationTest(unittest.TestCase):
        def test_ngrams_count(self):
            self.assertEqual(ngrams("a b c d", 2), {"a b", "b c", "c d"})

        def test_ngrams_shorter_than_n_returns_empty(self):
            self.assertEqual(ngrams("a b", 3), set())

        def test_ngrams_normalizes_case_and_whitespace(self):
            self.assertEqual(ngrams("A  B\nC D", 2), {"a b", "b c", "c d"})

        def test_exact_match_is_hit(self):
            report = contamination_report(["the cat sat on the mat"], ["the cat sat on the mat"], n=3)
            self.assertTrue(report[0]["hit"])
            self.assertEqual(report[0]["ratio"], 1.0)

        def test_partial_overlap_ratio(self):
            report = contamination_report(["a b c d e"], ["x a b c y"], n=2)
            self.assertEqual(report[0]["matched"], 2)
            self.assertEqual(report[0]["total"], 4)
            self.assertAlmostEqual(report[0]["ratio"], 0.5)
            self.assertTrue(report[0]["hit"])

        def test_no_overlap_is_miss(self):
            report = contamination_report(["a b c d"], ["w x y z"], n=2)
            self.assertFalse(report[0]["hit"])
            self.assertEqual(report[0]["matched"], 0)
            self.assertEqual(report[0]["ratio"], 0.0)

        def test_short_eval_sample_not_flagged(self):
            report = contamination_report(["a b"], ["a b"], n=3)
            self.assertFalse(report[0]["hit"])
            self.assertEqual(report[0]["total"], 0)

        def test_contamination_rate(self):
            evals = ["a b c d e", "x y z", "p q r s t"]
            corpus = ["a b c d e", "p q r s t", "unrelated text here"]
            self.assertAlmostEqual(contamination_rate(evals, corpus, n=2), 2 / 3)

        def test_contamination_rate_empty_eval(self):
            self.assertEqual(contamination_rate([], ["some text"], n=2), 0.0)

        def test_multiple_corpus_texts_combined(self):
            report = contamination_report(["a b c d e"], ["a b c", "c d e"], n=2)
            self.assertEqual(report[0]["matched"], 4)
            self.assertEqual(report[0]["ratio"], 1.0)

    unittest.main()
~~~

## 工程思考

这个方法只能发现“原样或近似原样”的重叠，有几种漏检：模型用的 BPE 分词和这里的空白分词不一致；题目被改写、翻译或变量重命名后 n-gram 全变（rephrased contamination）；短于 n 个词的样本直接跳过。假阳性也存在——常见短语可能碰巧撞上。所以命中样本要人工复核，报告里写清楚 n 的取值与语料来源，不能把命中率当精确结论。

真正想避免污染，靠检测不如靠隔离：用私有评测集、定期更新题目、训练数据去重，以及同时报告公开集和私有集两组分数。评测结论要一起给出置信区间与评测集说明，否则“涨了 5 分”可能只是见过题。

## 升级方向

可以按目标模型的分词器切 token 再算 n-gram、支持中文按字符 n-gram、给命中样本输出重叠片段方便复核、按样本长度分组统计，以及结合 MinHash 做近似去重检测改写后的样本。

## 参考资料

- [Language Models are Few-Shot Learners (GPT-3)](https://arxiv.org/abs/2005.14165)
- [Investigating Data Contamination in Modern Benchmarks for Large Language Models](https://arxiv.org/abs/2311.09783)
- [Rethinking Benchmark and Contamination for Language Models with Rephrased Samples](https://arxiv.org/abs/2311.04850)
- [Wikipedia: n-gram](https://en.wikipedia.org/wiki/N-gram)
