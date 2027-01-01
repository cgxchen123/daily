---
title: "IP 网段别用字符串前缀判断：ipaddress 做 CIDR 校验与归属判断"
date: 2027-04-25
category: python
tags: [python, networking, cidr, ipaddress]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# IP 网段别用字符串前缀判断：ipaddress 做 CIDR 校验与归属判断

## 真实痛点

判断一个 IP 是否在某个网段里，很多人第一反应是 `ip.startswith("192.168.")`——这会把 `192.168.1000.1` 这种非法地址放进来，也处理不了 `10.0.0.0/8` 与 `10.1.0.0/16` 的真实包含关系；更别说 IPv6 的压缩写法和 IPv4 映射地址 `::ffff:10.0.0.5`。标准库 `ipaddress` 已经把这些都算好了：严格校验 CIDR、判断地址归属、识别私有与特殊用途地址、汇总网段范围。本文封装一层好用的函数。

## 核心原理

- **`parse_network(cidr)`**：`ipaddress.ip_network(cidr, strict=True)`，主机位非零（如 `192.168.1.1/24`）或格式非法都抛 `CidrError`。
- **`normalize_network(cidr)`**：`strict=False` 解析后输出网络地址形式，`192.168.1.1/24` → `192.168.1.0/24`，`2001:0db8::1/32` → `2001:db8::/32`。
- **`normalize_ip(ip)`**：压缩 IPv6 写法；若地址是 IPv4 映射的 IPv6（`::ffff:192.168.1.5`）则还原成 IPv4 字符串。
- **`ip_in_network(ip, cidr)`**：先把 IP 归一化（含 IPv4 映射还原），版本不同直接返回 `False`，同版本用 `in` 判断；非法 IP 或 CIDR 抛 `CidrError`。
- **`is_public_ip(ip)`**：排除 private、loopback、link-local、reserved、multicast、unspecified 后返回 `True`。
- **`summarize_cidr(cidr)`**：返回 `{"network", "version", "prefixlen", "num_addresses", "first", "last", "is_private"}`，`last` 用 `network[-1]` 兼容 IPv4 与 IPv6。

## 完整可运行代码

保存为 `cidr_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖严格模式接受对齐网段、拒绝主机位非零与非法输入、归一化 IPv4 与 IPv6 网段、压缩 IPv6 地址、还原 IPv4 映射地址、IPv4/IPv6 包含与不包含、混合版本返回 `False`、IPv4 映射地址匹配 IPv4 网段、非法 IP 报错、公网地址与私有/回环/链路本地/组播/未指定地址判断、IPv4 与 IPv6 网段汇总、非严格输入归一化、单主机 `/32`，以及非法前缀长度报错。

~~~bash
python -m unittest -v cidr_check
~~~

完整代码如下：

~~~python
"""Validate CIDR ranges and check IP membership with the ipaddress module."""

from __future__ import annotations

import ipaddress


class CidrError(ValueError):
    pass


def _load_network(cidr: str, strict: bool):
    try:
        return ipaddress.ip_network(cidr, strict=strict)
    except ValueError as exc:
        raise CidrError(str(exc)) from exc


def _load_address(ip: str):
    try:
        address = ipaddress.ip_address(ip)
    except ValueError as exc:
        raise CidrError(str(exc)) from exc
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def parse_network(cidr: str):
    return _load_network(cidr, strict=True)


def normalize_network(cidr: str) -> str:
    return str(_load_network(cidr, strict=False))


def normalize_ip(ip: str) -> str:
    return str(_load_address(ip))


def ip_in_network(ip: str, cidr: str) -> bool:
    address = _load_address(ip)
    network = _load_network(cidr, strict=False)
    if address.version != network.version:
        return False
    return address in network


def is_public_ip(ip: str) -> bool:
    address = _load_address(ip)
    return not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
        or address.is_unspecified
    )


def summarize_cidr(cidr: str) -> dict:
    network = _load_network(cidr, strict=False)
    return {
        "network": str(network),
        "version": network.version,
        "prefixlen": network.prefixlen,
        "num_addresses": network.num_addresses,
        "first": str(network.network_address),
        "last": str(network[-1]),
        "is_private": network.is_private,
    }


if __name__ == "__main__":
    import unittest

    class CidrCheckTests(unittest.TestCase):
        def test_parse_network_accepts_aligned_cidr(self):
            network = parse_network("192.168.1.0/24")
            self.assertEqual(network.version, 4)
            self.assertEqual(network.prefixlen, 24)

        def test_parse_network_rejects_host_bits(self):
            with self.assertRaises(CidrError):
                parse_network("192.168.1.1/24")

        def test_parse_network_rejects_garbage(self):
            with self.assertRaises(CidrError):
                parse_network("not-a-cidr")

        def test_normalize_network_clears_host_bits(self):
            self.assertEqual(normalize_network("192.168.1.1/24"), "192.168.1.0/24")

        def test_normalize_network_ipv6(self):
            self.assertEqual(normalize_network("2001:0db8::1/32"), "2001:db8::/32")

        def test_normalize_ip_compresses_ipv6(self):
            self.assertEqual(normalize_ip("2001:0db8:0000:0000::0001"), "2001:db8::1")

        def test_normalize_ip_unwraps_ipv4_mapped(self):
            self.assertEqual(normalize_ip("::ffff:192.168.1.5"), "192.168.1.5")

        def test_ip_in_network_true(self):
            self.assertTrue(ip_in_network("192.168.1.42", "192.168.1.0/24"))

        def test_ip_in_network_false(self):
            self.assertFalse(ip_in_network("192.168.2.42", "192.168.1.0/24"))

        def test_ip_in_network_ipv6(self):
            self.assertTrue(ip_in_network("2001:db8::1", "2001:db8::/32"))
            self.assertFalse(ip_in_network("2001:db9::1", "2001:db8::/32"))

        def test_mixed_versions_are_not_members(self):
            self.assertFalse(ip_in_network("2001:db8::1", "192.168.1.0/24"))
            self.assertFalse(ip_in_network("192.168.1.1", "2001:db8::/32"))

        def test_ipv4_mapped_matches_ipv4_network(self):
            self.assertTrue(ip_in_network("::ffff:10.0.0.5", "10.0.0.0/8"))

        def test_invalid_ip_raises(self):
            with self.assertRaises(CidrError):
                ip_in_network("999.1.1.1", "10.0.0.0/8")

        def test_is_public_ip(self):
            self.assertTrue(is_public_ip("8.8.8.8"))
            self.assertTrue(is_public_ip("2606:4700:4700::1111"))

        def test_private_and_special_ranges_are_not_public(self):
            for ip in ("10.0.0.1", "127.0.0.1", "169.254.1.1", "224.0.0.1", "0.0.0.0", "::1"):
                self.assertFalse(is_public_ip(ip), ip)

        def test_summarize_ipv4_cidr(self):
            summary = summarize_cidr("192.168.1.0/24")
            self.assertEqual(summary["network"], "192.168.1.0/24")
            self.assertEqual(summary["version"], 4)
            self.assertEqual(summary["prefixlen"], 24)
            self.assertEqual(summary["num_addresses"], 256)
            self.assertEqual(summary["first"], "192.168.1.0")
            self.assertEqual(summary["last"], "192.168.1.255")
            self.assertTrue(summary["is_private"])

        def test_summarize_ipv6_cidr(self):
            summary = summarize_cidr("2001:db8::/32")
            self.assertEqual(summary["version"], 6)
            self.assertEqual(summary["num_addresses"], 2**96)
            self.assertEqual(summary["first"], "2001:db8::")
            self.assertEqual(summary["last"], "2001:db8:ffff:ffff:ffff:ffff:ffff:ffff")

        def test_summarize_non_strict_input(self):
            summary = summarize_cidr("10.0.0.5/8")
            self.assertEqual(summary["network"], "10.0.0.0/8")

        def test_summarize_single_host(self):
            summary = summarize_cidr("203.0.113.7/32")
            self.assertEqual(summary["num_addresses"], 1)
            self.assertEqual(summary["first"], "203.0.113.7")
            self.assertEqual(summary["last"], "203.0.113.7")

        def test_summarize_invalid_raises(self):
            with self.assertRaises(CidrError):
                summarize_cidr("10.0.0.0/33")

    unittest.main()
~~~

## 工程思考

`strict=True` 与 `strict=False` 的选择取决于场景：配置文件里写 `192.168.1.1/24` 通常是想表达「这个网段」，用 `normalize_network` 归一化即可；而做防火墙规则或白名单校验时应该用严格模式，把主机位非零当作配置错误报出来，避免「以为放行了整个网段，实际规则语义模糊」。

`is_public_ip` 用到了 `ipaddress` 的 `is_private` 等属性，这些属性随 Python 版本更新了特殊地址表（例如 3.11 把 `192.0.0.0/24` 标为私有）。做 SSRF 防护时不能只依赖 `is_public_ip`，还要考虑 DNS 解析结果、重定向与 IPv4 映射地址——本文的归一化正好处理了后者。IPv6 的 `num_addresses` 可能非常大（`/32` 是 2 的 96 次方），展示时记得做单位换算。

## 升级方向

可以支持网段列表合并与重叠检测、解析 `ip addr` 或日志里的 IP 字段、按国家/ASN 标注（需要外部数据）、把网段汇总导出为表格，以及结合 DNS 解析做域名归属检查。

## 参考资料

- [Python ipaddress — IPv4/IPv6 manipulation library](https://docs.python.org/3/library/ipaddress.html)
- [RFC 4632: Classless Inter-domain Routing (CIDR)](https://datatracker.ietf.org/doc/html/rfc4632)
- [RFC 4291: IP Version 6 Addressing Architecture](https://datatracker.ietf.org/doc/html/rfc4291)
- [RFC 6890: Special-Purpose IP Address Registries](https://datatracker.ietf.org/doc/html/rfc6890)
