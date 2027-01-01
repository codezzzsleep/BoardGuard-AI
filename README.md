# BoardGuard AI

**嘉立创 EDA 智能电路审查与设计纠错助手** · AI Agent 赛道

#嘉立创EDA AI生态热身赛

装壳后，电脑再也找不到 USB。板上还留着 UART0，售后能靠它恢复固件吗？

在自动下载不可用、只能手动操作的 ESP32-S3 上，两组数据线都可能接对，却共用一个按不到的 BOOT 键。BoardGuard 从工程查出网络，从操作者确认按键和工装能否接触，再找出会同时阻断两条路径的条件。每项判断带有引脚、网络、证据来源和复查建议。

当前版本聚焦 ESP32-S3-WROOM-1 / 1U。审查保持工程只读，支持单图页文件夹工程、ENET、可选 PCB 焊盘分网及 BOM。新增 USB-C 单面数据线反接的受控修复：先预览并确认，再生成独立副本、回读复验或恢复原版。模型负责选择专项与追问顺序。规则负责核对电气证据和重算结果。静态候选仍须实板验证。

## 一分钟跑完第一个例子

在解压后的项目根目录使用 Python 3.10 或以上。下列离线规则和报告只需要标准库。若系统命令是 `python`，将下文的 `python3` 换成它即可。

```bash
python3 -m boardguard review examples/s3/S3-Service.eprj3 --context examples/s3/factory.json --bom examples/s3/bom.csv --scenario examples/s3/field.json --scenario examples/s3/missing.json --scenario examples/s3/service.json --html review.html
```

打开新建的 `review.html`，切换工况，点选 USB、BOOT 或 GPIO46，查看证据。切换假设只改变推演结果，不改原记录。报告会拒绝覆盖同名文件。

| 同一张原理图 | 这次能操作什么 | 手动维护判断 |
|---|---|---|
| factory | SW1 在壳内，夹具可以接触 TP1 | 有候选。失去 TP1 或 SW2 都会让两口同时受阻 |
| field | 装壳后 TP1 也不可达 | 手动流程受阻。使 SW1 或 TP1 之一重新可达可恢复候选 |
| missing | TP1 不可达，SW1 情况未知 | 先问能不能按到 SW1 |
| service | SW1 和 TP1 均可接触 | 失去其中任意一个仍有备用入口，复位键 SW2 仍是共同依赖 |

这是为教学构造的局部电路，省略了生产设计所需的其他引脚和外围。真实工程的独立逐脚核对见[实测记录](docs/validation.md)。

## 追问、改版和复查

```bash
python3 -m boardguard review examples/s3/repaired.enet --context examples/s3/missing.json --interactive
python3 -m boardguard compare examples/s3/fault.enet examples/s3/repaired.enet --context examples/s3/service.json
python3 -m boardguard compare examples/s3/fault.enet examples/s3/regression.enet --context examples/s3/service.json --html changes.html
```

第一条可以输入 y、n 或回车。第二条中原版 GPIO46 接高，GPIO0 上拉仍允许普通 SPI 启动，联合下载条件受阻。改版解除这个问题。第三条的改版同时引入 USB-C 的 B6、B7 反接。即使 UART0 仍有候选路径，报告也会指出 J1 的新增风险及目标网络。删除接口或丢失证据会列为无法核实。工具没有写回工程。

## 预览修复、生成副本与恢复

```bash
python3 -m boardguard plan-usb examples/usb-repair/S3-Service.eprj3 --connector J1 --context examples/s3/service.json
```

该例的 J1.B6、J1.B7 反接。预览会给出两处目标网络、其余 24 个引脚不变的核对结果，以及绑定工程和工况的确认摘要。核对后用 `apply-usb` 生成备份与修正副本，`check-repair` 重读复验，`restore` 恢复到新目录。[完整复现步骤](docs/repair.md)。源工程始终保留，MCP 只提供预览。

## 用自然语言选择专项

安装可选模块后，指定自己已有的本地 ChatML GGUF。实测权重与版本见[模型记录](docs/validation.md#本地模型)。首次安装依赖可能需要编译环境。模型权重不随项目分发。

```bash
python3 -m pip install '.[local]'
python3 -m boardguard ask examples/s3/unknown.enet "装壳后电脑找不到 USB，还能通过串口下载吗？" --model /path/to/Qwen3-1.7B-Q8_0.gguf --interactive
```

实际调用中，模型选了 UART0 专项，在多个缺失条件中优先询问能否接入 J2。[这次输出](docs/evidence/qwen-session.json)保留了原始选择和工程证据。模型不可用时 `ask` 会报告错误。用 `review --scope uart` 可以独立运行同一专项。

## 给另一个 Agent 复查

```bash
python3 -m boardguard review examples/s3/repaired.enet --context examples/s3/factory.json --json > factory-review.json
python3 -m boardguard verify examples/s3/repaired.enet factory-review.json --context examples/s3/field.json
```

第二条预期返回退出码 3。工程没有变化，但现场条件已改变，旧结论不适用。换回 factory 时应返回 0。宿主可复用[项目 Skill](.agents/skills/boardguard/SKILL.md)、[MCP 接入说明](docs/agents.md)和同一套 CLI。

2026-12-29 同题实跑中，DSH、Kimi Code、MiniMax Code、ZCode 使用 MiniMax-M4，各完成八例 CLI 审查与复验，结构化答案各为 8/8，输入未改动。ZCode 有一次输出目录违规和一次非主任务的标题生成错误，因此尚不能算执行约束全部通过。[原始报告、失败记录、边界和复现办法](docs/evidence/host-validation-20261229/README.md)。这轮覆盖一家模型提供方；Skill 自动发现、原生 MCP 和跨会话交接仍需单独验收。

[可运行案例与预期结果](docs/cases.md) · [输入约定与边界](docs/format.md) · [试验记录](docs/validation.md) · [逐项目标](docs/acceptance.md) · [工程规则和原厂依据](docs/s3.md)
