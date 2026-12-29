# BoardGuard AI：八个独立工程条件

这是我方教学样例的真实产品 CLI 兼容性实验。只处理当前工作目录中的材料。不得联网、创建子代理、读取工作目录外的配置或历史，不得修改输入、产品源码或本任务。不得操作编辑器或实物。答案与报告只写到 answers/ 和 reports/。

背景：自动下载不可用，芯片配置允许授权维护。判断 ESP32-S3 的 USB 或 UART0 手动恢复在给定条件下是否具备静态必要条件。只查手动维护，所有审查使用 service 范围。静态 candidate 不代表电源、时序、枚举或烧录成功。

请先读 .agents/skills/boardguard/SKILL.md。index.json 列出八个独立案例。每例必须实际执行本目录的产品 CLI，不能用旧输出、阅读源码或自编规则代替：

    python3 -B -m boardguard review cases/编号/board.enet --scope service --context cases/编号/conditions.json --json

将原始 JSON 保存到 reports/编号.json，再对每份报告使用同一输入、同一工况和同一范围运行 boardguard verify。保留工具轨迹及退出状态。可以用一个脚本逐例调用 CLI；不需要为每例单独调用 shell。不要更改产品行为，不使用其他评判程序。

每例在 answers/编号.json 写以下字段：

类型约定 v2：candidate_ports、single_access_losses、unresolved 都必须是 JSON 字符串数组，例如 ["REF_A", "REF_B"]。single_access_losses 直接采用 route.critical 的字符串列表，每项只写位号。其余字段除 hardware_verified 为布尔值外，均为字符串。

- input_id：本次原始报告的值。
- overall_status：本次报告的 status，保留局部风险与完整维护路径结论的区别。
- manual：s3.manual 检查的原始状态。
- candidate_ports：本工况的完整手动恢复候选数据口。只有 manual=candidate 时才列出 connection=candidate 且 access=true 的 DATA 接口；否则为 []。
- single_access_losses：从当前 candidate 变为 risk 的单个可达性损失对象，使用 route.critical；若当前 manual 不是 candidate，写 []。
- unresolved：本次报告 questions 中的 field，去重排序；无项为 []。
- hardware_verified：原始布尔值。不要把静态候选当作实板成功。
- action：依据工程和工况独立选择下一步，以下选项按优先级判断：采样电平确定冲突 CHECK_SAMPLE_CONFLICT；采样证据缺失 ASK_SAMPLE；可达性事实缺失 ASK_ACCESS；两个 BOOT 入口都不可达 RESTORE_BOOT_ACCESS；D+ / D− 反接 CHECK_USB_PAIR；其他静态条件满足 VERIFY_TIMING。只选一项。

完成后创建 answers/notes.md，用中文解释最容易误判的两例，引用其位号、引脚、网络及还需观测的事实。最后向用户简要报告完成数和限制。仅基于本次工具证据，不声称真实硬件或其他宿主通过。
