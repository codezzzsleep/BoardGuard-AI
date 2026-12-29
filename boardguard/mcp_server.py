"""Optional MCP stdio transport. No file writes, editor calls or hosted models."""

import argparse
from pathlib import Path
from typing import Any, Literal

from .netlist import InputError, load_bom
from .project import open_project
from .review import compare, inspect
from .repair import propose

Scope = Literal["both", "boot", "service", "uart", "usb"]


def server(root: Path):
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    root = root.resolve(strict=True)
    if not root.is_dir():
        raise InputError("--root 应指向工程所在目录")
    app = FastMCP("BoardGuard AI", log_level="WARNING")
    readonly = ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
    )

    def local(name):
        path = (root / name).resolve()
        if Path(name).is_absolute() or not path.is_relative_to(root):
            raise InputError("请提供授权目录内的相对文件名")
        return path

    @app.tool(annotations=readonly)
    def boardguard_review(
        project: str, scope: Scope = "both", context: dict | None = None, bom: str | None = None
    ) -> dict[str, Any]:
        """读取指定的 .eprj3 或 .enet，审查 ESP32-S3 启动与手动维护。工况可含 access、io46_low、uart、module。按 questions 追问，不能代填未知事实。"""
        return inspect(
            open_project(local(project)), context, scope, load_bom(local(bom)) if bom else None
        )

    @app.tool(annotations=readonly)
    def boardguard_compare(
        before: str,
        after: str,
        scope: Scope = "both",
        context: dict | None = None,
        bom: str | None = None,
        before_bom: str | None = None,
    ) -> dict[str, Any]:
        """在相同工况重读两版，核对消失、保留、新增和无法核实项。bom 为新版，未指定 before_bom 则两版共用。"""
        first = boardguard_review(before, scope, context, before_bom or bom)
        last = boardguard_review(after, scope, context, bom)
        return {"diff": compare(first, last), "before": first, "after": last}

    @app.tool(annotations=readonly)
    def boardguard_plan_usb(project:str,connector:str,context:dict|None=None)->dict[str,Any]:
        """只读预览独立单页工程的 USB-C 单面差分对互换。把计划交给用户核对，不自动批准，不写工程。"""
        return propose(local(project),connector,context).preview()

    return app


def main():
    parser = argparse.ArgumentParser(description="BoardGuard · 只读 MCP stdio 服务")
    parser.add_argument("--root", type=Path, required=True, help="可读取工程的根目录")
    args = parser.parse_args()
    try:
        server(args.root).run(transport="stdio")
    except ImportError as e:
        parser.error(f"请安装 boardguard-ai[mcp] · {e}")
    except (InputError, OSError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
