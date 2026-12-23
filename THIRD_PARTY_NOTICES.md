# THIRD_PARTY_NOTICES

本项目以 MIT License 发布。以下第三方依赖未修改源码，仅通过 Python 包管理器引用；版本号为编写报告时的实测环境（Python 3.11.9，Windows）。许可证信息通过 `importlib.metadata` 读取包元数据并与 PyPI 项目页核对。

## 运行时依赖

| 依赖 | 实测版本 | 许可证 | 版权/来源 |
|---|---:|---|---|
| PyYAML | 6.0.4 | MIT | <https://pypi.org/project/PyYAML/> / <https://github.com/yaml/pyyaml> |
| python-dotenv | 1.2.4 | BSD-3-Clause | <https://pypi.org/project/python-dotenv/> / <https://github.com/theskumar/python-dotenv> |
| rich | 15.0.0 | MIT | <https://pypi.org/project/rich/> / <https://github.com/Textualize/rich> |
| markdown-it-py | 4.2.0 | MIT | <https://pypi.org/project/markdown-it-py/> |
| mdurl | 0.1.2 | MIT | <https://pypi.org/project/mdurl/> |
| Pygments | 2.21.0 | BSD-2-Clause | <https://pypi.org/project/Pygments/> |
| colorama（Windows 终端相关依赖） | 0.4.6 | BSD-3-Clause | <https://pypi.org/project/colorama/> |

## 开发与测试依赖

| 依赖 | 实测版本 | 许可证 | 版权/来源 |
|---|---:|---|---|
| pytest | 9.2.0 | MIT | <https://pypi.org/project/pytest/> |
| pytest-cov | 7.1.0 | MIT | <https://pypi.org/project/pytest-cov/> |
| coverage | 7.17.4 | Apache-2.0 | <https://pypi.org/project/coverage/> |
| pluggy | 1.7.0 | MIT | <https://pypi.org/project/pluggy/> |
| iniconfig | 2.3.1 | MIT | <https://pypi.org/project/iniconfig/> |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause | <https://pypi.org/project/packaging/> |
| Pillow（仅用于生成架构图） | 11.3.0 | MIT-CMU | <https://pypi.org/project/pillow/> / <https://github.com/python-pillow/Pillow> |

说明：

- 上述许可证均为宽松开源许可证，与本项目 MIT 分发兼容；项目没有引入 GPL/AGPL 代码。
- 各依赖的完整许可证文本以其发行包中的 `LICENSE` 文件及 PyPI 项目页为准；再分发时请保留对应版权与许可声明。
- 模型服务由用户自行申请和调用，不随本项目分发。在线模式会访问智谱 BigModel 的 OpenAI 兼容接口 `https://open.bigmodel.cn/api/paas/v4/chat/completions`，数据处理受服务方条款约束；默认不发送文件内容，详见 README 与 `docs/security_review.md`。
