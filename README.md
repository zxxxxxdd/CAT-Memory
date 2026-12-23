# CAT-Memory — Contextual Associative Trace

CAT-Memory（上下文关联溯源）是源于小鲸的长期对话记忆研究架构；原 Python 包名 xiaojing-memory 与运行入口保持兼容。

给一段按时间排列的中文对话和一个当前问题，返回**此刻可见的旧话原文、它们属于哪些轮次，以及交给答题模型的参考**。它本身不替用户回答问题，不连接 QQ，也不是在线小鲸的生产代码。

本候选（0.1.0rc2）修订了 2.2 研究快照的批次一致性和检索只读边界，详见 [修订与已知限制](docs/BATCH_INVARIANTS.md)。**能在干净环境离线验证的，是 lite 端到端流程，不是历史榜分。** 有权重可跑 BGE；Quick 实验另依赖向量权重、订阅决策端、合成评测数据和可计量的模型服务。不要拿 lite 的结果冒充 Quick。

## 给 2.2 评测作者：独立流式入口（未评分）

要验证**一个新成绩**，请看[作者操作手册：cat-stream-v1](docs/OFFICIAL_STREAM.md)。该入口只接收评测程序逐轮交付的数据，所有模型请求都走作者的计量网关，且没有历史回执。**不是原 Quick+Go 的同模型复刻**，不能继承 61.67 或 64.89。下面的本地研究路径仍保留，不能当正式参赛入口。

## 五分钟体验（无需密钥，不联网调模型）

Python 3.11 是本次验证环境。在本仓库根目录：
```console
python -m venv .venv
```
激活该环境（Windows PowerShell: `.\.venv\Scripts\Activate.ps1`；Linux/macOS: `source .venv/bin/activate`），然后：
```console
python -m pip install .
python -m xiaojing_memory examples/exam.jsonl refs.jsonl
python -m unittest discover -s tests -v
```
如果不想安装，直接在仓库根用 Python 3.11 跑最后两条也可以。安装源码时 pip 可能要取得构建工具；完全断网可用本地构建好的 wheel 执行 `python -m pip install --no-index --no-deps <wheel路径>`。不要用 Python 的 `-O` 开关，本快照有用断言实现的历史校验。请用独立虚拟环境或进程运行，内部仍保留历史模块名。

样例里，小鲸看到那本蓝色图鉴**先在书架上，后来借给小楚，再后来归还**。同一个问题换到借出当日，就不该看到之后的归还记录。对照 `examples/result.jsonl`，三条输出应相同。重复运行请用新的输出文件；CLI 不会覆盖旧结果。

```python
from xiaojing_memory import recall
h = [{"time":"2026-03-14T10:00:00+08:00","user":"画册借给室友了。"}]
r = recall(h, "画册在哪里？", "2026-03-15T10:00:00+08:00")
print(r["used_turns"], r["reference"])
```

## 文件与边界

- `xiaojing_memory/engine/`：实际实验调用的读取器、可选 BGE/稠密索引、闭块整理、自主选证、时间与来源约束；`python -m xiaojing_memory --help` 查看接口。
- `bench/`：源码分发中的主榜整理/选证/答判入口和自然用记忆适配器；不包含评测方的程序、题库或标准答案。wheel 只安装运行时；使用评测脚本请解压源码包。
- [复跑说明](docs/REPRODUCE.md)：依赖、授权边界、如何分阶段验证，以及哪部分不能精确还原。
- [实测口径](docs/RESULTS.md)：本地公开封存卷历史结果，非官方排名。切换成本口径不能当作算法变强。
- [许可和来源](THIRD_PARTY.md)：原创代码 MIT；不附带模型、真实记录、API 密钥、历史调用缓存或第三方评测材料。
