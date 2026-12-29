# CLI、Skill 和 MCP

## 读写边界

`review`、`ask`、`compare` 和 `verify` 每次重读本地输入。工程文件只读。HTML 和 `capture` 导出只允许新文件。使用标准输出重定向时由 shell 负责写入，务必选择新文件名。报告包含文件名、网名、物料、操作者声明和可选的提问，分享前检查内容。

- `--scope boot` 只查正常启动，`service` 看所有可识别的手动维护路径，`usb` 和 `uart` 分别看一个通道。默认 `both` 同时检查启动和手动维护。
- `--json` 输出主工况。HTML 可以用多个 `--scenario` 附加工况。以 `--context` 为主工况，缺省时所有可达性为未知。
- `compare` 使用同一声明分别审查两版，`--bom` 默认两版共用，可以指定 `--before-bom`。工况、目标位号、型号、规则版本与专项须一致。仅凭两份报告不能推断两块板的版本血缘，操作者应确认来源。
- 审查完成返回 0，风险或待确认由 `status`、`checks` 和 `diff.clean` 表示。输入或运行错误返回 2。`verify` 在记录不一致时返回 3。它只复核单次审查的确定性字段，不验证签名、模型来源或比较报告。复查 `ask` 输出须传实际执行的专项，交互补答后应使用最终工况。
- `input_id` 由工程、PCB、BOM 的内容摘要和规范化的工况、目标位号、规则版本、专项计算。变化后必须重算。模型元数据不参与工程判断。

`plan-usb` 只读预览。`apply-usb` 在确认摘要匹配后生成独立备份与修正副本，`check-repair` 重读两版，`restore` 恢复到新目录；均不覆盖源工程。边界与步骤见[受控修复](repair.md)。

## MCP stdio

```bash
python3 -m pip install '.[mcp]'
boardguard-mcp --root /absolute/path/to/examples/s3
```

以宿主配置的方式启动上面的命令。建议只授权样例或目标工程所在目录。一个常用的配置形式如下，具体配置位置及是否需要为本地工具授权由宿主决定。

```json
{
  "mcpServers": {
    "boardguard": {
      "command": "boardguard-mcp",
      "args": ["--root", "/absolute/path/to/examples/s3"]
    }
  }
}
```

服务只提供三个只读工具，无写回、外部进程或网络调用。工具参数使用授权目录内的相对路径，解析真实路径后检查目录边界。服务不代表宿主的隐私政策。如宿主使用云模型，工具返回的工程信息可能发送给其提供方。

| 工具 | 参数示例 |
|---|---|
| `boardguard_review` | `{"project":"S3-Service.eprj3","scope":"service","context":{"access":{"SW1":false,"TP1":false,"SW2":true,"J1":true,"J2":true}}}` |
| `boardguard_compare` | `{"before":"fault.enet","after":"regression.enet","scope":"both","context":{"access":{"SW1":true,"SW2":true,"J1":true,"J2":true}}}` |

`boardguard_plan_usb` 参数为 `project`、`connector` 和可选 `context`，返回方案和确认摘要，不执行写入。

## 同题复现

可使用项目内的 [SKILL.md](../.agents/skills/boardguard/SKILL.md)。若宿主不能自动发现它，可直接给出工具说明。在 Kimi Code、DeepSeek Harness、MiniMax Code 或 ZCode 中复现时，保留宿主版本、模型版本、工具请求及原始结果，逐条对照以下任务。

1. 用工厂条件审查双口维护，列出共同失效点及网络证据。
2. 新会话拿到第一个会话的记录，只改变 TP1 的可达性，重新核对，拒绝沿用旧的候选结论。
3. 使用 missing 工况，等待操作者声明 SW1 的状态，分别复验“能按到”和“不能按到”。
4. 对比 fault 与 regression，列出已消失的问题以及新出现的 J1 错脚，说明仍需实测的项目。

标准 SDK 测试只说明工具能按协议传输，不代表特定宿主已发现 Skill、正确选择工具或通过全部任务。

2026-12-29 的[四宿主同题记录](evidence/host-validation-20261229/README.md)实际调用产品 CLI，各交付八份可独立复算的报告。该任务明确给出了 Skill 路径，未验证自动发现或上述四项交接任务。ZCode 的答案通过与执行目录偏差分开登记；原生 MCP 尚未纳入本轮。
