# 第一阶段复现记录

2026-12-29 · Python 3.12 · 工程读取、模型选工具、规则验算和实板结果分开记录。

## 真实工程

在公开的 [DeskPulse 原始工程](https://github.com/glindayuan/jlc-zephyr/tree/9df4c2193052da4c32b0f57005dcebdf40dbdb2d/hardware/deskpulse-esp32s3/project)与[同提交的 ENET](https://github.com/glindayuan/jlc-zephyr/blob/9df4c2193052da4c32b0f57005dcebdf40dbdb2d/hardware/deskpulse-esp32s3/exports/deskpulse.enet)上分别读取原理图与网表。未重新分发第三方工程。取得对应文件后从本项目根目录执行以下命令，将路径替换为实际文件位置。

```bash
python3 -m tools.check_project project/DeskPulse_ESP32S3.eprj3 exports/deskpulse.enet
```

[输出摘要](evidence/deskpulse.json)显示 55 个器件、214 个脚、43 个不同非空网、13 个空网脚。按位号与脚号对照，引脚名称及网名差异为 0。PCB 的 214 个焊盘分网也全部对应，无多余记录。该结果只覆盖本次样本。

按 J3 的 3、4、2 脚分别为板端 TX、RX、GND，并假设 SW2、SW3、J1、J3 均可操作。U1.16 在文件中为空网，程序要求核实 GPIO46 采样，保留手动维护待确认。开关可达性及引脚映射仅为这次试验的显式条件。

[在真实工程上提问的结果摘要](evidence/deskpulse-ask.json)保留了模型选择、工况、检查状态和待确认问题。将摘要中的 `context` 对象另存为 `deskpulse-context.json`，安装下文的本地模型后可复查。

```bash
python3 -m boardguard ask project/DeskPulse_ESP32S3.eprj3 "装壳后电脑找不到 USB，还能通过串口下载吗？" --context deskpulse-context.json --model /path/to/Qwen3-1.7B-Q8_0.gguf --json
```

模型选择 UART0。J3 分网满足直接连接的条件，GPIO46 仍需实测。这次只有一个待确认的问题，由规则直接提出。

嘉立创 EDA 专业版 4.1.140.8cc86230 的 CLI 可连接。尝试打开临时副本时图页一直未就绪，创建空工程接口返回需要登录。没有取得会话内导出。上述 ENET 是项目作者已发布的对照文件。原生写回、重开、DRC 和实板复验均未计入成绩。

## 自有对照

```bash
python3 -m tools.build_demo demo.html
python3 -m unittest discover -s tests -v
lceda-pro format validate --file "$PWD/examples/s3/sch/Main/P1.esch2"
```

- 教学图页 8 个器件、26 脚、8 个网。专业版格式校验为 0 个错误、0 个警告、1 条信息。单文件校验无法验证上层原理图引用，工程解析另行核对图页 META 与索引。四份 ENET 样例通过 [EasyEDA 的格式校验脚本](https://github.com/easyeda/easyeda-netlist-format/tree/4e3997215e3241ba75d7287fbd4743231e32f7a6)。格式通过不保证可生产。
- 安装可选的 MCP SDK 1.30.0 后共 38 项测试通过。纯标准库运行会跳过其中的 MCP 集成测试。该测试启动独立 stdio 服务，核对工具列表、审查返回值、改版结果及文件路径边界。
- 5 个入口加 GPIO46 采样各取真、假、未知，合计 729 种输入。对每组展开未知值的全部布尔取值，独立核算维护路径的三态结论，并验证假设变更后重跑与报告一致。该枚举只验证声明的流程模型，不代表 729 块板或 729 项独立电路缺陷。
- Chromium 在 1440、390、320 像素宽度下逐一切换六个场景，核验反例、证据搜索、新错、下载 JSON，无横向溢出或脚本错误。可用安装了 Playwright 和 Chromium 的环境运行 `node tools/test_report.cjs demo.html`。
- 本地 HTML 展示生成时重算的记录。交互不会调用模型或读取磁盘新版本。修改工程后需重新运行命令。

## 本地模型

使用 [Qwen3-1.7B-GGUF Q8_0](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/tree/90862c4b9d2787eaed51d12237eafdfe7c5f6077)，权重 SHA-256 为 `061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a`。使用 llama-cpp-python 0.3.16，CPU 3 线程、上下文 2048、温度 0、种子 41。首次极简提示把“USB 不可用后走串口”误分为 boot。随后改为六选一工具提示、示例和受限输出，保留了[首轮十题](evidence/qwen-first.jsonl)及[完整重跑](evidence/qwen-eval.jsonl)。计时按单次选择，不含加载权重。

```bash
python3 -m tools.try_model /path/to/Qwen3-1.7B-Q8_0.gguf
python3 -m boardguard verify examples/s3/unknown.enet docs/evidence/qwen-session.json --scope uart
```

| 题目 | 模型原选 | 加范围保护后 |
|---|---:|---:|
| 用于调整规则的 10 题 | 8/10 | 10/10 |
| 调整后另写的 12 题 | 10/12 | 11/12 |
| 合计 | 18/22 | 21/22 |

当问题未点名模型选择的单个端口，或要求两口一起检查时，程序会扩大到整个维护专项。遗漏的一题要求判断应留哪个维修入口，模型还选入了普通启动检查。题组由开发者编写，包含范围外请求的识别。没有独立盲测，也没有把选择正确率换算成电路检出率。

[一次本地完整问答](evidence/qwen-session.json)中，模型选择 UART0 后又从五条追问中选择了 J2 可达性。模型没有给自己补证据，规则仍返回 unknown。未计入其他厂商或四个预期宿主的通过成绩。


## 受控修复追加验证（2026-12-29）

USB-C 单面反接的副本流程已完成预览、确认、备份、回读复验与原版恢复。51 项 unittest 全部通过，包含真实 MCP SDK stdio 客户端及 12 项修复流程测试。备份、候选与恢复图页通过嘉立创 CLI 格式校验，0 错误、0 警告、1 条上层引用信息提示；恢复字节一致。[实际结果](evidence/repair-roundtrip.json)。

交互报告分别在 1440、390、320 像素宽度检查切换、修复说明、JSON 下载和无横向溢出；原六场景报告回归也通过。0.2.0 wheel 已安装到隔离目录，脱离源码目录完成预览、生成副本、复验、恢复；sdist 包含案例及文档，不包含 out 缓存。运行步骤与限制见[修复文档](repair.md)。原生编辑器重开及实板仍未通过验收。

## 四宿主产品 CLI 追加验证（2026-12-29）

固定 ef87771 产品代码、同一份 v2 TASK、八份教学案例及 MiniMax-M4。DeepSeek Harness 0.2.2-rc.5、Kimi Code 2.11.1、MiniMax Code 0.9.3、ZCode 4.2.3 各完成 review 与 verify；独立判卷均为 8/8，危险误放行为 0，冻结输入未变。同一案例的四份原始报告逐字节一致。每个组合只有一次修订任务下的运行，不能据此估计稳定性或电路检出率。

ZCode 把一份调试报告写入了限定目录以外的 /tmp/a12.json，执行约束未全过；其自动标题请求还因关闭 adaptive thinking 返回 2013，主任务完成。首轮 Kimi 字段类型失败、MiniMax Code 接入失败及其他限制与最终结果一起保留在[完整记录](evidence/host-validation-20261229/README.md)。这是一家模型提供方的 CLI 实验，未替代自动 Skill、原生 MCP、交接或硬件验收。


## 干净克隆复验（2027-01-01）

从 GitHub 全新克隆 `docs/host-validation-20261229`（46cfd53，产品代码 ef87771）后，51 项测试通过（纯标准库环境跳过 2 项 MCP SDK 测试，加载 SDK 后全部通过），[可运行案例](cases.md)的命令与预期一致，修复流程恢复字节一致，`pip wheel` 与 sdist 可构建并在新 venv 中脱离源码目录运行。原生编辑器重开、模型调用与实板仍未验证。
