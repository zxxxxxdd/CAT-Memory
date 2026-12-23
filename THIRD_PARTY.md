# 许可与来源 / Notices

本仓库中的项目原创源码、适配层、合成示例及文档按根目录 MIT 许可分发。MIT 不改变外部模型、服务、数据集、运行时或第三方代码的许可。此包不含外部权重、提供商 SDK、官方竞赛 harness 或其评测提示词/标准答案。

- `whale_reader`、`xj_continuity`（包含 `_core`）来自小鲸自己的历史读取器与第二遍选证工程；不是直接把同名开源 AI 框架打包。两份相同的农历月份起始表是 1901–2100 的日期事实，可使用本仓库 `tools/calendar.ps1` 与 .NET 自带 `ChineseLunisolarCalendar` 重新生成；不含 .NET 实现或农历库。
- `bench/` 使用评测方的接口。官方 [chat-memory-benchmark](https://github.com/Ornn8/chat-memory-benchmark) 的代码、数据、评分器、提示词与标注由使用者按其条款单独取得。本仓库仅实现调用，不对其授予 MIT 许可。
- BGE 路线依赖使用者取得的本地 ONNX 与 tokenizer；冻结输入的准确 SHA256 见 `native_bge.py`。未核定唯一下载来源和可再分发权限，因此不提供镜像或权重。
- 稠密路线使用 [Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) 格式，可选排名器使用 [Qwen3-Reranker-0.6B](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) 格式。只提供版本和文件指纹。使用者应按各原始版本模型卡、许可证取得权重。`llama.cpp`、可选量化模型同理，都不随包分发。
- NumPy、ONNX Runtime、Hugging Face Tokenizers/Transformers、safetensors、PyTorch、setuptools 均为外部安装依赖，并非 vendored 源码。DeepSeek、百炼、OpenCode 等若用于另行测评，其账号、配额、数据处理与使用条款独立于本仓库。

本版本为研究快照，不宜直接接入含私人数据的业务。历史原文会出现在本地参考、缓存与答题输入中。只有用户授权的合成数据才应交给外部服务。
