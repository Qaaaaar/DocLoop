# DocLoop

口算作业图像识别与数据闭环实验。系统用 YOLOv8n 定位算式，用 PaddleOCR 转写文字，保留原图和识别快照，再把错误交给标注员复核。三轮对照实验比较了反馈优先和分层随机两种选样方式。

## 快速使用

| 用途 | 下载与操作 |
| --- | --- |
| 离线演示，无需安装 | 下载 [DocLoop-offline.zip](https://github.com/Qaaaaar/DocLoop/releases/download/v1.0.0/DocLoop-offline.zip)，解压后用桌面 Chrome 或 Edge 打开 HTML |
| 运行完整工程或重训 | 获取本仓库 [v1.0.0 源码](https://github.com/Qaaaaar/DocLoop/tree/v1.0.0)，再将 [DocLoop-assets.zip](https://github.com/Qaaaaar/DocLoop/releases/download/v1.0.0/DocLoop-assets.zip) 解压到含 `src` 的根目录，保留内部目录结构 |
| 查阅实验 | [三轮账本](results/ledger.csv) · [标注计时](results/annotation/README.md) · [答辩演示与复核](答辩演示与补测.md) · [离线版源码](offline/) |

两个压缩包独立使用。附件只对有仓库访问权的账号开放，下载后可与 [发布文件摘要](RELEASE.sha256) 核对。请勿公开转发课程数据。

### 离线演示

打开作业 A，选中识别不完整的算式并提交反馈。在回流队列中校正框和文字，再导出任务。切换至 B0 可对比同一页面，点击回滚恢复上个版本。进入“评估重放”可在浏览器中重新运行 59 页锁定测试集。离线版保存本机记录，不会自动连接 Label Studio 或启动训练。

[浏览器重放截图](offline/replay.png) · [逐页重放结果](offline/replay-result.json) · [使用说明](offline/使用说明.txt)

### 实验结论

两组从相同的 16 页起步，每轮各补 16 页、570 个框和 384 条转写。反馈组用历史标注回放选样，线上演示记录单独保存。59 页测试集只用于评估。

| 模型 | 训练页数 | 检测 mAP@0.5 | 真值框整式准确率 | 漏检 | 误检 |
| --- | ---: | ---: | ---: | ---: | ---: |
| B0 冷启动 | 16 | 74.80% | 61.58% | 342 | 568 |
| F3 反馈选样 | 64 | 96.59% | 67.54% | 61 | 117 |
| R3 分层随机 | 64 | 94.77% | 67.93% | 51 | 247 |

末轮反馈组少误检 130 个框，同时多漏检 10 个框。检测得分高 1.82 个百分点，整式准确率低 0.39 个百分点。两项差值的 [95% 配对重采样区间](results/analysis.json) 均跨零，本次结果不能证明反馈选样始终占优。

![等预算三轮对照](results/figures/curve.png)

## 完整工程

资源包内含数据、预训练参数、七个模型版本和离线构建所需的运行库。解压后应能看到 `models/B0/det.onnx` 和 `data/images/221.jpg`。原始训练代码、配置与清单都按字节校验，请保留换行格式。可用以下命令检查资源是否齐全。

```powershell
py -3.12 -c "from pathlib import Path; import hashlib; rows = [s.split('  ',1) for s in Path('ASSETS.sha256').read_text('utf8').splitlines()]; assert all(hashlib.sha256(Path(f).read_bytes()).hexdigest()==h for h,f in rows); print('PASS',len(rows))"
```


## 在其他 Windows 电脑安装

实测环境为 Windows 11、Python 3.12 x64、Ryzen 7 7745HX。先解压到可写目录，PowerShell 进入本文件所在目录。复核、回流、评估只需前两个环境。CPU 版 PyTorch 与 Paddle 分开，避免 NumPy 依赖冲突。以下三个依赖文件记录实测版本，若镜像缺少对应版本，请使用官方索引。运行项目不要求 GPU。

```powershell
$env:PYTHONUTF8='1'
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
py -3.12 -m venv .venv-ls
.\.venv-ls\Scripts\python.exe -m pip install -r requirements-labelstudio.txt
.\start.cmd
```

只复现评估无需启动标注服务。以下命令分别执行离线检查、指定模型回放和独立复训。重训使用新的空目录。若需要重现所有轮次，将 B0 改为 all 并另指定一个不存在的输出目录，脚本将依次产生选样清单、检测与识别权重、导出图和验证结果，在所有训练完成后回放测试。

```powershell
$py=(Resolve-Path .venv\Scripts\python.exe).Path
& $py src/audit.py
& $py src/evaluate.py replay F3
py -3.12 -m venv .venv-yolo
.\.venv-yolo\Scripts\python.exe -m pip install -r requirements-yolo.txt
$torch=(Resolve-Path .venv-yolo\Scripts\python.exe).Path
& $py src/reproduce.py B0 --torch $torch --out ..\B0-repeat
```

## 本地服务演示

部署后双击 `start.cmd`，在 [复核页面](http://127.0.0.1:18080/) 和 [标注服务](http://127.0.0.1:18081/) 上进行联调。

1. 在复核页选作业 A，点击一个识别结果，查看高亮框、识别文本、预测快照及耗时。只用课程样例或已遮盖个人信息、获得授权的图片。
2. 选择“漏检”或“转写错误”，填写可选的改正文本，点击“标记有误并回流”。观察待处理、已送达和任务号。重复点击，任务数应保持不变。选择另一页或其他错误类型可以生成新任务。本机验收已有作业 B 的第 13 号任务。
3. 进入 Label Studio 的 DocLoop · feedback 项目，核对图像及当前快照的预标注，完成校正并提交，回到复核页点击“同步队列”。本机账号和随机密码由启动器生成，见 `local/login.json`。此文件仅供本机登录，勿提交。首次初始化标注平台约需一分钟，离线时问题会留在本地，恢复后再同步。
4. 切到 B0，观察同张图片的检测框变化。点击“回滚”恢复前一个已验证版本。默认 F3 按验证集选出。旧快照始终记录推理时的版本。
5. 双击 `replay.cmd`，程序核对 B0 的三元组以及测试锁，逐页推理，写入 `replay/B0`。使用本机 CPU 通常需几十秒。核对 AP50 约 74.80%、整式准确率 61.58%、漏检 342、误检 568。正式记录位于 `results/B0/test.json`。
6. 依次打开 `results/ledger.csv`、`results/analysis.json`、`results/F3/quant.json` 和 `results/reproduction.json`，解释首轮共同收益、末轮反例、量化代价和独立复训证据。完整讲解顺序见《答辩演示与补测.md》。

## 复核双人标注实验

两名标注员完成同一批 12 页的交叉对照，各提交 6 页手工画框和 6 页预标注校正。[计时原表](results/annotation/records.csv)、[逐图配对表](results/annotation/paired.csv)、[统计口径](results/annotation/README.md)和[图 4](results/figures/annotation.png)对应报告第 6、7 页。全部 12 对中有 9 对校正更快，平均时间受第 236 号图中断影响。排除该图整对记录后，剩余 11 对平均校正时间降低 31.30%。两种方式按全部记录统计均为 0/360 漏标。

在 DocLoop 目录运行 `py -3.12 src/verify_study.py`，仅用标准库检查原始记录、首轮清单和两组汇总。已安装推理依赖时加上 `--model` 可重放 12 张候选图。原始实验、历史权重和锁定测试集保持不变。

## 数据与模型契约

- `data/plan.json` 固定 16 页冷启动集、3 批各 40 页候选、58 页验证、59 页测试。源文件为本课程实验 3 的处理后数据集压缩包。只打包实际参与实验的 253 页以及标注导出副本。原 464 张训练图中 328 张作为储备。每轮两组均增加 570 框与 384 条有效转写。每版来源分布、摘要、父版和增量页见 `data/versions`。不把课程数据称为线上自采。
- `data/test.lock.json` 固定图像和真值摘要。训练按清单取 train，选样只读当批候选，验证用于放行。锁定测试集只用于离线评估。不要从测试样例创建标注任务。附带的重复图片目录仅供核验 YOLO 导出，不能重新随机划分。
- `config/run.json` 固定两组训练步数、随机种子、阈值和配额。训练代码版本由 core、prepare、detect、recognize、select_data、metrics 六个文件摘要合成。模型卡 `models/<版本>/model.json` 绑定数据清单、配置、训练代码、预训练来源、导出脚本和权重摘要。请保持文件编码和换行。部署版本单独记录，回滚不重新训练。
- `models/B0` 至 `models/R3` 各含 det.pt、ocr.pdparams、det.onnx 和 rec.onnx。F3 的 int8.onnx 为静态校准对照，仅量化检测网络中检测头以外的卷积。默认加载 FP32。查看 `results/F3/bench_int8.json` 中的每页框数和耗时。
- 历史复现从打包的版本清单开始。只有重建基准时才需要原课件压缩包。请在另一个副本运行 `src/prepare.py 原始数据集.zip`，避免改写封存数据。模型训练所用预标注反馈为历史真值离线回放，实际标注服务联调另见 `results/studio.json` 和 `results/smoke.json`。
- AP50 只统计算式一类，预测先按置信度筛选并抑制重叠框，按分数降序进行同页一对一匹配。整式准确率在有效真值裁剪上计算，另存的 e2e.json 以实际检测框计算，漏题计错。所有数值以 JSON 的未舍入指标为准。

## 接口与新增数据

识别端只监听 127.0.0.1。主要入口为 POST /api/predict（multipart 的 image 或 JSON 的 sample）、POST /api/feedback（id、kind、fix）、GET /api/status、POST /api/sync、POST /api/deploy（model）、POST /api/rollback、GET /health、POST /setup 和 POST /predict。预测后端从 tasks[].data.key 查受控的本地图像。标注侧只调用项目创建、批量导入、任务详情、标注提交及导出 API。标注项目使用矩形和按区域关联的转写文本。

```powershell
$api='http://127.0.0.1:18080/api'
Invoke-RestMethod -Method Post -Uri "$api/deploy" -ContentType application/json -Body '{"model":"F3"}'
Invoke-RestMethod -Uri "$api/status"
```

独立安装时，脚本默认读本地 local 目录。如果另行设置了状态目录，请按实际路径指定 `$env:DOCLOOP_STATE=(Resolve-Path local).Path`。可用 LS_URL、LS_TOKEN 指向受信的标注服务，默认连接本机的独立项目。令牌只在本机使用。

`src/replay_studio.py` 会向本机 replay 项目导入 12 页含 B0 预测的数据，提交明确标记的历史标注，经 API 导出为 `data/studio` 下的 images、labels、data.yaml、rec.txt、crops 与 manifest.json，复查时请先复制项目以保留历史实验记录。需要真实回流训练时，在 feedback 项目完成新图校正后运行以下命令。它跳过空标签、重复图以及隔离集图，生成独立的数据快照与模型，各项验证精度相对父版本均不得下降超过一个百分点。仅当通过门槛时才允许手动切换。中断后用相同参数加 --resume 继续，不得复用已登记的版本号。

```powershell
& $py src/next_round.py F3 L1 --torch $torch
```

`src/analyze.py` 由保存的逐页测试明细重新计算成对区间和账本。`src/end_to_end.py` 重放三版整页评价。`src/light.py` 可重做量化与比较。`src/figures.py` 在装有微软雅黑的检测环境中重画论文图表。会改写结果的实验请在副本执行。

## 数据保护与上游

项目供课程本地演示，原图、提交记录和账号保存在私有运行目录，不宜对公网开放。遮盖图像内的姓名、学校与联系方式需在上传前完成。请勿公开传播课程图像。清理演示记录前先确认无需保留反馈原图和标注结果。未经确认的预测不进入训练集。

预训练资产摘要与下载来源见 models/sources.json。检测器采用 [Ultralytics YOLOv8](https://docs.ultralytics.com/models/yolov8/)，识别器沿用课程实验 3 使用的 [PaddleOCR v2.7.3](https://github.com/PaddlePaddle/PaddleOCR/tree/v2.7.3) 英文模型 CTC 分支，源码与上游许可位于 vendor。标注平台见 [Label Studio 预标注说明](https://labelstud.io/guide/predictions.html) 和 [批量任务接口](https://api.labelstud.io/api-reference/api-reference/projects/import-tasks)。原始依赖与模型遵循各自上游许可。
