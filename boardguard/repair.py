"""Conservative offline USB-C repair for an isolated, schematic-only JLCEDA project.

A plan is derived from the input each time, never loaded as a set of instructions.
There is no in-place edit operation.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile

from .netlist import Board, InputError, unique_fields
from .project import Project, _safe_file, _sheet, open_project
from .review import OK, compare, inspect
from .report import render

VERSION="boardguard.usb-pair/1"


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",",":"))


def digest(raw):
    return sha256(raw).hexdigest()


def require(test, message):
    if not test:
        raise InputError(message)


def component(text):
    require(isinstance(text,str) and bool(text.strip()) and text not in (".","..")
            and not any(s in text for s in ("/","\\",":","\x00")),"工程名或图页路径无效")
    return text


@dataclass(frozen=True)
class Snapshot:
    name:str
    relative:Path
    index:bytes
    sheet:bytes
    uid:str
    schematic:str

    def manifest(self):
        return {self.name:digest(self.index),self.relative.as_posix():digest(self.sheet)}

    def project(self, editable=None):
        parts=_sheet(self.sheet,self.uid,self.schematic,editable=editable)
        board=Board(parts,digest(self.index+b"\0"+self.sheet),"eprj3/folder")
        return Project(board,self.name,self.relative.relative_to("sch").with_suffix("").as_posix(),
                       notes=["未获得同一板的 PCB 焊盘分网，未核实 PCB 一致性"])

    def write(self, directory):
        directory.mkdir(mode=0o700)
        (directory/self.relative).parent.mkdir(parents=True)
        for file,raw in [(self.name,self.index),(self.relative,self.sheet)]:
            with (directory/file).open("xb") as fp:
                fp.write(raw)


def snapshot(path:Path):
    """Only accept a two-file project, never recursively copy adjacent files."""
    require(path.suffix.lower()==".eprj3","受控纠错只支持独立的 .eprj3 单页工程，ENET 仅供审查")
    root=path.parent
    require(not root.is_symlink() and not path.is_symlink(),"拒绝链接的工程文件或目录")
    raw=_safe_file(root,path)
    try:
        data=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique_fields)
        profile=data["profile"]
        require(data.get("format")=="folder" and len(profile["sheets"])==1
                and len(profile["schematics"])==1 and len(profile["boards"])==1
                and not profile.get("pcbs") and not profile.get("panels"),
                "只允许单页且尚未建立 PCB 或拼板的原理图工程")
        uid,page=next(iter(profile["sheets"].items()))
        parent=page["schematic_uuid"]
        schematic=profile["schematics"][parent]
        require(uid==page["uuid"] and parent==schematic["uuid"] and schematic["board"] in profile["boards"],
                "工程索引 UUID 不一致")
        rel=Path("sch")/component(schematic["name"])/(component(page["title"])+".esch2")
        expected={root:{path.name,"sch"},root/"sch":{rel.parent.name},root/rel.parent:{rel.name}}
        for folder,names in expected.items():
            require(not folder.is_symlink() and folder.is_dir(),"工程目录缺失或为符号链接")
            entries=list(folder.iterdir())
            require({f.name for f in entries}==names and not any(f.is_symlink() for f in entries),
                    "工程须独立存放，仅包含工程索引及 sch 下的目标图页，不能含链接或其他文件")
        return Snapshot(component(path.name),rel,raw,_safe_file(root,root/rel),uid,parent)
    except InputError:
        raise
    except (KeyError,TypeError,AttributeError,ValueError,IndexError) as exc:
        raise InputError("无法安全解析工程索引") from exc


def _replace_labels(before,edits):
    """Replace exactly two scalar tokens, preserving the rest byte for byte."""
    wanted={row["attr"]:row for row in edits}
    require(len(wanted)==2,"两个数据脚需要互相独立的网络标签")
    found=set()
    active=False
    pages=0
    objects=set()
    lines=before.sheet.splitlines(keepends=True)
    for number,line in enumerate(lines):
        if not line.strip():
            continue
        header,body=line.split(b"||",1)
        meta=json.loads(header.decode("utf-8-sig"),object_pairs_hook=unique_fields)
        if meta["type"]=="DOCHEAD":
            doc=json.loads(body.rstrip().removesuffix(b"|"),object_pairs_hook=unique_fields)
            active=doc["docType"]=="SCH_PAGE"
            if active:
                pages+=1
                require(pages==1 and doc["uuid"]==before.uid and not doc.get("deleted"),
                        "图页包含历史记录或额外文档，拒绝改写")
            continue
        if not active:
            continue
        ident=meta["id"]
        require(ident not in objects and body.rstrip().removesuffix(b"|").strip(),
                "图页存在重复对象或删除记录，请先整理工程")
        objects.add(ident)
        if ident not in wanted:
            continue
        row=wanted[ident]
        item=json.loads(body.rstrip().removesuffix(b"|"),object_pairs_hook=unique_fields)
        require(meta["type"]=="ATTR" and item["key"]=="NET" and item["value"]==row["from"],
                "标签的来源与引脚不一致")
        token=re.compile(rb'("value"\s*:\s*)'+re.escape(json.dumps(row["from"]).encode()))
        modified,total=token.subn(lambda m:m.group(1)+json.dumps(row["to"]).encode(),body)
        require(total==1,"无法唯一定位 NET 文本")
        check=json.loads(modified.rstrip().removesuffix(b"|"),object_pairs_hook=unique_fields)
        require(check=={**item,"value":row["to"]},"修改超出批准的标签范围")
        row["line"]=number+1
        lines[number]=header+b"||"+modified
        found.add(ident)
    require(found==wanted.keys(),"未找到预期的两个网络标签")
    return Snapshot(before.name,before.relative,before.index,b"".join(lines),before.uid,before.schematic)


def _pins(project):
    return {(ref,p.number):(p.name,p.net) for ref,part in project.board.parts.items() for p in part.pins}


def _changes(project,connector,target,editable):
    parts=project.board.parts
    require(isinstance(connector,str) and connector in parts and connector!=target,
            "请指定原理图中的 USB-C 连接器位号")
    require(re.search(r'USB|TYPE[ -]?C',parts[connector].model,re.I),
            "型号不能确认是 USB-C 连接器")
    pins=_pins(project)
    usb={n:pins.get((connector,n),("","")) for n in ("A6","B6","A7","B7")}
    for n,(name,_) in usb.items():
        sign=r"(?:D\+|DP)[12]?" if n[1]=="6" else r"(?:D-|DN|DM)[12]?"
        require(re.fullmatch(sign,name.upper()),f"{connector}.{n} 脚名或极性不明确")
    p=pins.get((target,"14"),("",""))[1]
    m=pins.get((target,"13"),("",""))[1]
    require(p and m and p!=m and all(re.fullmatch(r"[A-Za-z0-9_+./-]{1,96}",n) for n in (p,m)),
            "模组 USB 网络缺失、同网或网名不受支持")
    allowed={(target,"14"),(target,"13")}|{(connector,n) for n in usb}
    require({k for k,(_,v) in pins.items() if v in (p,m)}==allowed,
            "数据网还连接其他引脚，或存在串联器件，不能自动改写")
    faces={f:(usb[f+"6"][1],usb[f+"7"][1]) for f in "AB"}
    require(sorted(faces.values())==sorted([(p,m),(m,p)]),
            "只自动处理单面 D+ 与 D− 互换、另一面已确认正确的情况")
    side=next(k for k,v in faces.items() if v==(m,p))
    edits=[]
    for pin,source,dest,target_pin in [(side+"6",m,p,"14"),(side+"7",p,m,"13")]:
        attr=editable.get((connector,pin))
        require(attr,f"{connector}.{pin} 缺少独立、未锁定的单段导线标签")
        edits.append({"pin":pin,"from":source,"to":dest,"attr":attr,"target_pin":target_pin})
    return edits


@dataclass(frozen=True)
class Proposal:
    original:Snapshot
    candidate:Snapshot
    plan:dict
    review:dict

    @property
    def approval(self):
        return digest(canonical(self.plan).encode())

    def preview(self):
        return {"plan":self.plan,"approval":self.approval,"written":False}


def _propose(original,connector,context):
    editable={}
    old=original.project(editable)
    prior=inspect(old,context)
    chip=prior["target"]
    edits=_changes(old,connector,chip,editable)
    candidate=_replace_labels(original,edits)
    new=candidate.project()
    expected=_pins(old)
    for row in edits:
        key=(connector,row["pin"])
        expected[key]=(expected[key][0],row["to"])
    require(_pins(new)==expected and new.board.parts.keys()==old.board.parts.keys(),
            "复验发现未批准的引脚改动")
    result=inspect(new,prior["context"])
    diff=compare(prior,result)
    target_id="s3.port."+connector
    require(any(c["id"]==target_id and c["kind"]=="resolved" for c in diff["changes"]),
            "修正后仍未通过目标数据口检查")
    require(not any(c["kind"]=="added" for c in diff["changes"]),"修正引入新风险")
    before_states={c["id"]:c["status"] for c in prior["checks"]}
    after_states={c["id"]:c["status"] for c in result["checks"]}
    require(before_states.keys()==after_states.keys() and all(
        status!=OK or after_states[key]==OK for key,status in before_states.items()
    ),"复验丢失检查项或原有证据")
    plan={"schema":VERSION,"project":original.name,"sheet":original.relative.as_posix(),
          "connector":connector,"module":chip,"context":prior["context"],
          "before":original.manifest(),"after":candidate.manifest(),
          "edits":edits,"checked_pins":len(expected),"unchanged_pins":len(expected)-2,
          "diff":diff,"review_status":result["status"],"maintenance":result["route"]["status"],
          "hardware_verified":False}
    result.update(previous=prior,diff=diff)
    return Proposal(original,candidate,plan,result)


def propose(path,connector,context=None):
    try:
        return _propose(snapshot(path),connector,context)
    except InputError:
        raise
    except (KeyError,ValueError,TypeError,AttributeError,IndexError,OverflowError) as exc:
        raise InputError("图页包含不支持的记录，无法生成纠错计划") from exc


def validate_sheet(path):
    proc=subprocess.run(["lceda-pro","format","validate","--file",str(path.resolve())],
                        capture_output=True,timeout=60,check=False)
    try:
        response=json.loads(proc.stdout.decode("utf-8-sig"),object_pairs_hook=unique_fields)
        result=response["value"]
        summary=result["summary"]
        require(proc.returncode==0 and response["ok"] is True and result["ok"] is True
                and summary["error"]==0 and summary["warning"]==0 and
                result["input"]["bytes"]==path.stat().st_size,"原生格式校验未通过或存在警告")
        return summary
    except InputError:
        raise
    except (ValueError,KeyError,TypeError) as exc:
        raise InputError("未得到可核对的嘉立创格式校验结果") from exc


def _authorize(proposal,approval):
    require(proposal.approval==approval,"确认摘要不一致。工程、工况或计划已变，请重新预览")


def _destination(directory,source):
    require(directory.parent.is_dir(),"请先建立输出的父目录")
    require(not directory.is_symlink() and not directory.exists(),"目标目录已存在，拒绝覆盖")
    require(not directory.resolve().is_relative_to(source.resolve()),"输出须在源目录外")


def _record(proposal):
    return {"approval":proposal.approval,"plan":proposal.plan}


def _recover(bundle,approval):
    require(not bundle.is_symlink() and not (bundle/"receipt.json").is_symlink(),
            "拒绝链接的记录包")
    try:
        receipt=json.loads(_safe_file(bundle,bundle/"receipt.json"),object_pairs_hook=unique_fields)
        plan=receipt["plan"]
        require(digest(canonical(plan).encode())==approval and receipt["approval"]==approval,
                "记录与确认摘要不符")
        name=component(plan["project"])
        proposal=propose(bundle/"backup"/name,plan["connector"],plan["context"])
        _authorize(proposal,approval)
        require(canonical(receipt)==canonical(_record(proposal)),"记录包与备份内容不一致")
        return proposal
    except InputError:
        raise
    except (KeyError,ValueError,TypeError) as exc:
        raise InputError("纠错记录包格式不正确") from exc


def check_copies(bundle,proposal,native=False):
    """No successful outcome is taken from a saved report."""
    reports=[]
    formats={}
    for name,expected in (("backup",proposal.original),("candidate",proposal.candidate)):
        path=bundle/name/expected.name
        require(snapshot(path)==expected,"副本内容偏离批准范围，请重新生成")
        if native:
            formats[name]=validate_sheet(path.parent/expected.relative)
        project=open_project(path)
        require(_pins(project)==_pins(expected.project()),"回读引脚与预期不一致")
        reports.append(inspect(project,proposal.plan["context"]))
        require(snapshot(path)==expected,"验证期间副本已发生变化")
    before,after=reports
    diff=compare(before,after)
    require(diff==proposal.plan["diff"],"两版重算结果与计划不一致")
    verification={"approval":proposal.approval,"target_resolved":True,
                  "review_status":after["status"],"maintenance":after["route"]["status"],
                  "review_clean":diff["clean"],"checked_pins":proposal.plan["checked_pins"],
                  "unchanged_pins":proposal.plan["unchanged_pins"],
                  "format_validation":formats or None,"editor_reopened":False,
                  "hardware_verified":False}
    after.update(previous=before,diff=diff,repair={**verification,"edits":proposal.plan["edits"],
                    "connector":proposal.plan["connector"],"module":proposal.plan["module"]})
    return verification,after


def verify_bundle(bundle,approval,native=False):
    proof=_recover(bundle,approval)
    return check_copies(bundle,proof,native)[0]


def _publish(staged,dest):
    # Reserve the destination exclusively. The receipt is the completion marker.
    dest.mkdir(mode=0o700)
    for file in sorted(staged.iterdir(),key=lambda f:f.name=="receipt.json"):
        file.rename(dest/file.name)


def apply_copy(path,connector,context,approval,directory,native=False):
    proof=propose(path,connector,context)
    _authorize(proof,approval)
    _destination(directory,path.parent)
    with tempfile.TemporaryDirectory(dir=directory.parent,prefix=".boardguard-") as tmp:
        stage=Path(tmp)
        proof.original.write(stage/"backup")
        proof.candidate.write(stage/"candidate")
        (stage/"receipt.json").write_text(canonical(_record(proof))+"\n",encoding="utf-8")
        verification,report=check_copies(stage,_recover(stage,approval),native)
        (stage/"verification.json").write_text(canonical(verification)+"\n",encoding="utf-8")
        html=render([{"label":"改前","report":report["previous"]},
                     {"label":"修正副本","report":report}])
        (stage/"report.html").write_text(html,encoding="utf-8")
        require(snapshot(path)==proof.original,"生成副本期间原工程已改变")
        _publish(stage,directory)
    return verification


def restore_copy(bundle,approval,directory,native=False):
    """Recover even if the candidate was later edited. Never replace either tree."""
    proof=_recover(bundle,approval)
    _destination(directory,bundle)
    with tempfile.TemporaryDirectory(dir=directory.parent,prefix=".boardguard-") as tmp:
        stage=Path(tmp)/"restored"
        proof.original.write(stage)
        path=stage/proof.original.name
        formats=validate_sheet(stage/proof.original.relative) if native else None
        require(snapshot(path)==proof.original,"恢复副本与原始输入不相同")
        result=inspect(open_project(path),proof.plan["context"])
        require(result["input_id"]==proof.plan["diff"]["before"],"恢复后的审查与原版不同")
        _publish(stage,directory)
    return {"restored":True,"byte_identical":True,"input_id":result["input_id"],
            "review_status":result["status"],"format_validation":formats,"approval":approval}


def add_commands(commands):
    for cmd,title in (("plan-usb","预览 USB-C 单面互换的修正方案"),
                      ("apply-usb","按已确认的摘要生成修正副本"),
                      ("check-repair","从备份和候选工程重新核验"),
                      ("restore","将批准的备份原样重建到新目录")):
        parser=commands.add_parser(cmd,help=title)
        if cmd in ("plan-usb","apply-usb"):
            parser.add_argument("project",type=Path)
            parser.add_argument("--connector",required=True)
            parser.add_argument("--context",type=Path)
        else:
            parser.add_argument("bundle",type=Path)
        if cmd!="plan-usb":
            parser.add_argument("--approve",required=True,help="核对方案后提供原始确认摘要")
            parser.add_argument("--native",action="store_true",help="额外调用嘉立创格式校验器")
        if cmd in ("apply-usb","restore"):
            parser.add_argument("--out",type=Path,required=True,help="尚不存在的目录")
        parser.set_defaults(repair=True)


def run_command(args,read_json):
    if args.action=="check-repair":
        return verify_bundle(args.bundle,args.approve,args.native)
    if args.action=="restore":
        return restore_copy(args.bundle,args.approve,args.out,args.native)
    ctx=read_json(args.context) if args.context else {}
    if args.action=="plan-usb":
        return propose(args.project,args.connector,ctx).preview()
    return apply_copy(args.project,args.connector,ctx,args.approve,args.out,args.native)
