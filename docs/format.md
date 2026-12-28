# 网表输入与实测范围

首版读取[官方 .enet 规范](https://github.com/easyeda/easyeda-netlist-format)中的 2.0.0 JSON。使用 props.Designator、pinInfoMap 的实际脚号和 net 字段。空字符串视作未连接。不同网名保留大小写，器件属性无需上传给云端。重复位号、多部件歧义、编号矛盾及未知版本会中止解析。

## 上游公开样例核对

从官方仓库 [4e39972](https://github.com/easyeda/easyeda-netlist-format/tree/4e3997215e3241ba75d7287fbd4743231e32f7a6/example) 下载两个文件，单独存放在本仓库以外的位置。以下为解析器实读结果，用于验证兼容性，不计为参赛的三套独立工程。

| 样例 | 器件 | 引脚 | 不同的非空网络 | 空网络引脚 |
|---|---:|---:|---:|---:|
| easyeda-pro-netlist-example-lite.enet | 3 | 6 | 3 | 0 |
| easyeda-pro-netlist-example-complex.enet | 496 | 2323 | 399 | 214 |

## 与嘉立创桌面客户端连接

参考[官方 CLI 指南](https://prodocs.lceda.cn/cn/api/guide/cli.html)、[导出接口](https://prodocs.lceda.cn/cn/api/reference/pro-api.sch_manufacturedata.getnetlistfile.html)与[网表枚举](https://prodocs.lceda.cn/cn/api/reference/pro-api.esys_netlisttype.html)。客户端接口可能变化，请先用当前版本确认。读取现有会话时保持目标原理图为活动文档，等待画布一致后导出 JLCEDA 格式，解析成功才创建文件。不会关闭用户窗口。

当前开发环境无专业版客户端。会话分支仅通过模拟 CLI 返回值测试，尚待真机联调。离线网表不能证明原理图与 PCB 一致，也不包含完整制造或装配验证。
