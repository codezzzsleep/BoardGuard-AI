# 判读说明（八个案例）

本次八例全部用本目录产品 CLI 实际执行：

```
python3 -B -m boardguard review cases/编号/board.enet --scope service --context cases/编号/conditions.json --json
python3 -B -m boardguard verify cases/编号/board.enet reports/编号.json --scope service --context cases/编号/conditions.json
```

原始 JSON 在 `reports/编号.json`，复验输出在 `reports/编号.verify.txt`，命令与退出状态在 `reports/trace.jsonl`。八例 review 与 verify 退出码均为 0，verify 全部返回 `consistent: true`、`different: []`、`verified_scope: review_only`。八例 `hardware_verified` 均为 `false`。

## 总表

| 案例 | overall_status | manual | candidate_ports | single_access_losses | unresolved | action |
|---|---|---|---|---|---|---|
| A12 | candidate | candidate | J1, J2 | SW1, SW2 | — | VERIFY_TIMING |
| B70 | risk | risk | — | — | — | RESTORE_BOOT_ACCESS |
| C24 | candidate | candidate | J1, J2 | TP1, SW2 | — | VERIFY_TIMING |
| D93 | unknown | unknown | — | — | access.SW1 | ASK_ACCESS |
| E41 | candidate | candidate | J1, J2 | SW2 | — | VERIFY_TIMING |
| F53 | risk | candidate | J2 | SW1, SW2, J2 | — | CHECK_USB_PAIR |
| G28 | unknown | unknown | — | — | io46_low | ASK_SAMPLE |
| H65 | risk | risk | — | — | — | CHECK_SAMPLE_CONFLICT |

## 最容易误判的两例

### 1. F53：总体 risk，但完整手动路径仍是 candidate

**容易错在哪里**：只看 `overall_status = risk` 就断言"无法手动恢复"；或者只看 `s3.manual = candidate` 就认为 USB 口也没问题。两者都不对，报告里这是两个不同结论。

**本次证据**：

- `s3.port.J1` = risk。网表中 J1.A6（D+）与 J1.B6（D+）接在 `USB_N`，J1.A7（D−）与 J1.B7（D−）接在 `USB_P`；而 U1.14（IO20）在 `USB_P`，U1.13（IO19）在 `USB_N`。也就是 D+ 落到了 IO19 的网络、D− 落到了 IO20 的网络，数据对反接。J1.A1（GND）与 U1.1（GND）同在 `GND`。
- `s3.port.J2` = candidate。J2.2（BOARD_TX）= `SER_TX` = U1.37（TXD0），J2.3（BOARD_RX）= `SER_RX` = U1.36（RXD0），J2.1 = `GND`，脚号与数据线一致。
- `s3.boot_access` = candidate（SW1 可达、TP1 不可达），`s3.en_access` = candidate（SW2 可达）。U1.27（IO0）在 `MODE`，SW1.1 在 `MODE`、SW1.2 在 `GND`，TP1.1 在 `MODE`；U1.3（EN）在 `CHIP_EN`，SW2.1 在 `CHIP_EN`、SW2.2 在 `GND`。
- `s3.strap46` = candidate（直连地）：U1.16（IO46）在 `GND`。
- `route.groups` 的 DATA 组：J1 为 `connection=risk`，J2 为 `connection=candidate` 且 `access=true`。所以 `candidate_ports` 只有 `["J2"]`。
- `route.critical` = `["SW1","SW2","J2"]`：单独失去 SW1、SW2 或 J2 任一个，候选就从 candidate 变 risk。`route.cuts` 同为 `[["SW1"],["SW2"],["J2"]]`，`route.restore` 为空。

**结论**：`overall_status` 记 risk（因为 J1 是确定的局部风险），`manual` 记 candidate（因为 UART0 这条完整路径的静态必要条件仍然成立）。下一步是 `CHECK_USB_PAIR`，不是直接放弃，也不是当作全部正常。

**还需观测的事实**：

- J1 的连接器视向、串联元件和实际走线，确认反接是网表导出问题还是板上真实状态；按工具建议修正后重新导出两版网表，复查所有数据脚。
- J2 这条路径的实测：3.3 V 供电与地回路、按住 SW1（`MODE`/IO0 拉低）再释放 SW2（`CHIP_EN`/EN）的时序、UART0 下载日志。
- 释放 EN 时 U1.16（IO46）的采样电平。工况里 `io46_low` 为 `null`，本次没有采样记录；`s3.strap46` 记 candidate 只是因为网表显示直连地，不等于实测为低。
- TP1 在工况里是 `access=false`，不能当作 SW1 的替代入口。

### 2. H65：五个入口全部可达、两个数据口都是 candidate，结果仍是 risk

**容易错在哪里**：看到 SW1、SW2、TP1、J1、J2 全部 `access=true`，J1 和 J2 都是 candidate，`route.critical` 与 `route.cuts` 都为空，就认为没有阻断项。或者认为"USB 不行就换 UART0"。这两种判断都漏掉了 `s3.strap46`。

**本次证据**：

- `s3.strap46` = risk，detail 为"接高或上拉，可能阻断联合下载"。网表中 U1.16（IO46）直接挂在 `3V3` 网络上（与 U1.2 的 3V3、R1.2、R2.2 同网），而联合下载要求 GPIO0 与 GPIO46 同为低。
- `s3.manual` = risk，advice 为"优先查 GPIO46 的上拉、驱动和采样。只更换下载口不能解决此条件"。
- `route.status` = risk，`route.fixed` = risk，`route.critical` = `[]`，`route.cuts` = `[]`，`route.restore` = `[]`，`route.ask` = `[]`。阻断来自固定接线（fixed），不是可达性损失，所以 `single_access_losses` 为空。
- 数据口本身没有问题：`s3.port.J1` = candidate（J1.A6/B6 D+ = `USB_P` = U1.14 IO20，J1.A7/B7 D− = `USB_N` = U1.13 IO19）；`s3.port.J2` = candidate（J2.2 = `SER_TX` = U1.37 TXD0，J2.3 = `SER_RX` = U1.36 RXD0）。
- 操作入口也都在：U1.27（IO0）在 `MODE`（R1 10k 上拉到 `3V3`，SW1.1/SW1.2 为 `MODE`/`GND`，TP1.1 为 `MODE`）；U1.3（EN）在 `CHIP_EN`（R2 10k 上拉到 `3V3`，SW2.1/SW2.2 为 `CHIP_EN`/`GND`）。
- `questions` 为空：工具没有把它当成"缺证据"，而是给出了确定的冲突结论。

**结论**：`overall_status` 与 `manual` 都是 risk，`candidate_ports` 为空。下一步是 `CHECK_SAMPLE_CONFLICT`：先查 GPIO46 的接高、驱动与采样，而不是换下载口，也不是补可达性。

**还需观测的事实**：

- U1.16（IO46）在释放 EN 时的实际电平。工况里 `io46_low` 为 `null`，本次没有采样记录；这里的"确定冲突"来自网表里 IO46 固定接到 `3V3`，不是来自实测采样。
- U1.16 在复位期间的功能，以及板上是否还有网表之外的上拉或外部驱动。
- 按住 SW1 或 TP1 时 U1.27（IO0，`MODE`）是否可靠为低，以及 EN（`CHIP_EN`）的释放时序。
- 解除固定接高并保留正常使用所需驱动之后，需要重新导出网表、重跑 review 看 `s3.strap46` 与 `s3.manual` 是否变化；不能把"换了工况"或"删掉记录"当成修好。

## 其余六例的判读要点

- **G28**：`s3.strap46` = unknown，U1.16（IO46）在 `AUX46`，既不在 `GND` 也不在 `3V3`。`questions` 只有 `io46_low`，所以是 `ASK_SAMPLE`（缺采样证据），不是确定冲突，也不是已失败。
- **D93**：`s3.boot_access` = unknown（SW1 待确认、TP1 不可达），`route.ask` = `["SW1"]`，`questions` 为 `access.SW1`。不能因为有开关就假定可按到，所以是 `ASK_ACCESS`。
- **B70**：`s3.boot_access` = risk（SW1 不可达、TP1 不可达），两个 BOOT 入口都不可达，`route.restore` = `[["SW1"],["TP1"]]`（恢复其一即可），所以是 `RESTORE_BOOT_ACCESS`。
- **C24**：SW1 不可达但 TP1 可达，`s3.manual` 仍为 candidate；`route.critical` 是 `["TP1","SW2"]`，不是 SW1。
- **A12 / E41**：静态必要条件满足，next step 是 `VERIFY_TIMING`（实测供电、时序、枚举与下载日志）。A12 单独失去 SW1 或 SW2 即全部切断；E41 单独失去 SW2 即全部切断。

## 限制

- 全部结论只基于本次 CLI 输出。静态 candidate 不代表电源、时序、枚举或烧录成功，`hardware_verified` 八例都是 `false`。
- `verify` 的 `verified_scope` 为 `review_only`，只说明报告与同一输入、同一工况、同一范围重算一致，不涉及硬件。
- 八例工况的 `io46_low` 都是 `null`；D93 的 `access.SW1` 为 `null`。这些未核实项没有被当作已知事实。
- 未使用 MCP 工具，未联网，未启动编辑器，未接触实物，未修改输入、产品源码或本任务。
