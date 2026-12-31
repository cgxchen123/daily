---
title: "拿到一个 LICENSE 文件：识别协议与版权年份"
date: 2027-03-07
category: open-source
tags: [open-source, license, compliance, python]
difficulty: intermediate
reading_time: 8
python_version: "3.11+"
dependencies: []
series: "Daily-Tech-Share"
---

# 拿到一个 LICENSE 文件：识别协议与版权年份

## 真实痛点

接手一个仓库或引入一个依赖，第一件事是看 LICENSE 文件，但文件本身没有写「这是 MIT」——只有一大段法律文本。要判断它到底是 MIT、BSD-3-Clause 还是 BSD-2-Clause（差一句「Neither the name of」就差很多），要人眼逐句比对；还要看版权行写的是哪一年、谁是持有人，年份过期或缺失在合规检查里都是问题。写一个识别器：用每个协议的特征短语判断 SPDX 标识，再用正则提取版权行的年份区间与持有人。

## 核心原理

- **`identify_license(text)`**：把文本转小写并压缩空白，按顺序检查特征短语表，要求该协议的全部关键词都出现：
  - `Apache-2.0`：`apache license` + `version 2.0`；
  - `MIT`：`permission is hereby granted, free of charge` + `the software is provided`；
  - `BSD-3-Clause`：`redistribution and use in source and binary forms` + `neither the name of`；
  - `BSD-2-Clause`：只有 `redistribution and use in source and binary forms`；
  - `ISC`：`permission to use, copy, modify, and/or distribute this software`；
  - `MPL-2.0`、`LGPL-3.0`、`GPL-3.0`、`GPL-2.0`、`Unlicense` 各自的关键词。
  - 顺序上 BSD-3 必须排在 BSD-2 前面，LGPL 与 GPL 的特征不重叠；都不匹配返回 `UNKNOWN`。
- **`copyright_lines(text)`**：逐行匹配 `copyright` 后跟可选 `(c)`/`©`、起始年份、可选 `-` 或 `–` 连接的结束年份、持有人名称；返回 `{"start", "end", "holder", "raw"}` 列表，单年份时 `start == end`，持有人去掉尾部句点。
- **`audit_license(text)`**：返回 `{"license", "copyright", "issues"}`；协议未识别报 `unrecognized license text`；除 `Unlicense`、`CC0-1.0` 外缺少版权行报 `missing copyright line`。

## 完整可运行代码

保存为 `license_identify.py`，要求 Python 3.11+，只使用标准库。测试覆盖 MIT、Apache-2.0、BSD-3-Clause、BSD-2-Clause、ISC、GPL-3.0、GPL-2.0、LGPL-3.0、MPL-2.0、Unlicense 识别，未知文本，单年份与年份范围版权行、多行版权行，以及 MIT 缺版权行、Unlicense 无版权行、未知协议三种审计结果。

~~~bash
python -m unittest -v license_identify
~~~

完整代码如下：

~~~python
"""识别 LICENSE 文本对应的开源协议，并提取版权行。"""

import re

_PATTERNS = [
    ("Apache-2.0", ["apache license", "version 2.0"]),
    ("MIT", ["permission is hereby granted, free of charge", "the software is provided"]),
    ("BSD-3-Clause", ["redistribution and use in source and binary forms", "neither the name of"]),
    ("BSD-2-Clause", ["redistribution and use in source and binary forms"]),
    ("ISC", ["permission to use, copy, modify, and/or distribute this software"]),
    ("MPL-2.0", ["mozilla public license version 2.0"]),
    ("LGPL-3.0", ["gnu lesser general public license", "version 3"]),
    ("GPL-3.0", ["gnu general public license", "version 3"]),
    ("GPL-2.0", ["gnu general public license", "version 2"]),
    ("Unlicense", ["this is free and unencumbered software released into the public domain"]),
]

_COPYRIGHT_RE = re.compile(
    r"copyright\s*(?:\(c\)|©)?\s*(\d{4})(?:\s*[-–]\s*(\d{4}))?\s+(.+?)\s*$",
    re.IGNORECASE,
)


def identify_license(text):
    normalized = " ".join(text.lower().split())
    for license_id, keywords in _PATTERNS:
        if all(keyword in normalized for keyword in keywords):
            return license_id
    return "UNKNOWN"


def copyright_lines(text):
    found = []
    for line in text.splitlines():
        match = _COPYRIGHT_RE.search(line.strip())
        if not match:
            continue
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else start
        holder = match.group(3).strip().rstrip(".")
        found.append({"start": start, "end": end, "holder": holder, "raw": line.strip()})
    return found


def audit_license(text):
    license_id = identify_license(text)
    copyrights = copyright_lines(text)
    issues = []
    if license_id == "UNKNOWN":
        issues.append("unrecognized license text")
    if license_id not in ("Unlicense", "CC0-1.0") and not copyrights:
        issues.append("missing copyright line")
    return {"license": license_id, "copyright": copyrights, "issues": issues}


if __name__ == "__main__":
    import unittest

    MIT = """MIT License

Copyright (c) 2024 Alice

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND.
"""

    APACHE = """Apache License
Version 2.0, January 2004
http://www.apache.org/licenses/
"""

    BSD3 = """Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:
Neither the name of the copyright holder nor the names of its contributors
may be used to endorse or promote products derived from this software.
"""

    BSD2 = """Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met.
"""

    GPL3 = """GNU GENERAL PUBLIC LICENSE
Version 3, 29 June 2007
"""

    GPL2 = """GNU GENERAL PUBLIC LICENSE
Version 2, June 1991
"""

    class LicenseIdentifyTest(unittest.TestCase):
        def test_identify_mit(self):
            self.assertEqual(identify_license(MIT), "MIT")

        def test_identify_apache(self):
            self.assertEqual(identify_license(APACHE), "Apache-2.0")

        def test_identify_bsd3(self):
            self.assertEqual(identify_license(BSD3), "BSD-3-Clause")

        def test_identify_bsd2(self):
            self.assertEqual(identify_license(BSD2), "BSD-2-Clause")

        def test_identify_isc(self):
            text = "Permission to use, copy, modify, and/or distribute this software for any purpose is hereby granted."
            self.assertEqual(identify_license(text), "ISC")

        def test_identify_gpl3(self):
            self.assertEqual(identify_license(GPL3), "GPL-3.0")

        def test_identify_gpl2(self):
            self.assertEqual(identify_license(GPL2), "GPL-2.0")

        def test_identify_lgpl3(self):
            text = "GNU LESSER GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007"
            self.assertEqual(identify_license(text), "LGPL-3.0")

        def test_identify_mpl2(self):
            self.assertEqual(identify_license("Mozilla Public License Version 2.0"), "MPL-2.0")

        def test_identify_unlicense(self):
            text = "This is free and unencumbered software released into the public domain."
            self.assertEqual(identify_license(text), "Unlicense")

        def test_identify_unknown(self):
            self.assertEqual(identify_license("All rights reserved."), "UNKNOWN")

        def test_copyright_single_year(self):
            found = copyright_lines("Copyright (c) 2024 Alice")
            self.assertEqual(found[0]["start"], 2024)
            self.assertEqual(found[0]["end"], 2024)
            self.assertEqual(found[0]["holder"], "Alice")

        def test_copyright_year_range(self):
            found = copyright_lines("Copyright 2020-2024 Bob.")
            self.assertEqual((found[0]["start"], found[0]["end"]), (2020, 2024))
            self.assertEqual(found[0]["holder"], "Bob")

        def test_copyright_multiple_lines(self):
            text = "Copyright (c) 2024 Alice\nCopyright (c) 2025 Bob\n"
            self.assertEqual([item["holder"] for item in copyright_lines(text)], ["Alice", "Bob"])

        def test_audit_mit_without_copyright(self):
            text = MIT.replace("Copyright (c) 2024 Alice", "")
            result = audit_license(text)
            self.assertEqual(result["license"], "MIT")
            self.assertIn("missing copyright line", result["issues"])

        def test_audit_unlicense_without_copyright_clean(self):
            text = "This is free and unencumbered software released into the public domain."
            result = audit_license(text)
            self.assertEqual(result["issues"], [])

        def test_audit_unknown_license(self):
            result = audit_license("All rights reserved.")
            self.assertIn("unrecognized license text", result["issues"])

    unittest.main()
~~~

## 工程思考

特征短语匹配是启发式：它适合区分常见协议，但不是法律鉴定。真实合规扫描应该用 SPDX 官方许可证文本做精确匹配或使用 `licensee`、`scancode-toolkit` 这类工具。版权行的年份范围也不能直接当成有效期——版权保护期通常到作者去世后若干年，文件里的年份只是声明。多行版权行（`Copyright (c) 2024` 换行写持有人）这个解析器识别不了，需要人工复核。

`audit_license` 的「除 Unlicense/CC0 外必须有版权行」是简化规则：CC0 通常也没有版权行，所以提前列入了豁免；如果团队要求所有文件都有版权声明，可以按规范调整。

## 升级方向

可以接入 SPDX 许可证文本做精确匹配、支持多行版权声明、检查 LICENSE 与 `pyproject.toml`/`package.json` 声明的协议是否一致、扫描仓库里每个源文件的 SPDX 头。

## 参考资料

- [SPDX License List](https://spdx.org/licenses/)
- [Choose a License](https://choosealicense.com/)
- [Open Source Initiative: Licenses](https://opensource.org/licenses)
- [GitHub Docs: Licensing a repository](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)
- [The MIT License — OSI](https://opensource.org/license/mit)
