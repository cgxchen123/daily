---
title: "扩展名会骗人：用魔数识别文件真实类型再决定是否接收"
date: 2026-11-30
category: security
tags: [security, upload, magic-bytes, python]
difficulty: beginner
reading_time: 7
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 扩展名会骗人：用魔数识别文件真实类型再决定是否接收

> 补档说明：本文归档日期为 2026-11-30；实际发布时间以 Git 提交记录为准，不表示文章在归档日期当天发布。

## 真实痛点

上传接口最常见的写法是看文件名后缀：`if filename.endswith(".png")`。可后缀只是字符串，把任意内容改名成 `avatar.png` 就能通过；浏览器提交的 `Content-Type` 同样由客户端决定，不能当作证据。结果是把可执行文件、HTML 或超大文件收进了本该只放图片的目录。

文件名本身也可能带攻击：`../../etc/cron.d/evil.png`、`C:\Users\a\my photo.png`、`..`。直接拿原始文件名拼存储路径，轻则写到别的目录，重则覆盖系统文件。

真正的类型要看文件内容开头的几个字节——魔数（magic bytes）。PNG 永远以 `\x89PNG\r\n\x1a\n` 开头，PDF 以 `%PDF-` 开头，JPEG 以 `\xff\xd8\xff` 开头。用几十行 Python 就能在保存之前完成“魔数识别 + 扩展名一致性 + 大小限制 + 文件名清理”，并把所有问题一次性报告出来。

## 核心原理

- **魔数签名表**：`MAGIC_SIGNATURES` 列出每种类型的一个或多个前缀字节；`detect_type(data)` 只看开头，匹配不到返回 `None`。GIF 有 `GIF87a` 和 `GIF89a` 两种；ZIP 以 `PK\x03\x04`（本地文件头）或 `PK\x05\x06`（空归档）开头。
- **扩展名规范化**：`extension_of()` 只取最后一段并转小写；`jpeg` 作为 `jpg` 的别名。扩展名必须在 `UploadPolicy.allowed_extensions()` 里。
- **内容与扩展名一致**：检测出的类型要在白名单内，且与扩展名指向的类型相同，否则报 `extension '.jpg' does not match detected type 'png'`。
- **文件名清理**：`sanitize_filename()` 同时按 `/` 和 `\` 切分取最后一段，把非字母数字与 `._-` 的字符替换成 `_`，去掉首尾的点；空名、`.`、`..` 直接判为空。
- **大小与空文件**：空文件报错；超过 `max_bytes` 报错，且不再继续判断签名，避免对大文件做无谓解析。
- **一次收集全部问题**：`validate_upload()` 不提前抛出，所有检查结束后抛 `UploadError(problems)`，调用方可以一次性返回给用户。

## 完整可运行代码

保存为 `upload_guard.py`，要求 Python 3.11+，只使用标准库。测试覆盖合法 PNG/JPEG 上传、扩展名与内容不一致、未知签名、不允许的扩展名与类型、空文件、大小上限、文件名清理、`.`/`..` 拒绝以及所有格式的魔数识别。

~~~bash
python -m unittest -v upload_guard
~~~

完整代码如下：

~~~python
from __future__ import annotations

import unittest
from dataclasses import dataclass

MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "gif": (b"GIF87a", b"GIF89a"),
    "pdf": (b"%PDF-",),
    "zip": (b"PK\x03\x04", b"PK\x05\x06"),
}
EXTENSION_ALIASES = {"jpeg": "jpg"}


class UploadError(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = list(problems)


@dataclass(frozen=True)
class UploadPolicy:
    allowed_types: tuple[str, ...] = ("png", "jpg", "gif", "pdf", "zip")
    max_bytes: int = 5 * 1024 * 1024

    def allowed_extensions(self) -> set[str]:
        extensions = set(self.allowed_types)
        if "jpg" in extensions:
            extensions.add("jpeg")
        return extensions


@dataclass(frozen=True)
class ValidatedUpload:
    filename: str
    kind: str
    size: int


def detect_type(data: bytes) -> str | None:
    for kind, signatures in MAGIC_SIGNATURES.items():
        if any(data.startswith(signature) for signature in signatures):
            return kind
    return None


def sanitize_filename(name: str) -> str:
    base = name.replace("\\", "/").split("/")[-1].strip()
    if base in ("", ".", ".."):
        return ""
    cleaned = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in base)
    return cleaned.strip(".")


def extension_of(name: str) -> str:
    base = name.replace("\\", "/").split("/")[-1]
    if "." not in base:
        return ""
    return base.rsplit(".", 1)[1].lower()


def validate_upload(filename: str, data: bytes, policy: UploadPolicy | None = None) -> ValidatedUpload:
    policy = policy or UploadPolicy()
    problems: list[str] = []
    safe_name = sanitize_filename(filename)
    if not safe_name:
        problems.append("filename: empty after sanitization")
        extension = ""
    else:
        extension = extension_of(safe_name)
        if extension not in policy.allowed_extensions():
            problems.append(f"filename: extension '{extension}' is not allowed")
    kind: str | None = None
    if not data:
        problems.append("content: file is empty")
    else:
        if len(data) > policy.max_bytes:
            problems.append(f"content: size {len(data)} exceeds limit {policy.max_bytes}")
        kind = detect_type(data)
        if kind is None:
            problems.append("content: unrecognized file signature")
        elif kind not in policy.allowed_types:
            problems.append(f"content: type '{kind}' is not allowed")
        elif extension and EXTENSION_ALIASES.get(extension, extension) != kind:
            problems.append(f"content: extension '.{extension}' does not match detected type '{kind}'")
    if problems:
        raise UploadError(problems)
    assert kind is not None
    return ValidatedUpload(filename=safe_name, kind=kind, size=len(data))


class UploadGuardTests(unittest.TestCase):
    PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
    JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 8
    GIF = b"GIF89a" + b"\x00" * 8
    PDF = b"%PDF-1.7\n" + b"\x00" * 8
    ZIP = b"PK\x03\x04" + b"\x00" * 8

    def test_valid_png_upload_is_accepted(self) -> None:
        result = validate_upload("avatar.png", self.PNG)
        self.assertEqual(result.filename, "avatar.png")
        self.assertEqual(result.kind, "png")
        self.assertEqual(result.size, len(self.PNG))

    def test_jpeg_alias_is_accepted(self) -> None:
        result = validate_upload("photo.jpeg", self.JPG)
        self.assertEqual(result.kind, "jpg")
        self.assertEqual(result.filename, "photo.jpeg")

    def test_extension_must_match_content(self) -> None:
        with self.assertRaises(UploadError) as ctx:
            validate_upload("photo.jpg", self.PNG)
        self.assertEqual(ctx.exception.problems, ["content: extension '.jpg' does not match detected type 'png'"])

    def test_unknown_signature_is_rejected(self) -> None:
        with self.assertRaises(UploadError) as ctx:
            validate_upload("notes.pdf", b"just some text")
        self.assertEqual(ctx.exception.problems, ["content: unrecognized file signature"])

    def test_disallowed_extension_and_unknown_content_are_both_reported(self) -> None:
        with self.assertRaises(UploadError) as ctx:
            validate_upload("installer.exe", b"MZ\x90\x00")
        self.assertEqual(
            ctx.exception.problems,
            ["filename: extension 'exe' is not allowed", "content: unrecognized file signature"],
        )

    def test_empty_file_is_rejected(self) -> None:
        with self.assertRaises(UploadError) as ctx:
            validate_upload("empty.png", b"")
        self.assertEqual(ctx.exception.problems, ["content: file is empty"])

    def test_size_limit_is_enforced(self) -> None:
        policy = UploadPolicy(max_bytes=8)
        with self.assertRaises(UploadError) as ctx:
            validate_upload("big.png", self.PNG, policy)
        self.assertEqual(ctx.exception.problems, [f"content: size {len(self.PNG)} exceeds limit 8"])
        self.assertEqual(validate_upload("small.png", self.PNG[:8], policy).size, 8)

    def test_disallowed_type_is_rejected_even_with_matching_extension(self) -> None:
        policy = UploadPolicy(allowed_types=("png",))
        with self.assertRaises(UploadError) as ctx:
            validate_upload("doc.pdf", self.PDF, policy)
        self.assertEqual(ctx.exception.problems, ["filename: extension 'pdf' is not allowed", "content: type 'pdf' is not allowed"])

    def test_filename_is_sanitized(self) -> None:
        self.assertEqual(sanitize_filename("../../etc/photo.png"), "photo.png")
        self.assertEqual(sanitize_filename("C:\\Users\\a\\my photo.png"), "my_photo.png")
        self.assertEqual(sanitize_filename(".."), "")
        self.assertEqual(sanitize_filename("   "), "")
        result = validate_upload("folder/sub/avatar.png", self.PNG)
        self.assertEqual(result.filename, "avatar.png")

    def test_dot_only_filename_is_rejected(self) -> None:
        with self.assertRaises(UploadError) as ctx:
            validate_upload("..", self.PNG)
        self.assertEqual(ctx.exception.problems, ["filename: empty after sanitization"])

    def test_detect_type_covers_all_supported_formats(self) -> None:
        self.assertEqual(detect_type(self.PNG), "png")
        self.assertEqual(detect_type(self.JPG), "jpg")
        self.assertEqual(detect_type(self.GIF), "gif")
        self.assertEqual(detect_type(self.PDF), "pdf")
        self.assertEqual(detect_type(self.ZIP), "zip")
        self.assertIsNone(detect_type(b""))

    def test_gif87a_and_gif89a_are_both_recognized(self) -> None:
        self.assertEqual(detect_type(b"GIF87a" + b"\x00" * 4), "gif")
        self.assertEqual(detect_type(self.GIF), "gif")


if __name__ == "__main__":
    unittest.main()

~~~

## 工程思考

真实上传入口通常是流式的：先读前 16 字节判断魔数，超过大小上限就中断读取并删除临时文件，全部通过后再重命名到最终位置。不要把整个文件读进内存再校验——本文的 `data: bytes` 接口适合小文件或已经落到临时文件后的一次性检查。

魔数只能证明“开头像这种格式”，不能证明文件安全：构造一个合法 PNG 头后面跟任意数据同样能通过 `detect_type`。如果下游有图片解码器、PDF 渲染器，最好在通过校验后重新编码或交给沙箱处理。文件名只用于展示和下载时的 `Content-Disposition`，存储路径建议用随机 ID 或内容哈希，避免同名覆盖与路径问题。

错误消息里不要回显文件内容，也不要信任原始文件名出现在 HTML 里。`UploadError.problems` 都是固定模板加扩展名、类型、长度等有限字段，可以直接返回给前端。

## 升级方向

可以按业务增加 WebP、SVG（需要额外检查脚本与外部引用）、Office 文档（ZIP 容器需进一步检查内部结构）；把 `UploadPolicy` 改成按用户角色或接口区分的多套策略；配合杀毒引擎或云存储的内容检查；记录每次拒绝的原因用于监控异常上传行为。

## 参考资料

- [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
- [List of file signatures](https://en.wikipedia.org/wiki/List_of_file_signatures)
- [Python bytes.startswith](https://docs.python.org/3/library/stdtypes.html#bytes.startswith)
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python unittest](https://docs.python.org/3/library/unittest.html)
