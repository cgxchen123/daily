---
title: "成对比较怎么排名：Bradley-Terry 强度估计"
date: 2027-03-06
category: trends
tags: [trends, ranking, statistics, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 成对比较怎么排名：Bradley-Terry 强度估计

## 真实痛点

让模型或评审两两比较输出质量（A 比 B 好），拿到一堆胜负记录后怎么排名？直接数胜场不公平：赢 10 场的选手可能只打了一轮弱对手，输 1 场的选手可能只和最强的人交过手。Bradley-Terry 模型假设每位选手有一个正强度 θ，选手 i 战胜 j 的概率是 θ_i / (θ_i + θ_j)；用最大似然估计从全部成对结果反推强度，就能得到考虑了对手质量的排名。MM（Minorization-Maximization）算法用一行更新公式就能迭代求解。

## 核心原理

- **输入**：`matches` 是 `{赢家: {输家: 胜场数}}` 的嵌套字典，例如 `{"A": {"B": 3}, "B": {"A": 1}}` 表示 A 胜 B 3 次、B 胜 A 1 次；所有出现过的名字都会进入选手集合。
- **校验**：空数据、自己和自己比赛、负数胜场都抛 `BradleyTerryError`。
- **MM 迭代**：初始化每人强度 `1.0`，每轮对每位选手计算
  `θ_i' = w_i / Σ_j n_ij / (θ_i + θ_j)`
  其中 `w_i` 是总胜场，`n_ij` 是 i 与 j 的总交手次数（双向相加），分母里 `j ≠ i` 且 `n_ij > 0`；然后归一化使所有强度之和为 1。没赢过的选手强度为 0。
- **收敛**：每轮取所有选手新旧值的最大差，小于 `tol`（默认 `1e-9`）或达到 `iterations`（默认 200）停止。
- **`rank_players(strength)`**：按强度降序、名字升序返回 `[(选手, 强度)]`。

## 完整可运行代码

保存为 `bradley_terry.py`，要求 Python 3.11+，只使用标准库。测试覆盖空数据、自比赛、负胜场报错、胜者强度更高、对称战绩相等、强度归一化、全胜选手排第一、石头剪刀布式循环接近相等、3:1 战绩收敛到 0.75/0.25、所有选手都出现在结果里、未赢过的选手强度为 0，以及 `rank_players` 排序。

~~~bash
python -m unittest -v bradley_terry
~~~

完整代码如下：

~~~python
"""用 Bradley-Terry 模型从成对胜负记录估计选手强度。"""


class BradleyTerryError(ValueError):
    """成对比较数据不合法。"""


def fit_bradley_terry(matches, iterations=200, tol=1e-9):
    players = set(matches)
    for winner, losers in matches.items():
        for loser in losers:
            players.add(loser)
    if not players:
        raise BradleyTerryError("no matches provided")
    for winner, losers in matches.items():
        for loser, count in losers.items():
            if winner == loser:
                raise BradleyTerryError(f"self-match for {winner!r}")
            if count < 0:
                raise BradleyTerryError(f"negative wins for {winner} vs {loser}")
    wins = {player: 0 for player in players}
    for winner, losers in matches.items():
        for loser, count in losers.items():
            wins[winner] += count
    strength = {player: 1.0 for player in players}
    for _ in range(iterations):
        updated = {}
        for player in players:
            denominator = 0.0
            for opponent in players:
                if opponent == player:
                    continue
                games = matches.get(player, {}).get(opponent, 0) + matches.get(opponent, {}).get(player, 0)
                if games:
                    denominator += games / (strength[player] + strength[opponent])
            if wins[player] == 0:
                updated[player] = 0.0
            elif denominator == 0:
                updated[player] = strength[player]
            else:
                updated[player] = wins[player] / denominator
        total = sum(updated.values())
        if total > 0:
            updated = {player: value / total for player, value in updated.items()}
        delta = max(abs(updated[player] - strength[player]) for player in players)
        strength = updated
        if delta < tol:
            break
    return strength


def rank_players(strength):
    return sorted(strength.items(), key=lambda item: (-item[1], item[0]))


if __name__ == "__main__":
    import unittest

    class BradleyTerryTest(unittest.TestCase):
        def test_empty_matches_raise(self):
            with self.assertRaises(BradleyTerryError):
                fit_bradley_terry({})

        def test_self_match_raise(self):
            with self.assertRaises(BradleyTerryError):
                fit_bradley_terry({"A": {"A": 1}})

        def test_negative_wins_raise(self):
            with self.assertRaises(BradleyTerryError):
                fit_bradley_terry({"A": {"B": -1}})

        def test_winner_has_higher_strength(self):
            strength = fit_bradley_terry({"A": {"B": 3}, "B": {"A": 1}})
            self.assertGreater(strength["A"], strength["B"])

        def test_symmetric_results_equal_strength(self):
            strength = fit_bradley_terry({"A": {"B": 2}, "B": {"A": 2}})
            self.assertAlmostEqual(strength["A"], 0.5)
            self.assertAlmostEqual(strength["B"], 0.5)

        def test_strength_sums_to_one(self):
            strength = fit_bradley_terry({"A": {"B": 2, "C": 1}, "B": {"C": 1}})
            self.assertAlmostEqual(sum(strength.values()), 1.0)

        def test_dominant_player_ranks_first(self):
            strength = fit_bradley_terry({"A": {"B": 4, "C": 3}, "B": {"C": 2}, "C": {"A": 1}})
            ranked = rank_players(strength)
            self.assertEqual(ranked[0][0], "A")

        def test_cycle_is_near_equal(self):
            strength = fit_bradley_terry({"A": {"B": 1}, "B": {"C": 1}, "C": {"A": 1}})
            values = list(strength.values())
            self.assertLess(max(values) - min(values), 0.01)

        def test_three_to_one_ratio(self):
            strength = fit_bradley_terry({"A": {"B": 3}, "B": {"A": 1}})
            self.assertAlmostEqual(strength["A"], 0.75, places=3)

        def test_all_players_present_in_result(self):
            strength = fit_bradley_terry({"A": {"B": 1}})
            self.assertEqual(set(strength), {"A", "B"})

        def test_player_without_wins_gets_zero(self):
            strength = fit_bradley_terry({"A": {"B": 5}})
            self.assertEqual(strength["B"], 0.0)
            self.assertEqual(strength["A"], 1.0)

        def test_rank_players_sorted_descending(self):
            ranked = rank_players({"A": 0.2, "B": 0.5, "C": 0.3})
            self.assertEqual([name for name, _ in ranked], ["B", "C", "A"])

    unittest.main()
~~~

## 工程思考

Bradley-Terry 只适用于「两两比较、没有平局（或平局折算成各半场胜利）」的数据；如果比较有平局，可以按 0.5 场胜利拆分。数据稀疏时会出现「全胜或全负」选手，强度会贴到 0 或 1，排名不稳定——这时可以加先验（例如每个人先送一场虚拟胜负）做平滑，或者用置信区间而不是只看点估计。MM 算法每轮单调提升似然，收敛稳定但迭代次数取决于数据规模，生产里可以设更小的 `tol` 或更多 `iterations`。

LLM 评测里常见用法：把多个模型的回答随机配对交给评审模型，用 Bradley-Terry 汇总成 Elo 式排名；注意评审位置偏差（A 在前的偏好）需要交换顺序各评一次再合并。

## 升级方向

可以加先验平滑、平局支持、置信区间（bootstrap 重采样）、带位置偏差修正的成对评测，以及和 Elo 更新公式的对比。

## 参考资料

- [Bradley, R. A. & Terry, M. E. (1952): Rank Analysis of Incomplete Block Designs](https://doi.org/10.1093/biomet/39.3-4.324)
- [Wikipedia: Bradley–Terry model](https://en.wikipedia.org/wiki/Bradley%E2%80%93Terry_model)
- [Hunter, D. R. (2004): MM algorithms for generalized Bradley-Terry models](https://doi.org/10.1214/aos/1079120141)
- [Wikipedia: Elo rating system](https://en.wikipedia.org/wiki/Elo_rating_system)
