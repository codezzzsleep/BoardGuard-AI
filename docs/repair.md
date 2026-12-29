# USB-C 数据线的受控修复

适用于 ESP32-S3-WROOM-1 / 1U 的教学单页工程。USB-C 一面的 A6/A7 或 B6/B7 接反、另一面正确时，预览指出两处标签修改；批准后只生成副本，源工程保持原样。自建输入见 [usb-repair](../examples/usb-repair/S3-Service.eprj3)。

## 复现

从项目根目录运行。Python 3.10 以上即可；`--native` 另需已安装的嘉立创专业版 CLI。示例输出目录必须尚不存在。

```bash
python3 -m boardguard plan-usb examples/usb-repair/S3-Service.eprj3 --connector J1 --context examples/s3/service.json
```

核对 `plan.edits` 的位号、脚号、原网络、目标网络、工况和剩余问题。确认这两处改动后，把本次 `approval` 的完整内容粘贴到下方变量。不要直接使用旧报告里的摘要。

```bash
BG_APPROVAL='粘贴本次预览中的完整 approval'
python3 -m boardguard apply-usb examples/usb-repair/S3-Service.eprj3 --connector J1 --context examples/s3/service.json --approve $BG_APPROVAL --out repair-run
python3 -m boardguard check-repair repair-run --approve $BG_APPROVAL
python3 -m boardguard restore repair-run --approve $BG_APPROVAL --out restored-project
```

`apply-usb`、`check-repair`、`restore` 均可附加 `--native`，检查实际读写的原理图格式。检查失败不会发布完整输出包；有格式警告时拒绝。`REF_UNVERIFIABLE` 是单图页校验不能确认上层工程引用的信息提示，保存在结果中；程序另行核对工程索引 UUID。格式通过不代表编辑器成功打开。

`repair-run` 包含：

| 文件或目录 | 内容 |
|---|---|
| backup | 与源工程相同的索引及图页 |
| candidate | 仅两处网络标签改变的副本 |
| receipt.json | 确认摘要、两版逐文件摘要、具体编辑和复验计划 |
| verification.json | 生成时的逐脚复验及可选格式校验结果 |
| report.html | 可切换改前与修正副本的离线报告 |

`check-repair` 从备份重新生成计划，再重读候选工程，不相信保存的 HTML 或 verification。候选被继续修改后会拒绝复验，但仍可从完好的备份恢复。备份或记录不一致时拒绝恢复。恢复生成新目录，不覆盖源工程或候选；原有故障也随原版一起恢复。

## 限制

只接受独立目录中的工程索引和唯一图页，不递归复制邻近文件。目录不能包含 PCB、拼板、第二图页、额外文件或符号链接。每个待改引脚必须拥有独立、未锁定的单段导线与唯一网络标签。数据网有串联电阻、额外负载或歧义时仅支持人工修复。ENET 可供审查，不能用来写回原理图。

确认摘要只绑定内容和工况，不是身份认证。工程、工况或计划变化必须重新预览。MCP 仅提供 `boardguard_plan_usb` 只读预览，写操作通过明确的 CLI 确认执行。

修好数据线后，BOOT 和复位入口仍可能不可达。可换用 `examples/s3/field.json` 复现：`target_resolved` 为 true，`maintenance` 仍为 risk。不能据此承诺现场烧录成功。

## 已执行的验证

2026-12-29：51 项自动化测试通过（包含独立 MCP stdio 客户端）；实际运行嘉立创 CLI 对备份、候选和恢复图页校验，均为 0 error / 0 warning / 1 info。修复只改变 J1.B6、J1.B7，24 个其他引脚不变，恢复文件与原版逐字节相同。原生编辑器此前连续三次返回 `notLoaded`，因此 `editor_reopened=false`；尚无实板验证。
