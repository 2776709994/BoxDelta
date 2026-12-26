# 在自己的电脑复查箱差

已有运行文件随仓库提供。只看结果可以打开 `docs/pilot/review.html`，或在项目根目录执行 `python verify.py`。不需要账号、模型或网络。以下复现步骤使用 Windows 11 PowerShell，所有输出请用**未使用过的新目录**。

## 1. 只重跑交付

本机实测 Python 3.12.6、jsonschema 4.26.0、Node.js 24.15.0、Git 2.54.0、pnpm 11.5.2。下面从工作目录开始，确保系统安装 Git、Python 3.12 和 Node.js 24.11 以上版本。与本次运行一致，上游 Python 文件使用 CRLF 换行，箱差仓库保留原始字节。

```powershell
git clone https://github.com/2776709994/BoxDelta.git
git clone -c core.autocrlf=true https://github.com/XHToken/spark-ace-harness.git
git -C spark-ace-harness switch --detach 241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6
Set-Location BoxDelta
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install jsonschema==4.26.0 -i https://pypi.tuna.tsinghua.edu.cn/simple
& $python verify.py --ace
& $python run.py ..\replay-a --sample pilot --open
& $python run.py ..\replay-b --sample second
& $python run.py ..\replay-c --sample third
```

`run.py` 在默认模式不会调用模型。它读取本仓库保存的原始回答，再由 Node 直接调用上游的 `packages/core/src/skills/structured-executor.js`。本操作只用到了这个模块、随附的 Python 执行器和 jsonschema。无需构建桌面端，也无需调用其他 Agent。上游源码放在其他位置时，用 `$env:SPARK_ACE_ROOT` 指定根目录。

每个目标目录的 `result` 中均有四份输出，另有 `receipt.json` 记录执行器版本、处理耗时、文件操作和校验值。执行器有读写声明，本项目检查路径和校验值。它会在本机运行 Python 代码，请只用可信的执行器与核对程序。路径检查不提供操作系统隔离。

若想对比修复前的失误，请在同一窗口继续。初版仅供复现，请勿据此处理实际订单。

```powershell
$env:PYTHON = (Resolve-Path $python).Path
node deliver.mjs docs/second ..\replay-before --first
& $python verify.py --first --ace ..\replay-before
```

预期初版报告 H11 错列，漏掉 H01 与 H04。现版第二批应处理 9 条，相符 3 条，差异 6 条，待核 12675 分，10 条暂缓，1 条重复。`--ace` 会额外核对上游 execute.py、tabular.py 的字节。若上游检出用了 LF，文件字节可能不同。不要改写已保存的回执。

## 2. 重跑本机 Spark 推理

**先检查磁盘与已有缓存。** 本次在 Windows 11、Ryzen 7 7745HX、RTX 4070 Laptop 8 GB 使用官方 GGUF 和 Vulkan。权重为 **1,768,720,512 字节，约 1.77 GB**，另需约 23 MB 的压缩运行时、解压空间与上游源码。模型和运行时不随项目分发，脚本没有自动下载功能。使用他人的设备须先获得确认。

1. 阅读[模型卡](https://huggingface.co/XHToken/Spark-X2.6-1.7B-GGUF)，从 [revision 547ea7e236a6021ff027eab8e393f1bc38b6de81](https://huggingface.co/XHToken/Spark-X2.6-1.7B-GGUF/tree/547ea7e236a6021ff027eab8e393f1bc38b6de81) 获取 `Spark-X2.6-1.7B-Q4_K_M.gguf`，放在 BoxDelta 的上一级目录。本次从 Hugging Face 官方模型仓首次下载。已有相同文件时直接复用。
2. 获取官方 [Windows x64 运行时](https://github.com/XHToken/spark-ace-harness/releases/download/runtime-v1/sparkaceharness-runtime-win32-x64.zip) 并放在上一级目录。该发行包对应 [runtime.json](https://github.com/XHToken/spark-ace-harness/blob/241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6/resources/local-model/runtime.json) 的 win32-x64 项，llama.cpp 构建来源为 hxmmxh/llama.cpp 的 `f0a99aabf082d42a7eb5cb3a605e8909a60cb547`。
3. 在 BoxDelta 目录核对文件并启动服务器。示例使用新建的运行时目录，已有解压目录时直接指向已有程序。仅在本机监听。

```powershell
$weights = "..\Spark-X2.6-1.7B-Q4_K_M.gguf"
$zip = "..\sparkaceharness-runtime-win32-x64.zip"
if ((Get-FileHash $weights).Hash -ne "7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7") {throw "Model mismatch"}
if ((Get-FileHash $zip).Hash -ne "ffee0456cdedf496a567ec07362069dc31032588b11d207207915b26d38159cf") {throw "Runtime mismatch"}
Expand-Archive -LiteralPath $zip -DestinationPath ..\boxdelta-runtime
& ..\boxdelta-runtime\llama-server.exe -m $weights --device Vulkan0 -ngl 99 --host 127.0.0.1 --port 18874 -np 1 -c 4096 -b 512 -ub 256 --threads 3 --no-webui --jinja --log-disable
```

4. 在另一个 PowerShell 窗口进入 BoxDelta 运行。完成后可在服务器窗口按 Ctrl+C 结束该服务器。

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python run.py ..\local-a --live --sample pilot --open
& $python run.py ..\local-b --live --sample second
& $python run.py ..\local-c --live --sample third
```

`extract.py` 检查权重和本机模型列表，禁止代理和转跳。对每个单号与留言完全相同的组合只请求一次。温度 0，种子 137，最多生成 200 tokens，关闭思考输出，按 JSON Schema 约束 received、damaged、state、quote。提示词、参数、每条原始返回、用时与结束状态都在 `inference/raw.json`。运行环境、硬件和缓存可能造成输出或耗时差异。真实调用重跑应按单核对内容，不应期待时间戳或校验值逐次相同。

## 3. 用自己的脱敏样本

参考 [orders.json](sample/orders.json) 与 [notes.json](sample/notes.json)，把同名文件放在仓库之外。每个订单只对应一种商品和一个计量单位。`ordered` 是订货件数，`unit_fen` 是以分为单位的单价。`id` 须唯一，`order` 是订单关联号，`text` 最长 280 字。移除姓名、电话、地址和与核对无关的聊天记录。本机服务已开启时可运行以下命令。

```powershell
& .\.venv\Scripts\python.exe run.py ..\private-run --live --input ..\private-input --open
```

私人输入不使用演示答案评分。终端、原始记录和输出会保留留言内容，仅在可信设备上运行，切勿把这些目录放进公开仓库。页面内的草稿需逐笔核实，导出的交班表仅含本次标记的项目。
