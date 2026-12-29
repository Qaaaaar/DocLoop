# DocLoop 浏览器离线版

从 [Releases](https://github.com/Qaaaaar/DocLoop/releases/latest) 下载 DocLoop-offline.zip 并解压，打开其中的 HTML。该文件包含七组真实 ONNX 权重、ONNX Runtime Web 1.22.0 的 WebAssembly 后端、OCR 字典、计时页和重放用的锁定数据。前端代码不会向远端发送请求，支持本地文件直接加载。

## 工程结构

- layout.html 提供界面与内容安全策略。
- bridge.js 从文档读取本地资源，维护独立线程并实现 101 点 AP 汇总。
- engine.js 恢复权重并校验登记摘要，执行图像预处理、YOLO 检测和 NMS、PaddleOCR 的 CTC 解码与逐页打分。
- ui.js 管理版本切换、原图和预测快照、回流优先级、去重、IndexedDB 存储和导出。
- editor.js 管理校正框、撤销、文本转写、A/B 任务以及配对统计。
- start.js 负责评估重放、导航和启动。
- build.py 按原工程的训练清单和测试锁封装离线资源。先保存 F3 的完整模型，再按 32 KiB 对比各版本，单独保存有差异的块。还原后的每份 ONNX 文件必须和 model.json 中的摘要一致。
- ort.tgz 是来自 npm 的原版 onnxruntime-web 1.22.0，打包前检查摘要。模型许可和运行库许可可从网页底部导出。课堂平台的模型和数据来源详见原工程 README。

## 如需重新生成

仅修改、重新构建时需要 Python 3.10 以上标准库。正常使用网页无需任何构建工具或服务器。先将 DocLoop-assets.zip 解压到仓库根目录，在本目录运行以下命令，输出到本目录，原报告与原项目均不会覆盖。

```powershell
py -3.12 build.py .. DocLoop-离线版.html
```

如要重复自动检查，可选用 Node.js 和 Playwright，设置 DOCROOT 为原工程绝对路径，执行 smoke.cjs，依次传入离线 HTML 路径、basic 或 models 或 replay、chrome 或 edge。在浏览器的独立临时上下文中禁止联网，不修改已封存的人工计时和模型数据。自动测试点击产生的时间不是人工计时数据。

## 数据与边界

验证页和测试页的原文件摘要加入禁止上传清单。重放时校验测试锁、各页图像和标签摘要，按 B0 的真实模型输出计算结果。测试集与计时样例在打包时核对分区。不能依靠字节摘要识别经裁剪、截图或重新编码的复制件，仍须遵守测试隔离要求。

本地任务号与远端平台独立。备份原图及预测时只存本机浏览器。导出任务按照原始工程的标注字段和百分比坐标生成，图片以内嵌数据形式给出。连接到独立标注平台须先核对其图像存储规则和项目配置。离线版不启动 Label Studio，也不在浏览器内执行训练。原实验代码和 replay.cmd 保持原状。
