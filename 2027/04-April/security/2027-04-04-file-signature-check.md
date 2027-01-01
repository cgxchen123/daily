---
title: "上传文件别只看扩展名：魔数识别与一致性检查"
date: 2027-04-04
category: security
tags: [security, file-upload, magic-bytes, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 上传文件别只看扩展名：魔数识别与一致性检查

## 真实痛点

上传接口只检查扩展名，攻击者把可执行文件或 HTML 改成 `.png` 就能绕过；用户把 JPEG 命名成 `.png` 也会让下游图片处理报错。文件真实类型要看**文件头魔数**（magic bytes）：PNG 以 `\x89PNG\r\n\x1a\n` 开头，JPEG 以 `\xff\xd8\xff` 开头，PDF 以 `%PDF-` 开头，ZIP 以 `PK\x03\x04` 开头（docx/xlsx 也是 ZIP 容器），WebP/WAV/AVI 都是 `RIFF` 容器但第 9–12 字节的标签不同。写一个魔数识别器，再检查「声明的扩展名」与「真实类型」是否一致。

## 核心原理

- **`detect_signature(data)`**：
  - `RIFF` 开头且长度 ≥ 12：看 `data[8:12]`——`WEBP` → `webp`、`WAVE` → `wav`、`AVI ` → `avi`，其他 → `riff`；
  - 依次匹配签名表：PNG、JPEG（`\xff\xd8\xff`）、GIF87a/GIF89a、`%PDF-`、ZIP（`PK\x03\x04`）、gzip（`\x1f\x8b`）、bzip2（`BZh`）；
  - 都不匹配返回 `None`。
- **`expected_extensions(kind)`**：返回该类型允许的扩展名集合——`png` → `{".png"}`、`jpeg` → `{".jpg", ".jpeg"}`、`zip` → `{".zip", ".docx", ".xlsx", ".pptx", ".jar"}`、`webp`/`wav`/`avi` 各自对应；未知类型返回空集合。
- **`audit_upload(filename, data)`**：文件名转小写取扩展名（没有扩展名记 `(none)`）；魔数无法识别报 `unknown file signature`；扩展名不在允许集合里报 `extension X does not match signature Y`；一致返回空列表。

## 完整可运行代码

保存为 `file_signature_check.py`，要求 Python 3.11+，只使用标准库。测试覆盖 PNG、JPEG、GIF、PDF、ZIP、gzip、bzip2、WebP、WAV 识别，未知与空数据，PNG 配 `.png` 通过、大写扩展名通过、PNG 配 `.jpg` 被拒、无扩展名被拒、`.jpg` 与 `.jpeg` 都通过、`.docx` 作为 ZIP 容器通过、纯文本被拒，以及 `expected_extensions` 查询。

~~~bash
python -m unittest -v file_signature_check
~~~

完整代码如下：

~~~python
"""按文件头魔数识别真实类型，并检查扩展名是否一致。"""

_SIGNATURES = [
    (b"\x89PNG\r\n\x1a\n", "png", {".png"}),
    (b"\xff\xd8\xff", "jpeg", {".jpg", ".jpeg"}),
    (b"GIF87a", "gif", {".gif"}),
    (b"GIF89a", "gif", {".gif"}),
    (b"%PDF-", "pdf", {".pdf"}),
    (b"PK\x03\x04", "zip", {".zip", ".docx", ".xlsx", ".pptx", ".jar"}),
    (b"\x1f\x8b", "gzip", {".gz", ".tgz"}),
    (b"BZh", "bzip2", {".bz2"}),
]


def detect_signature(data):
    if data.startswith(b"RIFF") and len(data) >= 12:
        tag = data[8:12]
        if tag == b"WEBP":
            return "webp"
        if tag == b"WAVE":
            return "wav"
        if tag == b"AVI ":
            return "avi"
        return "riff"
    for magic, kind, _extensions in _SIGNATURES:
        if data.startswith(magic):
            return kind
    return None


def expected_extensions(kind):
    if kind == "webp":
        return {".webp"}
    if kind == "wav":
        return {".wav"}
    if kind == "avi":
        return {".avi"}
    for _magic, name, extensions in _SIGNATURES:
        if name == kind:
            return set(extensions)
    return set()


def audit_upload(filename, data):
    name = filename.lower()
    ext = "." + name.rsplit(".", 1)[1] if "." in name else ""
    kind = detect_signature(data)
    if kind is None:
        return ["unknown file signature"]
    if ext not in expected_extensions(kind):
        return [f"extension {ext or '(none)'} does not match signature {kind}"]
    return []


if __name__ == "__main__":
    import unittest

    PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
    GIF = b"GIF89a" + b"\x00" * 16
    PDF = b"%PDF-1.7\n" + b"\x00" * 16
    ZIP = b"PK\x03\x04" + b"\x00" * 16
    GZIP = b"\x1f\x8b\x08" + b"\x00" * 16
    BZIP2 = b"BZh9" + b"\x00" * 16
    WEBP = b"RIFF" + b"\x00" * 4 + b"WEBP" + b"\x00" * 8
    WAV = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 8

    class FileSignatureCheckTest(unittest.TestCase):
        def test_detect_png(self):
            self.assertEqual(detect_signature(PNG), "png")

        def test_detect_jpeg(self):
            self.assertEqual(detect_signature(JPEG), "jpeg")

        def test_detect_gif(self):
            self.assertEqual(detect_signature(GIF), "gif")

        def test_detect_pdf(self):
            self.assertEqual(detect_signature(PDF), "pdf")

        def test_detect_zip(self):
            self.assertEqual(detect_signature(ZIP), "zip")

        def test_detect_gzip(self):
            self.assertEqual(detect_signature(GZIP), "gzip")

        def test_detect_bzip2(self):
            self.assertEqual(detect_signature(BZIP2), "bzip2")

        def test_detect_webp(self):
            self.assertEqual(detect_signature(WEBP), "webp")

        def test_detect_wav(self):
            self.assertEqual(detect_signature(WAV), "wav")

        def test_detect_unknown(self):
            self.assertIsNone(detect_signature(b"hello world"))
            self.assertIsNone(detect_signature(b""))

        def test_png_with_png_extension_ok(self):
            self.assertEqual(audit_upload("logo.png", PNG), [])

        def test_uppercase_extension_ok(self):
            self.assertEqual(audit_upload("LOGO.PNG", PNG), [])

        def test_png_named_jpg_rejected(self):
            self.assertEqual(audit_upload("logo.jpg", PNG), ["extension .jpg does not match signature png"])

        def test_no_extension_rejected(self):
            self.assertEqual(audit_upload("logo", PNG), ["extension (none) does not match signature png"])

        def test_jpg_and_jpeg_both_ok(self):
            self.assertEqual(audit_upload("a.jpg", JPEG), [])
            self.assertEqual(audit_upload("a.jpeg", JPEG), [])

        def test_docx_is_zip_container(self):
            self.assertEqual(audit_upload("report.docx", ZIP), [])

        def test_unknown_data_rejected(self):
            self.assertEqual(audit_upload("notes.txt", b"just text"), ["unknown file signature"])

        def test_expected_extensions(self):
            self.assertEqual(expected_extensions("png"), {".png"})
            self.assertEqual(expected_extensions("webp"), {".webp"})
            self.assertEqual(expected_extensions("unknown"), set())

    unittest.main()
~~~

## 工程思考

魔数校验能挡住「改扩展名」这类低级绕过，但不是完整的上传安全方案：OWASP 建议至少做三层——扩展名白名单、魔数/内容类型校验、存储时重命名并用随机文件名、禁止执行权限，最好再用 ClamAV 之类做病毒扫描。**不要信任客户端传的 `Content-Type`**，它和扩展名一样可以伪造。图片还可以用 Pillow 重新编码一次（彻底去掉隐藏在文件尾部的恶意数据）。

`audit_upload` 把 `.docx` 归为 ZIP 容器是合理近似：Office 文档本质是 ZIP，但并非所有 ZIP 都是合法 docx——更严格可以用 `zipfile` 检查内部是否有 `[Content_Types].xml`。`RIFF` 家族只识别了三种常见类型，其他标签返回 `riff` 后 `expected_extensions` 为空，会报不匹配，这是偏保守的行为。

## 升级方向

可以加更多签名（MP4、MP3、WOFF、ELF、PE）、用 `zipfile` 深入校验 Office 文档结构、限制文件大小与图片尺寸、集成病毒扫描，以及把检测结果与 `Content-Type` 交叉比对。

## 参考资料

- [Wikipedia: List of file signatures](https://en.wikipedia.org/wiki/List_of_file_signatures)
- [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
- [W3C: Portable Network Graphics (PNG) Specification (Third Edition)](https://www.w3.org/TR/png-3/)
- [Google Developers: WebP RIFF Container](https://developers.google.com/speed/webp/docs/riff_container)
- [Python: Built-in Types — bytes](https://docs.python.org/3/library/stdtypes.html#bytes)
