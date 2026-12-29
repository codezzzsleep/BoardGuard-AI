# 两例最易误判的说明（仅基于本次 CLI 报告）

## F53：整体 risk，但手动维护路径仍为 candidate

- 本次 `overall_status` 为 `risk`，而 `s3.manual` 检查为 `candidate`（"至少有一条路径满足本次静态检查的必要条件"）。两者不矛盾：`risk` 来自单个数据口的局部风险，`candidate` 是"是否还剩一条完整手动恢复路径"的结论。若把整体 `risk` 直接读成"无法手动恢复"，就会误判。
- 局部风险在 USB 口 J1：`s3.port.J1` 为 `risk`，J1 的 A6/B6（D+）接到网络 `USB_N`，A7/B7（D−）接到 `USB_P`，而模组侧 U1 脚 14 IO20 是 `USB_P`、脚 13 IO19 是 `USB_N`——即 D+/D− 反接。
- 剩余可用路径经 UART0：J2 脚 2 BOARD_TX→`SER_TX`（U1 脚 37 TXD0），脚 3 BOARD_RX→`SER_RX`（U1 脚 36 RXD0），脚 1 GND；`route.groups` 中 DATA 仅 J2 为 `connection=candidate` 且 `access=true`，因此 `candidate_ports` 只有 `["J2"]`，不能把 J1 算作候选数据口。
- `single_access_losses` 取 `route.critical`＝`["SW1","SW2","J2"]`（BOOT 的 SW1 脚 1 A→`MODE`、脚 2 B→`GND`；EN 的 SW2 脚 1 A→`CHIP_EN`），即这三者中任一单独失去可达性，当前 candidate 就会变为 risk；TP1 不可达但不是关键单点。
- 下一步选 `CHECK_USB_PAIR`（修 USB 差分对），但即使改对，静态 candidate 仍不等于烧录成功。
- 还需观测的事实：J1 上 D+/D− 与 `USB_P`/`USB_N` 的实际对应关系（板上线序与连接器方向）、USB 枚举与 UART0 实际下载波形、EN 释放时序。

## G28：unknown，不是 risk，也不是通过

- `s3.strap46` 为 `unknown`（"没有充分的低电平依据。未接或未命名不等于实测为低"）：U1 脚 16 IO46 挂在网络 `AUX46` 上，既未直连 `GND` 也没有采样证据。`s3.manual` 因此为 `unknown`，`overall_status` 同为 `unknown`。
- 误判点有两个：一是把"IO46 没接/网络未命名"当成"低电平"从而写成 candidate；二是把 `unknown` 当成 `risk` 写成"维护不可用"。报告给出的唯一未决项是 `questions` 中的 `io46_low`，所以 `unresolved`＝`["io46_low"]`，`candidate_ports` 与 `single_access_losses` 按约定均为 `[]`。
- 其余条件本次是满足的：BOOT 侧 SW1 脚 1 A→`MODE`（U1 脚 27 IO0）、脚 2 B→`GND`，SW1 可达、TP1 不可达；EN 侧 SW2 脚 1 A→`CHIP_EN`（U1 脚 3 EN）、脚 2 B→`GND`，可达；J1 的 D+→`USB_P`/D−→`USB_N` 与 J2 的 `SER_TX`/`SER_RX`（TXD0 脚 37、RXD0 脚 36）均无风险。
- 下一步选 `ASK_SAMPLE`（采样证据缺失，优先于可达性与时序判断）。
- 还需观测的事实：释放 EN 的瞬间 U1 脚 16 IO46 的实际电平（是否被外部驱动或上拉拉高）、`AUX46` 上到底接了什么；这些确认后需用新工况重跑，不能用本次结论代替。

## 通用限制

所有结论来自本次 `boardguard review --scope service` 的静态报告，`hardware_verified` 均为 `false`；静态 candidate 不代表电源、时序、枚举或烧录成功，也未在真实硬件或其他宿主上验证。
