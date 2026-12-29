# DocLoop

口算作业图像识别与数据闭环实验。系统用 YOLOv8n 定位算式，用 PaddleOCR 转写文字，保留原图和识别快照，再把错误交给标注员复核。三轮对照实验比较了反馈优先和分层随机两种选样方式。

本地完整版提供 136 张作业的检索与批量识别。可以把原图送到 Label Studio 自动预标注，也可以从[回流队列](#回流队列与校正)校正已上报的问题。[演示步骤](#本地服务演示)包含模型切换和历史评估重放。

## 快速使用

| 用途 | 下载与操作 |
| --- | --- |
| 离线演示，无需安装 | 已获得 `DocLoop-offline.zip` 的组员可解压后用桌面 Chrome 或 Edge 打开 HTML |
| 运行完整工程或重训 | 克隆本仓库，将课程组提供的 `DocLoop-assets.zip` 解压到含 `src` 的根目录，保留内部目录结构 |
| 查阅实验 | [三轮账本](results/ledger.csv) · [标注计时](results/annotation/README.md) · [答辩演示与复核](答辩演示与补测.md) · [离线版源码](offline/) |

公开仓库提供源码、实验结果和版本清单。资源包和离线网页均含课程作业图像，不随源码公开分发。两个压缩包可独立使用，已获授权的组员可用[文件摘要](RELEASE.sha256)校验文件。请勿公开转发课程数据。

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
2. 选择“漏检”或“转写错误”，填写可选的改正文本，点击“标记有误并回流”。观察待处理、已送达和任务号。重复点击，任务数应保持不变。选择另一页或其他错误类型可以生成新任务。
3. 进入 Label Studio 的 DocLoop · feedback 项目，核对图像及当前快照的预标注，完成校正并提交，回到复核页点击“同步队列”。本机账号和随机密码由启动器生成，见 `local/login.json`。此文件仅供本机登录，勿提交。首次初始化标注平台约需一分钟，离线时问题会留在本地，恢复后再同步。
4. 切到 B0，观察同张图片的检测框变化。点击“回滚”恢复前一个已验证版本。默认 F3 按验证集选出。旧快照始终记录推理时的版本。
5. 双击 `replay.cmd`，程序核对 B0 的三元组以及测试锁，逐页推理，写入 `replay/B0`。使用本机 CPU 通常需几十秒。核对 AP50 约 74.80%、整式准确率 61.58%、漏检 342、误检 568。正式记录位于 `results/B0/test.json`。
6. 依次打开 `results/ledger.csv`、`results/analysis.json`、`results/F3/quant.json` 和 `results/reproduction.json`，解释首轮共同收益、末轮反例、量化代价和独立复训证据。完整讲解顺序见《答辩演示与补测.md》。

### 本地作业库与批量识别

- 点击“浏览全部”分页查看 136 张作业。搜索原图编号（如 221）或演示名（如作业 A），按回车可打开精确匹配的编号。可按冷启动或三批候选筛选，随机抽取只在当前筛选范围内进行。
- 点击“批量识别”，勾选缩略图左上角，可跨页选择。也可全选所有匹配项。更改筛选会保留已选作业，开始前可清空重选。
- 点击“识别所选”后，保持网页开启。系统按顺序识别，中途停止会完成当前页。批量识别不会提交反馈。若另一窗口切换模型，服务会阻止新版本混入当前批次。
- 查看本批可逐张打开预测快照并反馈。页面刷新或启动新批次前可导出 JSON，保留作业编号、模型、快照、检测框和转写。结果列表仅保存在本次网页会话，快照仍保存在本机。
- 作业库按 data/plan.json 读取，排除验证与锁定测试图片。原图编号不连续，136 为页数。计时实验仍使用原有 12 页清单。

### Label Studio 预测后端与自动预标注

启动 start.cmd 后，src/ml_connect.py 在后台等待平台就绪，通过公开 API 登记预测后端并设置预标注来源。查看本机运行目录的 ml_connect.log 可核对项目号和连接状态。模型切换后项目按请求使用当前部署，历史回放固定 B0。各项目的设置页内可查看模型连接并发起预测测试。

| 项目 | 服务地址 | 用途 |
| --- | --- | --- |
| DocLoop · prelabel | http://127.0.0.1:18080/ml/live | 从图片生成预标注。人工检查后再提交 |
| DocLoop · feedback | http://127.0.0.1:18080/ml/live | 保留反馈发生时的预测和后续校正 |
| DocLoop · replay | http://127.0.0.1:18080/ml/b0 | 12 页历史标签回放，不计入真实人工计时 |

单张演示时，在作业复核页选择作业，点“发送至 Label Studio 预标注”，然后点“打开任务”。批量演示时，在“浏览全部”勾选数张作业，点“批量预标注”。平台接收的是图片地址和任务信息，自动请求后端生成框和转写。网页显示平台回传的统计，已处理的同图同模型复用任务。停止批次后，尚未处理的作业保持选中。若平台临时不可用或批次中途换模型，重新确认当前模型后重试即可。

自动预测仅写入 predictions。只有人工复核并提交后才产生 annotations。预标注项目独立于回流队列，不会自动加入训练。通过网页可处理受控样例和已脱敏的上传图片，请勿直接向平台导入评估集。使用本机配置的 DOCLOOP_STATE，在识别服务使用的 Python 环境下运行 src/verify_ml.py 可通过平台的测试接口核查三条连接。该检查不会提交标注。复核时请等待模型切换完成。

### 回流队列与校正

1. 在复核页标记有误，点击“打开校正”或导航栏的[回流队列](http://127.0.0.1:18080/queue)。本机任务号与 Label Studio 平台任务号分开显示。可按状态、编号、反馈类型、模型筛选。重复上报按图片与错误类别合并。
2. 对照预测快照和反馈说明，选择框修改转写，在空白处拖动补框，拖框移动，拖右下角缩放。可撤销或恢复预测。“恢复预测”只更改当前编辑内容。反馈说明不会自动替换整条算式。
3. 核对整页后点击“保存校正并完成”。校正版本单独落库，确认平台收到后才标为已完成。若平台暂不可用，恢复后点“同步队列”。平台有其他修订时不会自动覆盖，可载入平台标注后重新核对。直接在 Label Studio 完成的任务也可手动同步。
4. 下载原图或导出标注任务时请注意数据保护。JSON 包含图像、预测和已确认标注，待同步的校正不会作为训练真值导出。不得公开分享含原图的文件。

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

识别服务默认仅监听 `127.0.0.1:18080`。标注平台由独立进程运行，项目通过公开 API 和预测后端协议交互。

| 功能 | 接口 |
| --- | --- |
| 作业目录和缩略图 | `GET /api/status`、`GET /thumb/<id>` |
| 图片识别与反馈 | `POST /api/predict`、`POST /api/feedback` |
| 单张或逐页预标注 | `POST /api/prelabel`，提交识别快照 `id` 或作业编号 `sample` 与当前 `model` |
| 回流复核 | `GET /api/queue`、`GET /api/queue/<event>`、`POST /api/queue/<event>`、`POST /api/sync` |
| 导出任务 | `GET /api/queue/export.json`，包含课程图片，仅限本地授权使用 |
| 模型部署 | `POST /api/deploy`、`POST /api/rollback` |
| Label Studio 后端 | `/ml/live` 和 `/ml/b0` 下的 `GET /health`、`POST /setup`、`POST /predict`、`GET /versions`、`POST /webhook` |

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
