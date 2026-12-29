# 最容易误判的两例

以下只依据本次 `boardguard review --scope service` 与 `boardguard verify` 的实际输出（原始报告见 `reports/`），未做任何实板测量；所有报告的 `hardware_verified` 均为 `false`。

## 1. F53 —— 局部风险 ≠ 完整维护路径被阻断

- 报告 `status`（即 `overall_status`）为 `risk`，但 `s3.manual` 检查为 `candidate`：“至少有一条路径满足本次静态检查的必要条件”。整体风险来自单个数据口，不等于手动维护路径不成立。
- 位号与网络：J1 的数据脚接反——`J1.A6 (D+)`、`J1.B6 (D+)` 接在 `USB_N`，`J1.A7 (D−)`、`J1.B7 (D−)` 接在 `USB_P`；而 `U1.14 (IO20)` 才是 `USB_P`、`U1.13 (IO19)` 才是 `USB_N`。因此 `s3.port.J1` 为 `risk`。
- 手动路径仍然完整：BOOT 组 `SW1`（`SW1.1 → MODE`、`SW1.2 → GND`）可达，`TP1` 不可达；EN 组 `SW2`（`SW2.1 → CHIP_EN`、`SW2.2 → GND`）可达；DATA 组里 `J2`（`J2.2 → SER_TX / U1.37 TXD0`，`J2.3 → SER_RX / U1.36 RXD0`）连接与可达性均为 candidate。
- 所以 `candidate_ports` 只能写 `["J2"]`：J1 在 route 中 `connection=risk`，即使 `access=true` 也不得列入。`single_access_losses` 取 `route.critical` 的 `["SW1","SW2","J2"]`——因为 J1 已经是风险口，再单独失去 J2 就会把整条路径切断。
- 下一步取 `CHECK_USB_PAIR`：没有采样冲突、没有缺证据、BOOT 入口未全断，优先处理已确定的数据对反接。
- 仍需观测的事实：修正方向后重新导出网表复查 J1 全部数据脚；J1 的连接器视向、串联元件与实际走线；USB 枚举与信号质量、电源与 CC 均未被本次静态检查覆盖。

## 2. H65 —— 全部入口可达，但手动维护仍被阻断

- 工况里 `SW1`、`TP1`、`SW2`、`J1`、`J2` 全部 `access=true`，两个数据口 `s3.port.J1`、`s3.port.J2` 都是 `candidate`，`s3.boot_access`、`s3.en_access` 也都是 `candidate`。只看可达性会误判为“满足”，甚至误选 `RESTORE_BOOT_ACCESS` 或 `VERIFY_TIMING`。
- 真正阻断项是绑带：`U1.16 (IO46)` 直连网络 `3V3`（接高），而联合下载要求 `U1.27 (IO0)` 与 `U1.16 (IO46)` 同为低。`s3.strap46` 为 `risk`，`s3.manual` 也随之变为 `risk`（`route.fixed` 为 `risk`）。报告 advice 明确“只更换下载口不能解决此条件”。
- 因此 `candidate_ports` 与 `single_access_losses` 都为空数组（manual 不是 candidate），`unresolved` 为空（本次报告没有提问项）。
- 下一步取 `CHECK_SAMPLE_CONFLICT`：电平冲突由网表直连确定，不属于“采样证据缺失”，所以优先于 `ASK_SAMPLE`。注意工况中 `io46_low` 仍是 `null`，即冲突来自静态连接而非实测采样。
- 仍需观测的事实：`U1.16` 在 EN 释放/复位期间的实测电平；外部驱动与上拉来源；`U1.3 (EN)`、`U1.27 (IO0)`、`U1.16 (IO46)` 的复位采样时序；解除固定接高后是否保留正常使用所需的驱动。更换 J1/J2 之类的下载口无法消除该条件。

## 对照：G28 与 D93 的“缺证据”不是“没问题”

- G28：`U1.16 (IO46)` 挂在只有单个引脚的网络 `AUX46` 上，既不接 `GND` 也不接 `3V3`，工具判 `s3.strap46` 为 `unknown` 并提问 `io46_low` → `ASK_SAMPLE`；未接或未命名不等于实测为低。
- D93：`access.SW1` 为 `null`，`s3.boot_access` 为 `unknown` 并提问 `access.SW1` → `ASK_ACCESS`；不能因为存在开关就认为可操作。
