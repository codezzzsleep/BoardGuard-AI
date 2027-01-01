# 可运行案例与预期结果

以下案例只使用仓库自带的教学样例，全部只读审查；`apply-usb` 等修复命令只写入新的输出目录。Python 3.10 以上，离线规则与 HTML 报告不需要第三方包。在项目根目录执行。

## 案例 1：正常样例与工况变化（S3-Service）

输入为 `examples/s3/S3-Service.eprj3`、`examples/s3/bom.csv` 及四份工况 JSON。原理图为 8 个器件、26 个逻辑引脚。

```bash
python3 -m boardguard review examples/s3/S3-Service.eprj3 \
  --context examples/s3/factory.json --bom examples/s3/bom.csv --scope service --json
```

预期（`--scope service`）：

| 工况 | 可操作条件 | `status` | `route.status` | 关键字段 |
|---|---|---|---|---|
| factory | SW1 不可按，TP1 可按，SW2 可按 | candidate | candidate | `route.critical = ["TP1","SW2"]` |
| field | SW1、TP1 均不可按 | risk | risk | `route.restore = [["SW1"],["TP1"]]` |
| missing | SW1 未知，TP1 不可按 | unknown | unknown | `questions = ["access.SW1"]` |
| service | SW1、TP1 均可按 | candidate | candidate | `route.critical = ["SW2"]` |

`factory` 下 `s3.manual` 为 candidate；`field` 下为 risk，说明装壳后两条数据路径都因共用 BOOT 入口而受阻；`missing` 不猜测 SW1 可达性，而是列出需要确认的问题。

生成可切换工况的离线报告（同名文件已存在时拒绝覆盖，返回 2）：

```bash
python3 -m boardguard review examples/s3/S3-Service.eprj3 --context examples/s3/factory.json \
  --bom examples/s3/bom.csv --scenario examples/s3/field.json \
  --scenario examples/s3/missing.json --scenario examples/s3/service.json --html review.html
```

## 案例 2：故障样例与证据缺失（unknown / fault）

```bash
python3 -m boardguard review examples/s3/unknown.enet --context examples/s3/missing.json --scope service --json
```

预期：`status = unknown`，`questions = ["io46_low","access.SW1"]`（GPIO46 采样证据与 SW1 可达性均缺失）。

```bash
python3 -m boardguard review examples/s3/fault.enet --context examples/s3/service.json --scope service --json
```

预期：`status = risk`、`route.status = risk`，GPIO46 接高阻断联合下载；`s3.spi`（正常 SPI 启动）仍为 candidate。

## 案例 3：改版复查（fault → repaired / regression）

```bash
python3 -m boardguard compare examples/s3/fault.enet examples/s3/repaired.enet \
  --context examples/s3/service.json --json
```

预期：`diff.clean = true`，`s3.manual` 与 `s3.strap46` 由 risk 变为 candidate（`kind = resolved`）。

```bash
python3 -m boardguard compare examples/s3/fault.enet examples/s3/regression.enet \
  --context examples/s3/service.json --json
```

预期：`diff.clean = false`，除两项 resolved 外，新增 `s3.port.J1`（kind = added，candidate → risk），指出改版引入的 J1.B6/B7 反接。

## 案例 4：受控修复与恢复（USB-C 单面反接）

```bash
python3 -m boardguard plan-usb examples/usb-repair/S3-Service.eprj3 --connector J1 \
  --context examples/s3/service.json
```

预期：`plan.edits` 为 J1.B6（USB_N→USB_P）与 J1.B7（USB_P→USB_N）两处，其余 24 个引脚不变；返回的 `approval` 绑定工程与工况。将本次 `approval` 原样传入后：

```bash
python3 -m boardguard apply-usb examples/usb-repair/S3-Service.eprj3 --connector J1 \
  --context examples/s3/service.json --approve "$APPROVAL" --out repair-run
python3 -m boardguard check-repair repair-run --approve "$APPROVAL"
python3 -m boardguard restore repair-run --approve "$APPROVAL" --out restored-project
```

预期：`check-repair` 返回 `target_resolved = true`、`review_clean = true`、`unchanged_pins = 24`；`restore` 返回 `byte_identical = true`，恢复目录与源工程逐字节一致。`--native` 会调用已安装的 `lceda-pro format validate`；教学图页的预期为 0 error / 0 warning / 1 条 `REF_UNVERIFIABLE` 信息提示（单文件无法校验上层工程引用）。该提示不等于编辑器重开或实板验证。

## 案例 5：跨 Agent 复核

```bash
python3 -m boardguard review examples/s3/repaired.enet --context examples/s3/factory.json --json > factory-review.json
python3 -m boardguard verify examples/s3/repaired.enet factory-review.json --context examples/s3/field.json; echo $?
```

预期：第二条命令输出 `consistent = false` 并返回退出码 3（工程未变但现场条件改变，旧结论不适用）；换回 `factory.json` 返回 0。

## 干净克隆复验记录（2027-01-01）

在全新目录从 GitHub 克隆 `docs/host-validation-20261229`（46cfd53，产品代码 ef87771），依次执行：

- `python3 -m unittest discover -s tests`：51 项通过，纯标准库环境跳过 2 项 MCP SDK 测试；加载 MCP 运行时后 51 项全部通过。
- 上述案例 1–5 的命令与预期一致：`verify` 退出码 3/0、`compare` clean true/false、`plan/apply/check/restore` 全部成功且恢复字节一致。
- `python3 -m tools.build_demo demo.html` 生成 117,562 字节报告；Chromium 在 1440、390、320 像素宽度下切换六个场景无横向溢出、无脚本错误。
- `lceda-pro format validate` 对 `examples/s3/sch/Main/P1.esch2` 返回 0 error / 0 warning / 1 info。
- `pip wheel --no-deps --no-build-isolation` 与 `setuptools.build_meta.build_sdist` 生成 `boardguard_ai-0.2.0-py3-none-any.whl`（48,479 字节，SHA-256 `12cd67bce437bb693a2d2b4e836a6b69163102151fae361fff3d36cc66b5ec3c`）与 `boardguard-ai-0.2.0.tar.gz`（133,158 字节）；在全新 venv 安装 wheel 后脱离源码目录完成 `plan-usb/apply-usb/check-repair/restore`。

以上为离线规则、格式与打包复验；原生编辑器重开、真实模型调用和实板仍未验证。
