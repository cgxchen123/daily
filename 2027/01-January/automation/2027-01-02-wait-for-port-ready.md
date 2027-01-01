---
title: "启动脚本别用 sleep 猜时间：轮询等待依赖端口就绪并设置总时限"
date: 2027-01-02
category: automation
tags: [automation, readiness, socket, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 启动脚本别用 sleep 猜时间：轮询等待依赖端口就绪并设置总时限

## 真实痛点

本地启动脚本和 CI 任务里常见这种写法：先起数据库或后端，然后 `sleep 10` 再跑测试或迁移。机器慢一点，10 秒不够，脚本连接被拒直接失败；机器快一点，又白等 10 秒。更糟的是依赖其实已经挂了，脚本还在傻等，最后报一个看不出原因的「连接失败」。

等待依赖就绪应该满足三件事：依赖一就绪立刻继续；一直没就绪就在总时限内失败并说明是哪个地址；不要把等待时间写成固定常量。

## 核心原理

- **轮询连接而不是猜时间**：用 `socket.create_connection((host, port))` 试探目标端口，成功就说明有进程在监听；失败（连接被拒、超时）就等一小段再试。
- **总时限用 `time.monotonic()` 计算**：单调时钟不受系统时间调整影响。进入函数时记下 `deadline = started + timeout`，每一轮都按 `deadline - now` 决定还能不能继续，而不是「重试 N 次」。
- **单次连接超时也要受限**：`create_connection` 的 `timeout` 取 `min(interval, remaining)`，避免最后一次尝试在时限之外再等一整段。
- **失败信息带地址**：`TimeoutError` 里带上 `host:port`、总时限和最后一次连接错误，排查时不用猜。
- **多依赖共享同一份预算**：`wait_for_ports()` 把剩余时间依次传给每个端口，总耗时不会变成「每个依赖各等 30 秒」。
- **参数先校验**：`timeout` 或 `interval` 不是正数直接抛 `ValueError`，避免写出永远等不到或疯狂空转的调用。

## 完整可运行代码

保存为 `wait_for_port.py`，要求 Python 3.11+，只使用标准库。测试在本地起临时监听端口，不访问外网，覆盖：已监听端口立即返回、稍后开始监听能等到、超时抛出 `TimeoutError`、非法参数抛 `ValueError`、多目标共享总时限、多目标超时。

~~~bash
python wait_for_port.py -v
~~~

完整代码如下：

~~~python
"""等待依赖端口就绪：轮询 + 总时限，避免用 sleep 猜时间。"""

import socket
import time


def wait_for_port(host: str, port: int, timeout: float = 30.0, interval: float = 0.5) -> float:
    """阻塞直到 host:port 可连接，返回等待秒数；超时抛出 TimeoutError。"""
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    if interval <= 0:
        raise ValueError("interval must be positive")
    started = time.monotonic()
    deadline = started + timeout
    last_error: OSError | None = None
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"{host}:{port} not ready within {timeout:.1f}s: {last_error}")
        try:
            with socket.create_connection((host, port), timeout=min(interval, remaining)):
                return time.monotonic() - started
        except OSError as exc:
            last_error = exc
        time.sleep(min(interval, max(0.0, deadline - time.monotonic())))


def wait_for_ports(targets, timeout: float = 30.0, interval: float = 0.5) -> float:
    """依次等待多个 (host, port)，共享同一个总时限，返回总等待秒数。"""
    if not targets:
        raise ValueError("targets must not be empty")
    started = time.monotonic()
    deadline = started + timeout
    for host, port in targets:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"{host}:{port} not ready within {timeout:.1f}s")
        wait_for_port(host, port, timeout=remaining, interval=interval)
    return time.monotonic() - started


if __name__ == "__main__":
    import threading
    import unittest

    def start_listener():
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        return server, server.getsockname()[1]

    def free_port():
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        return port

    class WaitForPortTest(unittest.TestCase):
        def test_already_listening_returns_quickly(self):
            server, port = start_listener()
            try:
                elapsed = wait_for_port("127.0.0.1", port, timeout=2.0, interval=0.05)
                self.assertGreaterEqual(elapsed, 0.0)
                self.assertLess(elapsed, 1.0)
            finally:
                server.close()

        def test_waits_until_listener_starts(self):
            port = free_port()
            server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("127.0.0.1", port))

            def listen_later():
                time.sleep(0.2)
                server.listen(1)

            thread = threading.Thread(target=listen_later, daemon=True)
            thread.start()
            try:
                elapsed = wait_for_port("127.0.0.1", port, timeout=2.0, interval=0.05)
                self.assertGreaterEqual(elapsed, 0.1)
                self.assertLess(elapsed, 2.0)
            finally:
                thread.join(timeout=1.0)
                server.close()

        def test_timeout_reports_error(self):
            port = free_port()
            with self.assertRaises(TimeoutError):
                wait_for_port("127.0.0.1", port, timeout=0.2, interval=0.05)

        def test_invalid_arguments(self):
            with self.assertRaises(ValueError):
                wait_for_port("127.0.0.1", 80, timeout=0)
            with self.assertRaises(ValueError):
                wait_for_port("127.0.0.1", 80, interval=0)

        def test_multiple_targets_share_deadline(self):
            first, first_port = start_listener()
            second, second_port = start_listener()
            try:
                elapsed = wait_for_ports(
                    [("127.0.0.1", first_port), ("127.0.0.1", second_port)],
                    timeout=2.0,
                    interval=0.05,
                )
                self.assertLess(elapsed, 1.0)
            finally:
                first.close()
                second.close()
            with self.assertRaises(ValueError):
                wait_for_ports([], timeout=1.0)

        def test_multiple_targets_timeout(self):
            server, port = start_listener()
            missing = free_port()
            try:
                with self.assertRaises(TimeoutError):
                    wait_for_ports(
                        [("127.0.0.1", port), ("127.0.0.1", missing)],
                        timeout=0.2,
                        interval=0.05,
                    )
            finally:
                server.close()

    unittest.main()
~~~

## 工程思考

`wait_for_port()` 只验证 TCP 端口能连上，不代表服务真正可用。很多服务在端口监听后还要几秒加载数据或预热，这时可以在端口就绪后再请求一次健康检查接口，或者把探针换成「HTTP 200 + 业务字段正常」。对数据库这类服务，TCP 可连接后第一次查询仍可能失败，应用侧的重试仍要保留。

几个容易忽略的点：轮询间隔别太小，0.2–0.5 秒足够，太小只会制造无意义的连接；连接成功后要立刻关闭 socket（`with` 语句负责），否则文件描述符会泄漏；Windows 上未监听的本地端口通常立刻返回连接被拒，而某些防火墙配置会让连接一直挂到超时，所以单次连接超时必须受剩余时间约束。

把 `sleep` 换成显式等待后，脚本在快机器上更快，在慢机器上更稳，失败时也能直接看到是哪个依赖没起来。

## 升级方向

可以加 HTTP 健康检查探针（`urllib.request` 带超时）、支持 IPv6 地址与 Unix 域套接字、把等待过程写进结构化日志（每次重试记录已等秒数与最后错误）、在总时限内打印进度提示，以及把目标列表做成命令行参数（`--wait host:port`）。

## 参考资料

- [socket — Low-level networking interface](https://docs.python.org/3/library/socket.html)
- [time — Time access and conversions](https://docs.python.org/3/library/time.html)
- [unittest — Unit testing framework](https://docs.python.org/3/library/unittest.html)
