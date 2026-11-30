---
title: "别在源码目录里测发布包：用临时虚拟环境验证 wheel 安装"
date: 2026-10-30
category: open-source
tags: [python, packaging, wheel, release, smoke-test]
difficulty: intermediate
reading_time: 14
python_version: "3.10+"
dependencies: []
series: "Python 开源发布实践"
---

# 别在源码目录里测发布包：用临时虚拟环境验证 wheel 安装

> 补档说明：本文归档日期为 2026-10-30；实际发布时间以 Git 提交时间为准，不表示文章在归档日期当天已经发布。

## 真实痛点

一个 Python 项目在仓库里测试全部通过，上传到包索引后，用户却遇到 `ModuleNotFoundError`、资源文件找不到，或者安装到目标环境后版本与预期不一致。常见原因不是用户装错了，而是维护者一直在源码目录里测试：当前工作目录本身就在 `sys.path` 中，Python 直接导入仓库里的包；即使 wheel 漏打了子模块、模板、证书或数据文件，测试也可能照样通过。

另一个容易造成假象的做法是 `pip install -e .`。可编辑安装通常让导入继续指向工作树，而不是验证发布归档里到底有什么。源码测试回答的是“当前 checkout 能否运行”，发布验收还必须回答“用户拿到这个 wheel，安装后能否导入预期模块”。这两个问题相关，但不能互相代替。

仓库已有的 wheel `RECORD` 校验思路解决的是归档内部的文件清单、哈希和大小是否一致；本篇补上另一层：把实际构建出的 wheel 安装到临时环境，从一个空工作目录启动 Python，再核对导入位置确实来自该发行包。这样可以发现源码目录遮蔽、错误版本和发布包漏文件等问题，而不是再次实现一套 `RECORD` 哈希检查器。

## 核心原理

脚本只接收一个已经构建好的 `.whl`，不负责构建、不上传，也不访问包索引。它按以下顺序工作：

1. 使用标准库 `venv` 在临时目录创建带 pip 的虚拟环境。虚拟环境和测试工作目录都在 `TemporaryDirectory` 下，函数结束后自动清理。
2. 用该环境自己的 Python 执行 `pip install --no-deps --no-index`，参数是本地 wheel 的绝对路径。`--no-index` 不查包索引，`--no-deps` 不解析或安装依赖；因此这一步只验证目标 wheel 能否被当前 pip 接受并安装，不会偷偷联网补齐依赖。
3. 把当前目录切到另一个空目录，再用 `python -I -c ...` 执行导入检查。隔离模式会排除当前目录和用户 site-packages，并忽略 `PYTHON*` 环境变量，降低 `PYTHONPATH` 或源码目录造成的误导。
4. 通过 `importlib.metadata` 核对发行包名称对应的安装版本；再导入每个指定模块，检查模块文件路径是否出现在该发行包自己的已安装文件清单中，而不是只要落在任意 `site-packages` 目录就算通过。
5. 所有子进程都设置超时。安装失败、导入失败、版本不符和超时返回失败；输入文件或本地虚拟环境不可用则单独返回输入错误。

Wheel 是 ZIP 格式的安装分发包，安装器会把其中内容放到安装方案对应的位置；它和 `.tar.gz` 源码分发包不是同一件东西。`-I` 也不是容器或安全沙箱，只是隔离 Python 的导入路径和环境变量。本文工具用于验证自己准备发布的制品，不应拿来安装来源不明或恶意的 wheel。

## 完整可运行代码

将下面代码保存为 `wheel_smoke.py`。要求 Python 3.10+；脚本本身只使用标准库。被测 wheel 需要是当前解释器可安装的兼容 wheel。

```python
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

CHECK_SCRIPT = r'''
from importlib import import_module, metadata
from pathlib import Path
import sys

distribution_name, expected_version, *import_names = sys.argv[1:]
try:
    distribution = metadata.distribution(distribution_name)
except metadata.PackageNotFoundError as exc:
    raise SystemExit(f"distribution not installed: {distribution_name}") from exc

if distribution.version != expected_version:
    raise SystemExit(
        f"version mismatch: expected {expected_version}, got {distribution.version}"
    )

recorded_files = distribution.files
if recorded_files is None:
    raise SystemExit("distribution metadata does not provide an installed file list")
installed_files = {Path(distribution.locate_file(item)).resolve() for item in recorded_files}
for import_name in import_names:
    module = import_module(import_name)
    origin = getattr(module, "__file__", None)
    if origin is None:
        raise SystemExit(f"import has no file origin (namespace package unsupported): {import_name}")
    module_path = Path(origin).resolve()
    if module_path not in installed_files:
        raise SystemExit(
            f"import file is not listed by this distribution: {import_name} -> {module_path}"
        )
    print(f"{import_name}: imported from isolated wheel installation")
'''


class SmokeFailure(Exception):
    """The wheel installed or failed its isolated import check."""


class InputError(Exception):
    """The wheel path or local test environment is invalid."""


def run_command(command: list[str], cwd: Path, timeout: int, label: str) -> str:
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise SmokeFailure(f"{label} timed out after {timeout} seconds") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "no output"
        raise SmokeFailure(f"{label} exited with {result.returncode}: {detail[-2000:]}")
    return result.stdout.strip()


def run_wheel_smoke(
    wheel: Path,
    distribution: str,
    expected_version: str,
    import_names: list[str],
    timeout: int = 120,
) -> dict[str, object]:
    wheel = wheel.resolve()
    if not wheel.is_file():
        raise InputError(f"wheel does not exist or is not a file: {wheel}")
    if wheel.suffix != ".whl":
        raise InputError(f"expected a .whl file: {wheel.name}")
    if not distribution.strip() or not expected_version.strip() or not import_names:
        raise InputError("distribution, version, and at least one import name are required")
    if not 1 <= timeout <= 600:
        raise InputError("timeout must be between 1 and 600 seconds")
    for name in import_names:
        if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", name, flags=re.ASCII):
            raise InputError(f"invalid import name: {name!r}")

    with tempfile.TemporaryDirectory(prefix="wheel-smoke-") as temp_name:
        root = Path(temp_name)
        env_dir = root / "venv"
        work_dir = root / "work"
        work_dir.mkdir()
        try:
            venv.EnvBuilder(with_pip=True).create(env_dir)
        except (OSError, subprocess.CalledProcessError, RuntimeError) as exc:
            raise InputError(f"cannot create temporary virtual environment: {exc}") from exc

        if sys.platform == "win32":
            python = env_dir / "Scripts" / "python.exe"
        else:
            python = env_dir / "bin" / "python"
        if not python.is_file():
            raise InputError(f"virtual environment interpreter not found: {python}")

        install_output = run_command(
            [
                str(python), "-m", "pip", "install", "--no-deps", "--no-index",
                "--disable-pip-version-check", str(wheel),
            ],
            cwd=work_dir,
            timeout=timeout,
            label="offline wheel installation",
        )
        check_output = run_command(
            [
                str(python), "-I", "-c", CHECK_SCRIPT,
                distribution, expected_version, *import_names,
            ],
            cwd=work_dir,
            timeout=timeout,
            label="isolated import check",
        )
        return {
            "status": "ok",
            "wheel": wheel.name,
            "distribution": distribution,
            "version": expected_version,
            "imports": import_names,
            "install_output": install_output[-1000:],
            "check_output": check_output,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install a wheel offline in a temporary venv and verify its imports."
    )
    parser.add_argument("wheel", type=Path, help="built .whl file")
    parser.add_argument("--distribution", required=True, help="distribution name from package metadata")
    parser.add_argument("--version", required=True, help="expected installed distribution version")
    parser.add_argument("--import-name", action="append", required=True, help="import name; repeat for multiple modules")
    parser.add_argument("--timeout", type=int, default=120, help="timeout per subprocess, 1-600 seconds")
    args = parser.parse_args(argv)

    try:
        result = run_wheel_smoke(
            args.wheel, args.distribution, args.version, args.import_name, args.timeout
        )
    except SmokeFailure as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 1
    except InputError as exc:
        print(json.dumps({"status": "input_error", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

例如项目发行名是 `sample-pkg`，导入名是 `sample_pkg`，版本为 `1.2.3`，运行：

```bash
python wheel_smoke.py dist/sample_pkg-1.2.3-py3-none-any.whl --distribution sample-pkg --version 1.2.3 --import-name sample_pkg
```

如果还要验证子模块，可以重复 `--import-name`：

```bash
python wheel_smoke.py dist/sample_pkg-1.2.3-py3-none-any.whl --distribution sample-pkg --version 1.2.3 --import-name sample_pkg --import-name sample_pkg.cli --import-name sample_pkg.resources
```

程序退出码固定为三类：`0` 表示安装、版本和导入位置检查全部通过；`1` 表示 wheel 安装或导入检查失败；`2` 表示输入文件、参数或临时虚拟环境本身不可用。自动发布脚本应根据退出码停止后续上传，而不是只搜索输出中的“success”。

## 回归测试

将下面文件保存为 `test_wheel_smoke.py`，与 `wheel_smoke.py` 放在同一目录。测试不需要网络，也不依赖真实 PyPI 包：它在临时目录里生成一个很小的测试 wheel，并为其中的文件写入有效的 `RECORD`，随后真实创建虚拟环境、调用 pip 安装并运行隔离导入。其余用例分别验证版本不符、模块缺失、错误地导入另一个发行包中的模块、wheel 不存在、非法导入名和完整命令行调用。

```python
from __future__ import annotations

import base64
import csv
import hashlib
import io
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from wheel_smoke import InputError, SmokeFailure, run_wheel_smoke


class WheelSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.wheel = self.root / "sample_pkg-1.2.3-py3-none-any.whl"
        self.make_wheel()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def make_wheel(self) -> None:
        files = {
            "sample_pkg/__init__.py": b"VALUE = 42\n",
            "sample_pkg-1.2.3.dist-info/METADATA": (
                b"Metadata-Version: 2.1\nName: sample-pkg\nVersion: 1.2.3\n"
            ),
            "sample_pkg-1.2.3.dist-info/WHEEL": (
                b"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
            ),
        }
        record = io.StringIO(newline="")
        writer = csv.writer(record, lineterminator="\n")
        for name, data in files.items():
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode("ascii").rstrip("=")
            writer.writerow([name, f"sha256={digest}", str(len(data))])
        writer.writerow(["sample_pkg-1.2.3.dist-info/RECORD", "", ""])
        files["sample_pkg-1.2.3.dist-info/RECORD"] = record.getvalue().encode("utf-8")
        with zipfile.ZipFile(self.wheel, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)

    def test_installed_wheel_imports_from_temporary_environment(self) -> None:
        result = run_wheel_smoke(self.wheel, "sample-pkg", "1.2.3", ["sample_pkg"])
        self.assertEqual(result["status"], "ok")
        self.assertIn("sample_pkg:", result["check_output"])

    def test_wrong_version_fails(self) -> None:
        with self.assertRaises(SmokeFailure):
            run_wheel_smoke(self.wheel, "sample-pkg", "9.9.9", ["sample_pkg"])

    def test_missing_import_fails(self) -> None:
        with self.assertRaises(SmokeFailure):
            run_wheel_smoke(self.wheel, "sample-pkg", "1.2.3", ["not_installed_module"])

    def test_import_from_another_distribution_fails(self) -> None:
        with self.assertRaises(SmokeFailure):
            run_wheel_smoke(self.wheel, "sample-pkg", "1.2.3", ["pip"])

    def test_missing_wheel_is_input_error(self) -> None:
        with self.assertRaises(InputError):
            run_wheel_smoke(self.root / "missing.whl", "sample-pkg", "1.2.3", ["sample_pkg"])

    def test_invalid_import_name_is_input_error(self) -> None:
        with self.assertRaises(InputError):
            run_wheel_smoke(self.wheel, "sample-pkg", "1.2.3", ["--help"])

    def test_cli_runs_end_to_end(self) -> None:
        script = Path(__file__).with_name("wheel_smoke.py")
        result = subprocess.run(
            [
                sys.executable, str(script), str(self.wheel),
                "--distribution", "sample-pkg", "--version", "1.2.3",
                "--import-name", "sample_pkg",
            ],
            cwd=self.root,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=180,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"status": "ok"', result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
```

执行语法检查和回归测试：

```bash
python -m py_compile wheel_smoke.py test_wheel_smoke.py
python -m unittest -v
```

## 工程思考

这个检查刻意使用已经构建好的 wheel，而不是直接从项目目录安装。它也没有调用 `pip install -e .`，因为可编辑安装的目的就是让导入指向工作树，恰好会掩盖本篇要发现的问题。对每次准备发布的文件执行检查，能把“源码测试通过”和“发布制品可导入”分成两条独立证据。

`--no-deps` 是一个有意的边界。它避免为了做一次冒烟检查而从网络解析依赖，也让测试结果更容易复现；但如果模块导入时必须依赖第三方库，脚本会报告导入失败。这不一定表示 wheel 本身损坏，也可能是测试环境没有安装运行依赖。此时应在受控的离线 wheelhouse 中准备依赖，再做独立的集成测试；不要简单删掉 `--no-deps` 后让发布门禁访问不受控的公网索引。

发行名和导入名也不一定相同。一个 distribution 可以提供多个顶层 import package，namespace package 甚至可能由多个 distribution 共同提供。本脚本读取 `importlib.metadata` 暴露的发行包文件清单，再检查导入模块的 `__file__` 是否属于该清单；它不重新计算文件哈希，也不替代上一层 `RECORD` 完整性校验。为了能比较单个文件，本脚本要求指定的导入模块具有 `__file__`，因此不支持 namespace package 的根包；可改为检查其中一个具体子模块，或为 namespace package 编写项目专用的 smoke check。这个限制是明确的，不应把一次普通模块导入测试宣传成对所有 Python 包结构都适用。

临时虚拟环境能隔离 Python 包安装位置，却不是操作系统级安全边界。恶意 wheel 可能包含启动时执行的 `.pth` 文件或其他副作用；`-I` 不会把不可信代码变安全。对来源不明的制品，应先在容器或虚拟机中施加网络、文件系统和权限限制，再进行动态测试。本文脚本的目标是避免源码树污染发布验收，不是分析恶意软件。

## 升级方向

可以把该脚本接在构建步骤之后：先构建 sdist 和 wheel，再对每个目标 Python 版本与平台分别执行安装冒烟检查；随后运行项目自己的最小功能测试、依赖集成测试和 API 兼容测试。若 wheel 含命令行入口，还应在临时环境中调用实际命令；若包含模板、证书或模型文件，应增加针对资源加载路径的检查。

发布前还应把最终 wheel 的 SHA-256、版本标签、构建提交和测试结果一起归档，并确保上传的就是刚才检查过的同一个文件。安装冒烟测试只能证明指定环境中的安装与导入路径符合预期，不能证明依赖没有漏洞、制品来自可信构建者，也不能替代 `RECORD`、签名或来源证明检查。

参考：

- [PyPA：Wheel distribution format](https://packaging.python.org/en/latest/specifications/binary-distribution-format/)
- [PyPA：Source distribution format](https://packaging.python.org/en/latest/specifications/source-distribution-format/)
- [Python：`importlib.metadata` 的 Distribution.files](https://docs.python.org/3.13/library/importlib.metadata.html#distribution-files)
- [Python：venv — Creation of virtual environments](https://docs.python.org/3.13/library/venv.html)
- [Python：命令行隔离模式 `-I`](https://docs.python.org/3.13/using/cmdline.html#cmdoption-I)
- [Python：site 与 `.pth` 启动文件](https://docs.python.org/3.13/library/site.html)
- [pip：`--no-deps` 与 `--no-index`](https://pip.pypa.io/en/stable/cli/pip_install/)
