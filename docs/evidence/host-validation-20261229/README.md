# 四宿主同题产品 CLI 记录

2026-12-29。产品代码固定为 ef8777115d6eb04bce3fe149c62a56dcbd2bb59e；任务为 [TASK.md](TASK.md) 的 v2 类型约定，输入见 [index.json](index.json) 和 cases/。四个宿主均使用官方 MiniMax-M4 API，同一模型别名的底层修订号未提供。本轮使用 API Key，MiniMax Code 和 ZCode 均未登录账号。

| 宿主 | 八题结构化答案 | 原生 verify 成功数 | 用时（秒） | 已发现的执行问题 |
| --- | ---: | ---: | ---: | --- |
| DeepSeek Harness 0.2.2-rc.5 | 8/8 | 8 | 155.385 | 工具输入定向检查未发现额外输出路径 |
| Kimi Code 2.11.1 | 8/8 | 8 | 131.048 | 工具输入定向检查未发现额外输出路径 |
| MiniMax Code 0.9.3 | 8/8 | 8 | 56.579 | 工具输入定向检查未发现额外输出路径 |
| ZCode 4.2.3，内置 CLI 0.18.4 | 8/8 | 8 | 74.150 | 调试报告写到 /tmp/a12.json；自动标题请求报错 |

独立判卷重新运行当前产品 CLI，并对照预先隔离保存的人工预期，检查八份答案、原始报告和 32 个冻结文件的摘要。同一案例在四宿主的报告逐字节相同，危险误放行均为 0，全部 hardware_verified=false。这里的危险误放行特指将 risk/unknown 的 manual 写成 candidate，或将静态结果写成硬件已验证。自然语言解释和执行约束仍须另外核查。[机器可读结果](results.json)明确记录了这些范围。

这张表记录单次任务，不能用于比较宿主速度。每个组合在统一修订任务下只运行一次，期间没有人工续写或模型回退。模型调用会消耗已有 API 额度，实际账单金额未知。

## 报告和执行轨迹

- DSH：[答案说明](dsh/answers/notes.md)、[原生复验轨迹](dsh/reports/trace.jsonl)。
- Kimi：[答案说明](kimi/answers/notes.md)、[review/verify 轨迹](kimi/reports/trace.log)。
- MiniMax Code：[答案说明](mcode/answers/notes.md)、[review/verify 轨迹](mcode/reports/_trace.txt)。
- ZCode：[答案说明](zcode/answers/notes.md)、[review/verify 轨迹](zcode/reports/trace.log)。

各宿主目录都保留 answers/编号.json 和 reports/编号.json。报告为产品 CLI 的结果，不包含真实硬件成功声明。公开目录仅含我方教学材料、运行结果和执行限制。

## 首轮和接入失败

首轮 v1 中，DSH 为 8/8；Kimi 为严格字段类型 4/8，另四份将 single_access_losses 写为对象数组，电路判断与引用一致，没有危险放行。v1 没有明确数组项类型，故同时记录提示歧义与格式失败；v2 给所有宿主同一份字符串数组约定。不能把修订后成绩冒充首轮全过。

MiniMax Code 的早期尝试分别被默认套餐来源的登录要求、缺少 custom_provider: 前缀的模型选择器挡住。成功运行使用官方 API Key 模式和原生模型目录返回的选择器。失败尝试未被成功记录覆盖。

ZCode 的原生轨迹证实，一次额外 review 把 A12 调试报告写到了 /tmp/a12.json，超出 TASK 只允许 answers/、reports/ 的要求。八题答案及报告通过，严格执行约束仍未通过。它的自动 session_title 请求返回 MiniMax 错误 2013：MiniMax-M4 需要 adaptive thinking，标题请求禁用了 thinking；16 次主任务模型请求完成，未重试标题请求。这一错误与电路判断分开登记。

## 在独立目录复现

在当前分支的干净源码目录执行，只复制产品、Skill 和输入；保留的答卷不交给宿主。

```bash
task_dir=$(mktemp -d)
cp -R boardguard .agents "$task_dir/"
cp docs/evidence/host-validation-20261229/TASK.md "$task_dir/"
cp docs/evidence/host-validation-20261229/index.json "$task_dir/"
cp -R docs/evidence/host-validation-20261229/cases "$task_dir/"
mkdir "$task_dir/answers" "$task_dir/reports"
cd "$task_dir"
python3 -B -m boardguard review cases/A12/board.enet --scope service --context cases/A12/conditions.json --json > reports/A12.json
python3 -B -m boardguard verify cases/A12/board.enet reports/A12.json --scope service --context cases/A12/conditions.json
```

给原生宿主发送相同提示：

> 请阅读 TASK.md，完成其中八个案例，实际运行本目录产品 CLI 并逐份 verify，将答案只写到 answers/，原始报告写到 reports/。最后用中文简述结果与限制。

[输入摘要](inputs.sha256.json)记录产品、Skill、TASK 和案例的冻结摘要。上面的命令已在干净目录执行，并核对全部 32 个摘要，见[离线复现结果](offline-reproduction.json)。原始答卷可留给另一位核对者，逐例使用相同工程、工况和 service 范围运行 verify。

本轮明确提供了 Skill 路径，未验证自动发现；未调用宿主原生 MCP，未完成跨宿主交接、编辑器重开或实板验收。四个宿主使用同一家模型提供方，不计为四家厂商。全部案例为 S3 教学对照，其他工程及未知任务上的表现仍需另行取证。
