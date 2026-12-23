# 发行候选 0.1.0rc1 的实测边界

- Windows、CPython 3.11.14：断开 pip 索引，在已具备 setuptools 79 的构建环境中打包；在独立、未安装运行时依赖的虚拟环境中用 `pip install --no-index --no-deps <wheel>` 安装。离开源码目录运行安装后的模块。
- lite 输出：三条合成示例全部与冻结输出逐字节一致，SHA256 `78d3cd6fa6be52231f1c4ba4e934e399bdda6e1a98eee544f73d93c065e9cde2`。11 个测试全部通过，包括可见时间、未来轮数、拒绝带判分信息的输入、无缓存的纯回放拒绝联网、先检查额度再发送。
- BGE：在另一个已装 CPU 依赖和本地权重的环境，对同三条合成输入分别运行原版和候选。两者输出文件 SHA256 均为 `89faebca196f7e9bfb8b975beeb4fa2feb5e0554b1f9a95fbf775add7171d2ad`。这不是对整套 BGE 题集重跑。
- 11 个所需外部 harness 文件的指纹已在历史本地评测器上核对；不分发这些文件。未调用付费模型、未新跑 Quick 全套题、未向比赛提交。Linux、macOS 和其他 Python 版本未实测。
