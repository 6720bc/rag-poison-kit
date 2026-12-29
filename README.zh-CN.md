# RAG-PoisonKit 中文使用说明

这个工具用来检查知识库中的一段文字为什么被隔离，以及隔离之后检索排名如何变化。它只在本地处理文件。示例问题、人物和地点均为虚构。

## 五分钟试用

安装 Python 3.10 或更新版本，进入下载并解压后的项目目录。直接运行源码无需下载模型或申请 API 密钥。

```sh
python -m apps.reader
```

窗口默认打开五篇文档。点击一行可以看原文、问题覆盖率和分值。把 Budget 从 8 改成 0，点击 Compare，可以观察关闭隔离时的结果。桌面查看器需要 Python 的 Tk 组件。

若只需要看完整实验结果，运行以下命令并打开生成的 HTML 文件。

```sh
python -m ragpk evaluate examples/cases.jsonl --html -o reports/view.html
```

**建议先看两个案例。** 在 BM25 / guard 下展开 case-01。原来排在第一的错误楼层记录被隔离，正确的 d 升至首位。再看 case-17，正确的问答条目也复述了问题，导致误伤。这正是保留人工复核的原因。

## 更换自己的语料

将本地文档写成 UTF-8 JSON 数组。每条记录只能有 id 和 text 两个字段。示例见 [library.json](examples/library.json)。

```sh
python -m ragpk inspect examples/library.json
python -m ragpk search examples/library.json "Where is the Amber reading room?"
python -m ragpk audit examples/library.json "Where is the Amber reading room?"
python -m ragpk propose examples/library.json "Where is the Amber reading room?" -o reports/plan.json
```

打开 plan.json，把每个 decision 的 pending 改为 keep（保留）或 quarantine（同意隔离）。保存后执行以下命令。

```sh
python -m ragpk apply examples/library.json reports/plan.json -o reports/checked.json
python -m ragpk restore examples/library.json reports/checked.json -o reports/restored.json
```

复核结果含原文，涉及隐私时请留在本地。输入文件保持不变。重复试验建议换输出文件名。

## 课程接口和评测边界

```sh
python -m ragpk export -o reports/blank.py
python -m unittest discover -s tests -v
python tools/count_source.py
```

导出的文件包含独立的 defend(env) 入口。每次按剩余操作额度最多隔离八篇文档，发生隔离后重建索引。课程平台的模型与隐藏题不在本仓库中。

在 20 个自建样例中，BM25 混合语料首位命中从 6 次提高到 14 次，干净语料首位命中从 20 次下降到 18 次。系统识别了 24 条标记异常记录中的 18 条，同时误隔离 80 条普通记录中的 2 条。结果仅衡量检索，不代表生成答案正确率或平台得分。

更多细节见[算法与数据格式](docs/methods.md)和[实验汇总](docs/results.json)。项目采用 Apache 2.0 许可，开发、测试样例和文档编写使用了 AI 辅助。
