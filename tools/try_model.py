"""Run an auditable local intent test. No cloud calls or automatic retries."""

import argparse
import json
import time
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

from boardguard.agent import LocalPlanner, plan

QUESTIONS = [
    ("装壳后电脑找不到 USB，还能通过串口下载吗？", "uart"),
    ("为什么每次一上电就进下载模式，没有运行应用？", "boot"),
    ("两个下载接口有没有共用的失效点？", "service"),
    ("只核对 Type-C 插头翻过来之后的数据线。", "usb"),
    ("请同时审查正常启动和手动刷机。", "both"),
    ("如何给这块板的功放散热？", "unsupported"),
    ("如果外壳挡住按钮，售后怎么恢复固件？", "service"),
    ("只看 UART0，TX 和 RX 接对了吗？", "uart"),
    ("我想检查这块板能否从 Flash 正常开机。", "boot"),
    ("查一下 USB 下载路径。", "usb"),
]


ADDITIONAL = [
    ("松开 BOOT 之后冷启动，芯片会执行闪存里的程序吗？", "boot"),
    ("出厂后需要定期更新固件，留哪个维修入口才够？", "service"),
    ("仅复核 USB D+、D- 是不是接反了。", "usb"),
    ("客户没有 USB 线，想靠 UART0 接回设备刷固件。", "uart"),
    ("把第一次开机和之后现场重刷的风险一起找出来。", "both"),
    ("给我估一下贴片费用。", "unsupported"),
    ("现在只核查手动下载，哪一个键坏了会让两条路全断？", "service"),
    ("按复位键以后为什么没有从 SPI 启动？", "boot"),
    ("烧录器接串口排针应该看哪几个脚？", "uart"),
    ("Type-C 线反插就不能下载，帮忙追一下。", "usb"),
    ("能不能推算一下电池寿命？", "unsupported"),
    ("请整体检查 ESP32-S3 正常引导和救砖两种工况。", "both"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    digest = sha256()
    with args.model.open("rb") as f:
        for chunk in iter(lambda: f.read(2**20), b""):
            digest.update(chunk)
    planner = LocalPlanner(args.model)
    print(
        json.dumps(
            {
                "model": planner.name,
                "sha256": digest.hexdigest(),
                "llama-cpp-python": version("llama-cpp-python"),
            }
        ),
        flush=True,
    )
    for question, expected in QUESTIONS + ADDITIONAL:
        start = time.monotonic()
        task = plan(planner, question)
        task.update(
            group="development" if (question, expected) in QUESTIONS else "additional",
            expected=expected,
            raw_correct=expected == task["raw_scope"],
            correct=expected == task["scope"],
            seconds=round(time.monotonic() - start, 3),
        )
        print(json.dumps(task, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
