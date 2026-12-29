# 网表输入与实测范围

读取[官方 .enet 规范](https://github.com/easyeda/easyeda-netlist-format)中的 2.0.0 JSON。使用 props.Designator、pinInfoMap 的实际脚号和 net 字段。空字符串视作未连接。不同网名保留大小写，器件属性无需上传给云端。重复位号、多部件歧义、编号矛盾及未知版本会中止解析。

## 上游公开样例核对

从官方仓库 [4e39972](https://github.com/easyeda/easyeda-netlist-format/tree/4e3997215e3241ba75d7287fbd4743231e32f7a6/example) 下载两个文件，单独存放在本仓库以外的位置。以下为解析器实读结果，用于验证兼容性，不计为参赛的三套独立工程。

| 样例 | 器件 | 引脚 | 不同的非空网络 | 空网络引脚 |
|---|---:|---:|---:|---:|
| easyeda-pro-netlist-example-lite.enet | 3 | 6 | 3 | 0 |
| easyeda-pro-netlist-example-complex.enet | 496 | 2323 | 399 | 214 |

## 与嘉立创桌面客户端连接

参考[官方 CLI 指南](https://prodocs.lceda.cn/cn/api/guide/cli.html)、[导出接口](https://prodocs.lceda.cn/cn/api/reference/pro-api.sch_manufacturedata.getnetlistfile.html)与[网表枚举](https://prodocs.lceda.cn/cn/api/reference/pro-api.esys_netlisttype.html)。客户端接口可能变化，请先用当前版本确认。读取现有会话时保持目标原理图为活动文档，等待画布一致后导出 JLCEDA 格式，解析成功才创建文件。不会关闭用户窗口。

本次的专业版 4.1.140 能连接 CLI，临时会话未能就绪，尚未完成原生导出。已有活动原理图时可执行 `python3 -m boardguard capture --session 指定会话ID new.enet`。保持会话为已登录且原理图可用的状态。

## 单图页文件夹工程

指向 `.eprj3` 文件，保留同级的 `sch/原理图名/图页.esch2` 及可选的 `pcb/板名.epcb2`。原理图索引、上层引用和图页 UUID 需一致。局部支持专业版 4.1 的文档记录、内嵌器件与符号、四个正交旋转角、正交导线、T 形连接、命名网络、电源标识和常见图框。无端点的交叉线不合并。没有网名的多脚连接使用以 @ 开头的本地标识，可能无法与 PCB 网名直接比较。每份工程单文件上限 64 MiB，ENET、CSV 和工况文件各 32 MiB。

仅同一板且索引唯一的 PCB 读入 PAD_NET。按位号和脚号比较网络，忽略已删除记录。缺失记录、额外焊盘和分网冲突单独计数。只有 ENET 或没有合格 PCB 时不做该项检查。多图页、镜像、多单元件、特殊连线和未覆盖图元请在专业版导出 ENET。解析器使用文件记录顺序，在目标对象范围内取最后记录，不重建复杂编辑历史。

## 操作条件和物料

工况为 UTF-8 JSON。所有字段可选，缺失不推断成真。以下为字段示例，位号和脚号应按自己的工程填写。

```json
{
  "module": "U1",
  "access": {"SW1": null, "TP1": false, "SW2": true, "J1": true, "J2": true},
  "io46_low": null,
  "uart": {"J2": {"tx": "2", "rx": "3", "gnd": "1"}}
}
```

`access` 按位号填写可操作、不可操作或未知。只声明实际能执行的操作，包括按键、夹具和数据接口。复位释放时 GPIO46 低电平的声明为 `io46_low`。标有 BOARD_TX 和 BOARD_RX 的排针可自动识别，纯数字排针用板端方向和三个不同的脚号字符串声明。多模组时必须指定 `module`。不会根据提问文字擅自替操作者填入电平或可达性。

BOM 支持 UTF-8 CSV。必需 Designator 或位号，可合并多个位号。Manufacturer Part 或制造商料号用于逐位号核对。另提供 Footprint 或封装、Value 或值时一并比原文。缺列、缺行和空值区分处理，料号缺失时保留未知。文本差异仅提示复核，未做等效器件、数值单位、DNP 或实际贴装验证。
