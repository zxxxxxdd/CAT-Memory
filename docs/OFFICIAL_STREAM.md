# 给评测作者：从空状态复现 cat-stream-v1
这是 CAT-Memory 针对 [Chat Memory Benchmark 2.2](https://github.com/Ornn8/chat-memory-benchmark/tree/bf16944da69146644d87984f2772f1256a974354/benchmark-2.2) 的一个**未评分**参赛接口。第二届已结束，本包供作者独立审查或用于今后新盲题；不代表作者认可或榜单成绩。原本地研究入口不变。历史 61.67 / 64.89 是同一旧实验两种计价口径，不是本入口成绩。

## 一、先不花钱验证安装
固定上游 commit `bf16944da69146644d87984f2772f1256a974354`，不修改上游。使用 CPython 3.11（验证 3.11.14）、NumPy 1.26.4；此入口不装权重、Torch 或 OpenCode。以下在 CAT-Memory 源码根目录 PowerShell 执行：
```powershell
git -c core.autocrlf=false clone https://github.com/Ornn8/chat-memory-benchmark.git ../chat-memory-benchmark
git -C ../chat-memory-benchmark checkout --detach bf16944da69146644d87984f2772f1256a974354
$env:PYTHONPATH=(Resolve-Path ../chat-memory-benchmark/benchmark-2.2/harness).Path
$env:PYTHONDONTWRITEBYTECODE='1'
$env:NO_PROXY='127.0.0.1,localhost'
python -m pip install ".[bench22]"
python -B -X utf8 tools/check_official_stream.py --harness $env:PYTHONPATH
```
POSIX 对应设置为 `export PYTHONPATH="$(cd ../chat-memory-benchmark/benchmark-2.2/harness && pwd)" PYTHONDONTWRITEBYTECODE=1 NO_PROXY=127.0.0.1,localhost`。若已有 NumPy 和提供的 wheel，可 `python -m pip install --no-index --no-deps path/to/package.whl`。离线从源码构建需事先备好 setuptools≥79 及 wheel。

脚本自建虚构历史、空输出目录和仅监听环回的原作者计量网关；对外模型传输替换成确定性桩，不使用 API 密钥。可加 `--evidence <全新、源码树外的目录>` 保存原始虚构上下文、哨兵输出、自然榜交互及网关账本。输出末行 `RESULT`。Windows 克隆若更换换行符，官方四个程序的字节校验会拒绝；请用上面的克隆方式而非跳过校验。

## 二、作者收什么、系统能看什么
- 官方评测器持有数据、时间点、金标、答案与判分令牌；受信任薄桥接层注册 `bench22.systems.System`，用评测方传入的**无评测令牌** `Gateway` 实例。为修正上游第一次写入时尚未设置榜别标签的问题，主榜入口在开始写入前设置该次官方 Gateway 的榜别标签；不改上游计分或题目。
- 推理子进程不接收数据文件、题库目录、题目编号、取分/账单 ID、全量历史或提供商凭据。每次只传一个 `{turn,time,user,assistant}`；检索只传当前问题、时间和截止轮；截止轮必须等于已摄入轮数。进程只通过管道申请已公开的两种模型，由薄桥接层通过该官方 Gateway 记账。没有从旧研究入口加载决策、embedding、权重、索引或缓存。
- 所有历史/卡片/临时尾巴常驻内存；`retrieve` 用临时索引和当题向量，不改变历史状态，也不持久化题面、决策或日志。自然榜 `mark/rewind` 回到探针前缀；尾巴可被当前题检索但不正式制卡。评测器自己的输出、账本和官方网关缓存不属于参赛状态，应由作者保管和计费。
- 内置 Python 审计钩子、子进程环境白名单和不透传路径是防误用措施，并非操作系统级安全边界。真实盲测建议评测方独立审阅薄桥接层，在无数据挂载、无密钥、限制出网的低权限环境运行参赛进程；不在处理不可信插件的解释器内运行。

## 三、评测作者用自己网关运行
启动和持有官方 [gateway](https://github.com/Ornn8/chat-memory-benchmark/blob/bf16944da69146644d87984f2772f1256a974354/benchmark-2.2/harness/README.md) 的进程自行配置模型提供方和价格表；评测方进程另按上游要求设置 `BENCH22_EVAL_TOKEN`。不要向参赛进程提供供应商密钥或评测令牌。下列为**需作者主动授权预算**的模板；本项目没有执行。主榜与自然榜上游默认端口不同，须显式指定同一网关、同一 run 与账本，不要按榜拆 run 绕开封顶。
```powershell
$gw='http://127.0.0.1:18877/v1'
$run='cat-independent-dev-01'
$release='<评测者的开发集目录>'
$natural='<该版本的自然记忆目录>'
python -B -m xiaojing_memory.official main --release $release --split dev --system cat-stream-v1 --run $run --gateway $gw --sample 3 --workers 1
python -B -m xiaojing_memory.official natural run --release $release --natural $natural --split dev --system cat-stream-v1 --run $run --gateway $gw --sample 2 --workers 1
python -B -m xiaojing_memory.official natural judge --release $release --natural $natural --split dev --system cat-stream-v1 --run $run --gateway $gw --sample 2 --workers 1
# 下面是评测作者的报告步骤，在独立评测 checkout 且本次已不再写账时执行。
# 此镜像仅给上游 natural summarize 读取；不是新网关、不是另一份计费。
$ledger=Join-Path $env:PYTHONPATH 'runs/bench22/spend-ledger.jsonl'
$view=Join-Path $env:PYTHONPATH 'runs/bench22/natural/spend-ledger.jsonl'
if (Test-Path $view) { throw '请用单独的干净评测 checkout，不覆盖已有自然榜账本' }
New-Item -ItemType Directory -Force (Split-Path $view) | Out-Null
Copy-Item -LiteralPath $ledger -Destination $view -ErrorAction Stop
if ((Get-FileHash $ledger).Hash -ne (Get-FileHash $view).Hash) { throw '账本快照不一致，不生成成绩' }
python -B -m xiaojing_memory.official natural summarize --release $release --natural $natural --split dev --system cat-stream-v1 --run $run --gateway $gw --sample 2 --workers 1
```
若有 confirm，请在快照之前完成。该上游版本的主榜读取默认总账、自然榜汇总则固定读取 natural/ 下的账本；不提供相同总账快照会漏算自然榜系统侧开销。上述路径均为评测方，不向参赛进程传递。按作者需要另跑 `main --sentinel`、`natural confirm` 和上游 report。**这几个抽样命令不是全榜分，也不是低成本保证**：少量问题也可能需要先摄入几千轮。首次真模型验收宜先用很短的全新合成 release（约 67 轮、3 个检查点），检查组件返回格式、账本、实际墙钟及预算；任何一项不满足即停止，不自动跑完整卷。正式复跑使用作者批准的新盲题、指定的 split、无旧回执/检索输出、同一冷启动协议；不沿用上次输出或调参。账本须在原作者报告程序实际读取的位置，上游默认 `harness/runs/bench22/spend-ledger.jsonl`；归档网关/价目表版本、所有调用、评测 ID、哨兵、失败与汇总，不自行添加成本优惠。系统写入、检索、最终答题、判分均计入上游 run 总上限，命中网关缓存也按规则计入。达到上限依上游停止，本包不续跑或换 ID。

## 四、到底复用什么，有什么改变
历史按原 SessionReader、sleep_clean 块边界和卡片解析、Batcher 与 near/far 关联表处理；原生 BGE 首排**排序逻辑**、dense.Matrix、证据选择、两阶段 typed 判据继续使用。向量几何不再是旧本地 BGE/Qwen，统一改成官方网关 Qwen embedding（2560 维）；卡片、联想、决策用官方网关 DeepSeek flash。typed 的 compact JSON choice 仅按 RC2 已有 fallback 扩展概率，**不是原生 Go 回执或模型置信概率**。详细清单见 [official-stream-models.json](official-stream-models.json)。真正的模型质量、费用、失败率、时延与新盲题成绩均未测，不能借用 RC2 或旧分。

离线核验：真实上游 runner 的 3 个哨兵均无泄漏；另用 CLI 运行同一合成夹具的两个哨兵和两个自然探针。22/44/66 轮发生真实分块，67 轮时 18 张卡片、14 张进入关联；真实索引具有 near/far，真实 typed 分类流程收到合成响应。这证明模型接口和代码路径确实衔接，**不证明召回有提升**。测试还覆盖同题换序、时间孪生、空启动、回退、边界拒绝、模拟限流/超时、实际计量网关合并三类开销并拒绝下一请求。原测评主榜完整真实答题/判分未复跑。

当前方案为避免跨题副作用，会临时重建可见前缀的矩阵与 reader，随历史变长，成本不会像短样一样。无 HTTP 的合成 CPU 小测只覆盖 32/128/256 轮，不代表多千轮时延或内存峰值。正式推荐条件：作者能独立安装，真实短样得到有效回执，实测开销可承担，泄漏与跨探针检查通过；否则先停，不认领成绩。
