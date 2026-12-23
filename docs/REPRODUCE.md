# 分阶段复现

## 1. 先复现离线行为

按 README 跑三个虚构样例。返回的是参考，不是答案。lite 无第三方运行依赖。BGE 模式须先安装 `python -m pip install ".[bge]"`，将 `XJ_BGE` 指向含 `model_quantized.onnx` 和 `tokenizer.json` 的目录，再把 `--mode bge` 加到样例命令。载入时校验两者 SHA256，避免换了一版权重还把结果当作同版。自有授权输入的格式见 `examples/`；日期需带时区，cutoff 是可见前缀，返回结果不会写回历史。

## 2. 准备完整研究栈（可选，有资源成本）

- 实测 Windows、Python 3.11.14；BGE 用 CPU，NumPy 1.26.4 / onnxruntime 1.32.0 / tokenizers 0.22.2。稠密路线额外用 torch 2.11.0+cu128 / transformers 4.57.6 / safetensors 0.8.0 与 CUDA。wheel 是否可用取决于平台；建议先按 PyTorch 的 CUDA 安装说明配好 GPU。快照不是所有平台的兼容性保证。
- 设置 `XJ_WEIGHTS` 指向含 `emb` 子目录的权重父目录。按 `docs/model-revisions/emb.json` 的 repo、sha 和 files 取得四个文件，再将该元数据复制成 `emb/revision.json`。选用可选重排模块才同样准备 `rr`。系统拒绝不匹配的文件；不自动下载或执行远程代码。
- 默认 `--mode quick` 是**本地**整理器（需要自备符合该快照启动参数的 llama.cpp、Qwen GGUF，环境变量 `XJ_LLAMA_SERVER`、`XJ_GGUF`）。上面历史成绩用的是 **API 整理**路径 `bench/main_quick.py` / `bench/run_quick.py`，不是这个本地模型的得分。
- API 整理要求在 `XJ_ORGANIZE_GATEWAY` 明确设置支持 OpenAI 兼容接口和账本的合成测试网关完整 chat/completions URL。使用独立缓存目录；决策端原路需可用的 OpenCode Go typed decision 能力及本人的 `XJ_GO_ONLINE=1`、`OPENCODE_GO_API_KEY`。百炼兼容回退需 `BAILIAN_GO=1` 和本人的 `BAILIAN_API_KEY`，**不是**原生 Go。不要同时设两种提供方。常规使用不应打开 `XJ_ALLOW_HISTORICAL_FALLBACK=1`；此开关仅为复现明确标注的历史缺额策略，在无提供方且无缓存时返回 no-pivot，不能报告为真实模型推理。离线 `--replay-go` 缓存不全会报错，绝不因遗留环境变量发起新调用。
- `--max-decisions`、`--max-requests` 或自然榜 `--go-max` 为逻辑请求数，不含供应方内部重试、整理调用、答题、判分。**不是现金上限**。先在你的网关设置整场预算、并发和停机条件。不要使用私人记录。

## 3. 换一套合成题，分开取证与判分

从 [官方仓库](https://github.com/Ornn8/chat-memory-benchmark) 单独准备 `benchmark-2.2` 与相应 release。记录实际 commit。令 `ROOT` 指向含 `harness/bench22` 与 `dataset/sealed` 的版本目录，`REL` 指向含 `histories/` 和 `exam-inputs.jsonl` 的 release。仓库命令中的尖括号是待替换路径，非字面参数。

1. **主榜选证。** 先用只含几行的合成 exam（history_file 指向合成史；若在子目录，可传 `--history-root`），与小额预算验证接入。正式生成入口：`python bench/main_quick.py <REL/exam-inputs.jsonl> <全新的refs.jsonl> --history-root <REL> --cache <新缓存目录> --public-synthetic --max-decisions <正整数>`。题面只有 persona/question/cutoff 等，**不要传 key 或 rubric**。若 release 未含 history_file，应按示例为每题补上 `histories/<persona>.jsonl`，或把 `--history-root` 指向实际历史目录。
2. **主榜答判。** 在评测端设置 `XJ_BENCH_ROOT=<ROOT>`，再单独运行 `python bench/main_judge.py --refs <refs.jsonl> --out-dir <独立目录> --workers 1 --limit 1 --max-cost-cny <限额>`。此程序会访问模型接口、读取官方判分材料，使用前先在服务端设硬限额。不要把评测端目录给检索器。提高 limit 前先逐项核验：原始 A、错误/回退、计量口径。该脚本是本地复现适配，不是官方参赛入口。
3. **自然榜。** `python bench/run_quick.py --harness <ROOT/harness> --release <REL> --natural-dir <ROOT/dataset/sealed> --split sealed --cache <整理缓存> --go-cache <独立选证缓存> --go-max <正整数> --public-synthetic --sample 1 run --run <新运行标签> --gateway <计量网关v1地址>`。sample 小也可能处理很长历史；先设总预算。后续按所用官方 harness 依次执行 `judge`、`confirm`、`summarize`，保持相同 run、split、sample、system（默认 `xj-quick-ref`）；不混用不同配置。官方评测器会读 key，记忆算法不使用它。断点后逐探针核对轮号是否齐全，不要把“有一行”当作“整题完成”。 
4. 保留独立的答题/判分记录、服务端真实账本和输入版本，不要公开 API 密钥、题库、缓存。原实验的模型响应、回执和人工补测顺序不随包分发。离线验证能检查取证正确性，不能保证逐题复演或同分。

外部 harness 并未随包分发；可用 `python tools/verify_harness.py <ROOT>` 比较本次涉及的评测程序指纹。在不同官方版本中命令和目录可能不同，须以上游为准。历史可复算数据见 RESULTS.md。
