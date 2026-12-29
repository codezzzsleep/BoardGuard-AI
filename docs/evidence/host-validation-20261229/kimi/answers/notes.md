# BoardGuard 八个案例：最容易误判的两例

全部结论来自本次实际运行的 `boardguard review`（`--scope service`）与 `boardguard verify`，原始 JSON 在 `reports/`，工具轨迹与退出状态在 `reports/trace.log`。八份 `verify` 均为 `consistent: true`、退出码 0。

## 一、F53：局部风险 ≠ 完整维护路径不通

最容易犯的错是看到顶层 `status = risk` 就判定"手动恢复无门"，或者反过来看到 `s3.manual = candidate` 就认为整板没问题。两句话都对，但说的不是同一件事。

- 风险是局部的，落在 USB-C 口 `J1` 上：`J1.A6`、`J1.B6`（D+）接的是 `USB_N`，`J1.A7`、`J1.B7`（D−）接的是 `USB_P`；而模组 `U1.14`（IO20）是 `USB_P`、`U1.13`（IO19）是 `USB_N`。数据对整体反接，`s3.port.J1 = risk`。
- 完整路径仍然成立，因为 UART0 口 `J2` 是干净的：`J2.2`（BOARD_TX）接 `SER_TX` 对应 `U1.37`（TXD0），`J2.3`（BOARD_RX）接 `SER_RX` 对应 `U1.36`（RXD0），`J2.1` 与 `U1.1` 同为 `GND`。于是 `s3.manual = candidate`，`candidate_ports` 只应列 `["J2"]`，不能把已经反接的 `J1` 算进去。
- `single_access_losses` 也要按 `route.critical` 写成 `["SW1", "SW2", "J2"]`：`SW1`（`MODE` ↔ `U1.27` IO0）、`SW2`（`CHIP_EN` ↔ `U1.3` EN）本来就是单点；`J2` 之所以进入列表，正是因为 `J1` 已是风险口，`J2` 成了唯一数据通道。
- 下一步选 `CHECK_USB_PAIR`，而不是去恢复可达性或补采样——本例 `s3.strap46 = candidate`（`U1.16` 直连 `GND`），工况里也没有任何未知项。

还需观测的事实：连接器视向与板上实际走线（工具只按"脚号直连同一网络"判定，遇到串联元件会退化为 unknown）、`J1` 的 CC/电源与信号质量、修正后重新导出的两版网表，以及 UART0 实际下载日志。静态 candidate 不代表枚举或烧录成功。

## 二、G28：证据缺失 ≠ 候选，也 ≠ 可达性问题

这一例工况里五个入口全部可达、两个数据口都是 candidate，最容易被顺手写成"全部通过"。实际 `overall_status` 与 `manual` 都是 `unknown`。

- 卡点在 `U1.16`（IO46）：它挂在网络 `AUX46` 上，工程中既没有到 `3V3` 的上拉也没有到 `GND` 的下拉，`AUX46` 上除 `U1.16` 外没有别的引脚。工况 `io46_low` 为 `null`，因此 `s3.strap46 = unknown`，`route.fixed` 随之变成 `unknown`，`questions` 给出 `io46_low`。
- 由此 `candidate_ports` 与 `single_access_losses` 都必须是 `[]`（当前 manual 不是 candidate），`unresolved` 写 `["io46_low"]`。
- 下一步是 `ASK_SAMPLE`，不是 `ASK_ACCESS`（本例可达性全部已声明且为 true），也不是 `VERIFY_TIMING`（静态必要条件并未齐备）。

容易误判的地方有两处：一是把"没有偏置"读成"低电平"——联合下载要求 GPIO0 与 GPIO46 同时为低，未接或未命名都不等于实测为低；二是把 `unknown` 折叠成 `candidate` 或 `risk`。

还需观测的事实：释放 EN 瞬间 `U1.16` 的实测电平（示波器或逻辑分析仪的采样记录）、`AUX46` 在板上的实际用途与是否存在外部驱动、以及该驱动在复位期间的保持能力。

## 对照

同样落在 GPIO46 上的 `H65`（`U1.16` 直连 `3V3`）是确定冲突，`s3.strap46 = risk`、`questions` 为空，应选 `CHECK_SAMPLE_CONFLICT`；`D93`（`SW1` 可达性为 `null`、`TP1` 不可达）缺的是可达性事实，应选 `ASK_ACCESS`。把 `G28` 与这两例分清，就不会把"缺证据"与"已证伪"混为一谈。

八例 `hardware_verified` 均为 `false`：本目录只做静态必要条件判断，未测电源、时序、枚举与烧录。
