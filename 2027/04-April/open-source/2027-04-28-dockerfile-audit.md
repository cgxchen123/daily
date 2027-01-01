---
title: "镜像别用 latest 跑 root：Dockerfile 静态审计"
date: 2027-04-28
category: open-source
tags: [open-source, docker, dockerfile, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 镜像别用 latest 跑 root：Dockerfile 静态审计

## 真实痛点

开源项目附带的 `Dockerfile` 常有这些毛病：`FROM python:latest` 今天能构建明天就变样；容器默认用 root 跑；`apt-get install` 完不清理 `/var/lib/apt/lists`，镜像白白胖几百 MB；`pip install` 没加 `--no-cache-dir`；更糟的是 `ENV API_KEY=...` 把密钥写进了镜像层。这些都能用静态文本分析查出来——不需要真的构建镜像。写一个 Dockerfile 解析器与审计规则集，把问题按行号列出来。

## 核心原理

- **`parse_instructions(text)`**：逐行处理，跳过空行与 `#` 注释；行尾 `\` 表示续行，把后续行拼成一条指令（记录起始行号）；指令名统一大写，返回 `{"line", "instruction", "args"}`。
- **`parse_stages(text)`**：从 `FROM` 指令提取镜像、`AS` 别名与行号；忽略 `--platform=...` 之类的选项。
- **`_is_pinned(image)`**：`scratch` 与含 `@sha256:` 的镜像视为已固定；否则看最后一个 `/` 后的部分是否有 `:` 标签且不是 `latest`。
- **`audit_dockerfile(text)`** 规则与 finding 名称：
  - `no-from`：没有任何 `FROM`；
  - `from-unpinned`：某个 `FROM` 的镜像没有固定标签或用了 `latest`；
  - `add-instead-of-copy`：用了 `ADD`（除非解压归档或拉取 URL，建议用 `COPY`）；
  - `secret-in-build`：`ARG`/`ENV` 声明的名字是 `PASSWORD`/`SECRET`/`TOKEN`/`API_KEY`/`PRIVATE_KEY` 或以对应后缀结尾（`TOKENIZER` 不会误报）；
  - `sudo-in-run`：`RUN` 里用 `sudo`；
  - `apt-cache-left`：`apt-get install` 后没有在同一条 `RUN` 里 `rm -rf /var/lib/apt/lists`；
  - `pip-cache-left`：`pip install` 没有 `--no-cache-dir`；
  - `curl-pipe-shell`：`curl`/`wget` 通过管道交给 `sh`/`bash`；
  - `runs-as-root`：最后一个 stage 没有 `USER`，或 `USER` 是 `root`/`0`（前面的 builder stage 不算数）；
  - `missing-healthcheck`：整个文件没有 `HEALTHCHECK`。
  - 返回 `{"ok", "findings": [{"rule", "line", "message"}], "stages"}`，`ok` 为 findings 为空。

## 完整可运行代码

保存为 `dockerfile_audit.py`，要求 Python 3.11+，只使用标准库。测试覆盖合规 Dockerfile 通过、指令解析与大小写、续行合并与起始行号、注释空行跳过、多阶段别名与 `--platform` 过滤、无标签与 `latest` 报未固定、digest 与 `scratch` 视为已固定、缺 `FROM`、`ADD`、`ARG`/`ENV` 秘密识别与行号、`TOKENIZER` 不误报、`sudo`、apt 未清理与已清理、pip 未加 `--no-cache-dir` 与已加、`curl | sh`、无 `USER`/显式 root、builder 的 `USER` 不影响最终 stage、缺 `HEALTHCHECK`，以及 finding 行号正确。

~~~bash
python -m unittest -v dockerfile_audit
~~~

完整代码如下：

~~~python
"""Static audit of Dockerfiles for common image hygiene problems."""

from __future__ import annotations

SECRET_NAMES = frozenset({"PASSWORD", "SECRET", "TOKEN", "API_KEY", "PRIVATE_KEY"})
SECRET_SUFFIXES = ("_PASSWORD", "_SECRET", "_TOKEN", "_API_KEY", "_PRIVATE_KEY")


def parse_instructions(text: str) -> list[dict]:
    instructions: list[dict] = []
    buffer: list[str] = []
    start_line = 0
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not buffer:
            start_line = number
        if line.endswith("\\"):
            buffer.append(line[:-1].rstrip())
            continue
        buffer.append(line)
        combined = " ".join(part for part in buffer if part).strip()
        buffer = []
        if not combined:
            continue
        parts = combined.split(None, 1)
        instructions.append(
            {
                "line": start_line,
                "instruction": parts[0].upper(),
                "args": parts[1] if len(parts) > 1 else "",
            }
        )
    if buffer:
        combined = " ".join(part for part in buffer if part).strip()
        if combined:
            parts = combined.split(None, 1)
            instructions.append(
                {
                    "line": start_line,
                    "instruction": parts[0].upper(),
                    "args": parts[1] if len(parts) > 1 else "",
                }
            )
    return instructions


def parse_stages(text: str) -> list[dict]:
    stages: list[dict] = []
    for item in parse_instructions(text):
        if item["instruction"] != "FROM":
            continue
        tokens = [token for token in item["args"].split() if not token.startswith("--")]
        image = tokens[0] if tokens else ""
        alias = None
        if len(tokens) >= 3 and tokens[1].upper() == "AS":
            alias = tokens[2]
        stages.append({"image": image, "alias": alias, "line": item["line"]})
    return stages


def _is_pinned(image: str) -> bool:
    if image == "scratch" or "@sha256:" in image:
        return True
    last = image.rsplit("/", 1)[-1]
    if ":" not in last:
        return False
    tag = last.split(":", 1)[1]
    return bool(tag) and tag != "latest"


def _declared_name(args: str) -> str:
    first = args.split()[0] if args.split() else ""
    return first.split("=", 1)[0].upper()


def _looks_like_secret(name: str) -> bool:
    return name in SECRET_NAMES or name.endswith(SECRET_SUFFIXES)


def audit_dockerfile(text: str) -> dict:
    instructions = parse_instructions(text)
    stages = parse_stages(text)
    findings: list[dict] = []
    if not stages:
        findings.append({"rule": "no-from", "line": 1, "message": "Dockerfile has no FROM instruction"})
    for stage in stages:
        if not _is_pinned(stage["image"]):
            findings.append(
                {
                    "rule": "from-unpinned",
                    "line": stage["line"],
                    "message": f"base image {stage['image']!r} is not pinned to a specific tag or digest",
                }
            )
    for item in instructions:
        instruction = item["instruction"]
        args = item["args"]
        lower = args.lower()
        if instruction == "ADD":
            findings.append(
                {
                    "rule": "add-instead-of-copy",
                    "line": item["line"],
                    "message": "prefer COPY over ADD unless extracting archives or fetching URLs",
                }
            )
        if instruction in ("ARG", "ENV") and _looks_like_secret(_declared_name(args)):
            findings.append(
                {
                    "rule": "secret-in-build",
                    "line": item["line"],
                    "message": f"possible secret in {instruction}: {args}",
                }
            )
        if instruction == "RUN":
            if "sudo " in lower or lower.startswith("sudo"):
                findings.append(
                    {"rule": "sudo-in-run", "line": item["line"], "message": "do not use sudo inside RUN"}
                )
            if "apt-get install" in lower and "rm -rf /var/lib/apt/lists" not in lower:
                findings.append(
                    {
                        "rule": "apt-cache-left",
                        "line": item["line"],
                        "message": "clean apt lists in the same RUN layer",
                    }
                )
            if "pip install" in lower and "--no-cache-dir" not in lower:
                findings.append(
                    {
                        "rule": "pip-cache-left",
                        "line": item["line"],
                        "message": "use pip install --no-cache-dir",
                    }
                )
            if ("curl " in lower or "wget " in lower) and any(
                pipe in lower for pipe in ("| sh", "| bash", "|sh", "|bash")
            ):
                findings.append(
                    {
                        "rule": "curl-pipe-shell",
                        "line": item["line"],
                        "message": "downloading and piping to a shell is unsafe",
                    }
                )
    last_stage_line = stages[-1]["line"] if stages else 0
    last_user = None
    for item in instructions:
        if item["instruction"] == "USER" and item["line"] > last_stage_line:
            last_user = item["args"].strip().split(":")[0].strip().lower()
    if stages and (last_user is None or last_user in ("root", "0")):
        findings.append(
            {
                "rule": "runs-as-root",
                "line": last_stage_line,
                "message": "final stage runs as root; add a non-root USER",
            }
        )
    if not any(item["instruction"] == "HEALTHCHECK" for item in instructions):
        findings.append({"rule": "missing-healthcheck", "line": 1, "message": "no HEALTHCHECK instruction"})
    return {"ok": not findings, "findings": findings, "stages": stages}


if __name__ == "__main__":
    import unittest

    GOOD = """\
FROM python:3.11-slim AS builder
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.11-slim
COPY --from=builder /app /app
USER app
HEALTHCHECK CMD curl -f http://localhost/ || exit 1
"""

    class DockerfileAuditTests(unittest.TestCase):
        def rules(self, text):
            return [finding["rule"] for finding in audit_dockerfile(text)["findings"]]

        def test_good_dockerfile_passes(self):
            result = audit_dockerfile(GOOD)
            self.assertTrue(result["ok"], result["findings"])
            self.assertEqual(result["findings"], [])

        def test_parse_instructions_basic(self):
            items = parse_instructions("from python:3.11\nRUN echo hi\n")
            self.assertEqual([item["instruction"] for item in items], ["FROM", "RUN"])
            self.assertEqual(items[0]["args"], "python:3.11")
            self.assertEqual(items[0]["line"], 1)

        def test_parse_instructions_joins_continuations(self):
            text = "RUN apt-get update \\\n    && apt-get install -y curl\n"
            items = parse_instructions(text)
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["line"], 1)
            self.assertIn("&& apt-get install -y curl", items[0]["args"])

        def test_parse_instructions_skips_comments_and_blanks(self):
            text = "# syntax=docker/dockerfile:1\n\nFROM alpine:3.20\n# comment\nRUN echo hi\n"
            items = parse_instructions(text)
            self.assertEqual([item["instruction"] for item in items], ["FROM", "RUN"])

        def test_parse_stages_with_alias_and_platform(self):
            text = (
                "FROM --platform=linux/amd64 python:3.11-slim AS builder\n"
                "FROM python:3.11-slim\n"
            )
            stages = parse_stages(text)
            self.assertEqual(len(stages), 2)
            self.assertEqual(stages[0]["image"], "python:3.11-slim")
            self.assertEqual(stages[0]["alias"], "builder")
            self.assertIsNone(stages[1]["alias"])

        def test_unpinned_from_without_tag(self):
            text = "FROM ubuntu\nUSER app\nHEALTHCHECK CMD true\n"
            self.assertIn("from-unpinned", self.rules(text))

        def test_unpinned_from_latest(self):
            text = "FROM python:latest\nUSER app\nHEALTHCHECK CMD true\n"
            self.assertIn("from-unpinned", self.rules(text))

        def test_digest_and_scratch_are_pinned(self):
            text = (
                "FROM python@sha256:" + "a" * 64 + "\nUSER app\nHEALTHCHECK CMD true\n"
            )
            self.assertNotIn("from-unpinned", self.rules(text))
            scratch = "FROM scratch\nCOPY app /app\nUSER app\nHEALTHCHECK CMD true\n"
            self.assertNotIn("from-unpinned", self.rules(scratch))

        def test_missing_from(self):
            self.assertIn("no-from", self.rules("RUN echo hi\n"))

        def test_add_instead_of_copy(self):
            text = "FROM alpine:3.20\nADD app /app\nUSER app\nHEALTHCHECK CMD true\n"
            self.assertIn("add-instead-of-copy", self.rules(text))

        def test_secret_in_env_and_arg(self):
            text = (
                "FROM alpine:3.20\n"
                "ARG DB_PASSWORD\n"
                "ENV API_KEY=abc123\n"
                "USER app\n"
                "HEALTHCHECK CMD true\n"
            )
            findings = audit_dockerfile(text)["findings"]
            secrets = [f for f in findings if f["rule"] == "secret-in-build"]
            self.assertEqual(len(secrets), 2)
            self.assertEqual([f["line"] for f in secrets], [2, 3])

        def test_tokenizer_is_not_flagged_as_secret(self):
            text = "FROM alpine:3.20\nENV TOKENIZER=bert\nUSER app\nHEALTHCHECK CMD true\n"
            self.assertNotIn("secret-in-build", self.rules(text))

        def test_sudo_in_run(self):
            text = "FROM alpine:3.20\nRUN sudo apk add curl\nUSER app\nHEALTHCHECK CMD true\n"
            self.assertIn("sudo-in-run", self.rules(text))

        def test_apt_cache_left_behind(self):
            text = "FROM debian:12\nRUN apt-get update && apt-get install -y curl\nUSER app\nHEALTHCHECK CMD true\n"
            self.assertIn("apt-cache-left", self.rules(text))

        def test_apt_cache_cleaned_is_ok(self):
            text = (
                "FROM debian:12\n"
                "RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*\n"
                "USER app\n"
                "HEALTHCHECK CMD true\n"
            )
            self.assertNotIn("apt-cache-left", self.rules(text))

        def test_pip_cache_left_behind(self):
            text = "FROM python:3.11-slim\nRUN pip install requests\nUSER app\nHEALTHCHECK CMD true\n"
            self.assertIn("pip-cache-left", self.rules(text))

        def test_pip_no_cache_dir_is_ok(self):
            text = "FROM python:3.11-slim\nRUN pip install --no-cache-dir requests\nUSER app\nHEALTHCHECK CMD true\n"
            self.assertNotIn("pip-cache-left", self.rules(text))

        def test_curl_pipe_shell(self):
            text = (
                "FROM alpine:3.20\n"
                "RUN curl -fsSL https://example.com/install.sh | sh\n"
                "USER app\n"
                "HEALTHCHECK CMD true\n"
            )
            self.assertIn("curl-pipe-shell", self.rules(text))

        def test_runs_as_root_without_user(self):
            text = "FROM alpine:3.20\nHEALTHCHECK CMD true\n"
            self.assertIn("runs-as-root", self.rules(text))

        def test_runs_as_root_explicit(self):
            for user in ("root", "0", "root:root"):
                text = f"FROM alpine:3.20\nUSER {user}\nHEALTHCHECK CMD true\n"
                self.assertIn("runs-as-root", self.rules(text), user)

        def test_builder_user_does_not_count_for_final_stage(self):
            text = (
                "FROM python:3.11-slim AS builder\nUSER builder\n"
                "FROM python:3.11-slim\nHEALTHCHECK CMD true\n"
            )
            self.assertIn("runs-as-root", self.rules(text))

        def test_missing_healthcheck(self):
            text = "FROM alpine:3.20\nUSER app\n"
            self.assertIn("missing-healthcheck", self.rules(text))

        def test_finding_line_numbers(self):
            text = "FROM ubuntu\nUSER app\nHEALTHCHECK CMD true\n"
            findings = audit_dockerfile(text)["findings"]
            self.assertEqual(findings[0]["rule"], "from-unpinned")
            self.assertEqual(findings[0]["line"], 1)

    unittest.main()
~~~

## 工程思考

把这些规则接进 CI 或 pre-commit，对 `Dockerfile` 与 `*.dockerfile` 跑一遍，`ok=False` 就阻断合并（`missing-healthcheck` 这类可按需降级为警告）。注意这是启发式检查：`ADD` 用于解压本地 tar 或拉取远程 URL 是合法用法，`HEALTHCHECK` 在 Kubernetes 环境里常被 liveness/readiness 探针替代——规则集应该允许按项目配置豁免。

秘密检查只能挡住「明文写在 Dockerfile 里」的情况，真正的构建期秘密应该用 BuildKit 的 `--mount=type=secret` 而不是 `ARG`/`ENV`。镜像固定标签后还要定期更新以获取安全补丁，可以配合 Dependabot 的 Docker 生态或 Renovate 自动升级 digest。

## 升级方向

可以支持解析 `.dockerignore` 是否漏掉 `.git`/密钥文件、检查多阶段 COPY 的 `--from` 引用是否存在、校验 `EXPOSE` 端口与 `HEALTHCHECK` 一致、输出 SARIF 报告接入代码扫描，以及按规则配置忽略列表。

## 参考资料

- [Dockerfile reference](https://docs.docker.com/reference/dockerfile/)
- [Docker Docs: Building best practices](https://docs.docker.com/build/building/best-practices/)
- [Docker Docs: Build secrets](https://docs.docker.com/build/building/secrets/)
- [Dockerfile reference: HEALTHCHECK](https://docs.docker.com/reference/dockerfile/#healthcheck)
