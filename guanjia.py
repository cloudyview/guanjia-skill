#!/usr/bin/env python3
"""管家（Guanjia）：跨 AI Harness 共享的个人总入口。路由表 + 选择台账 + 习惯档案。

零第三方依赖，仅需 Python 3.8+。

常用命令：
  init [--owner 名字]        初始化个人 routes.json（已有则不覆盖，加 --force 重置）
  brief                     会话开场读取：守则要点 + 紧凑路由表
  show                      完整展示路由表（已固定 / 还在问 / 使用与纠正统计）
  log <id> yes|no|used      记录用户答应/拒绝了一次提议；「直接做」用了一次记 used
  correct <id> --quote "..." 记录一次纠正（用错/漏用/做法不对）
  review                    列出所有该升级、该排查、该固定或该撤掉的路由
  fix <id> --quote "..."     用户亲口同意后固定为「直接做」
  unfix <id> --quote "..."   退回「先问」
  add --id --say --use ...  新增一行路由（默认「先问」）
  form <id> <级> --quote     变更路由落脚层级（记忆 / 规矩 / skill / 程序）
  retire <id> --quote "..."  撤掉不再需要的路由（保留在 retired 备查）
  habit "一句话" --by <谁>   记一条跨 Harness 共享的新习惯
  habits                    重新汇总生成 习惯档案.md
"""

import argparse
import datetime
import glob
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("GUANJIA_DATA_DIR", HERE)
ROUTES = os.path.join(DATA_DIR, "routes.json")
EXAMPLE_ROUTES = os.path.join(HERE, "routes.example.json")
LEDGER = os.path.join(DATA_DIR, "ledger.jsonl")
HABITS_NEW = os.path.join(DATA_DIR, "习惯新增.md")
HABITS_DOC = os.path.join(DATA_DIR, "习惯档案.md")
CLAUDE_MEMORY_GLOB = os.path.expanduser("~/.claude/projects/*/memory/MEMORY.md")

STABLE = 3       # 连续答应几次提议固定为「直接做」
CORRECTED = 2    # 同一层级被纠正几次提议升一级
REFUSED = 2      # 连续拒绝几次提议撤掉
STALE_DAYS = 30  # 多少天没用过提议撤掉

# 一行路由实际落在哪一级，越往后越不依赖模型临场记忆。
FORMS = ["记忆", "规矩", "skill", "程序"]
FORM_NOTE = {
    "记忆": "某一家的记忆里一行提醒，想起来才照做",
    "规矩": "开场指令文件里的一段话，每次都载入",
    "skill": "一份独立做法说明（SKILL.md），用到才读",
    "程序": "流程脚本或钩子，确定性执行不靠模型记得",
    "管家": "管家自身能力",
}


def today():
    return datetime.date.today().isoformat()


def ensure_initialized():
    if not os.path.exists(ROUTES):
        sys.exit(
            f"尚未找到路由表：{ROUTES}\n"
            f"请先执行初始化：python3 {HERE}/guanjia.py init --owner \"你的名字\""
        )


def load():
    ensure_initialized()
    with open(ROUTES, encoding="utf-8") as f:
        return json.load(f)


def owner_name(data):
    return os.environ.get("GUANJIA_OWNER") or data.get("owner") or "主人"


def save(data):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = ROUTES + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, ROUTES)


def ledger_rows():
    if not os.path.exists(LEDGER):
        return []
    with open(LEDGER, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def append_ledger(row):
    os.makedirs(DATA_DIR, exist_ok=True)
    row = {"date": today(), **row}
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def streak(rid, rows=None, answer="yes"):
    """最近连续答应（或连续拒绝）的次数；遇到别的回答、纠正、退回就断。used 不算数也不打断。"""
    n = 0
    for r in reversed(rows if rows is not None else ledger_rows()):
        if r.get("id") != rid or r.get("answer") == "used":
            continue
        if r.get("answer") == answer:
            n += 1
        else:
            break
    return n


def corrections(rid, rows):
    """这一行在当前层级上被纠正了几次；换过级（form）就从头数。"""
    n = 0
    for r in reversed(rows):
        if r.get("id") != rid:
            continue
        if r.get("answer") == "form":
            break
        if r.get("answer") == "corrected":
            n += 1
    return n


def idle_days(r, rows):
    """多少天没动静：台账里这一行最后一笔的日期，没有就从加入那天算。"""
    last = r.get("added", "")
    for x in rows:
        if x.get("id") == r["id"] and x.get("date", "") > last:
            last = x["date"]
    if not last:
        return 0
    return (datetime.date.today() - datetime.date.fromisoformat(last)).days


def flags(r, rows):
    """检查这一行有没有需要用户拍板的事。只提名，升和撤永远由用户定。"""
    out = []
    form = r.get("form", "")
    c = corrections(r["id"], rows)
    if c >= CORRECTED:
        if form in FORMS[:-1]:
            out.append(f"被纠正 {c} 次，该问要不要从{form}升到{FORMS[FORMS.index(form) + 1]}")
        else:
            out.append(f"被纠正 {c} 次，该查这一行为什么没照做")
    if r["level"] == "ask":
        n = streak(r["id"], rows)
        if n >= STABLE:
            out.append(f"已连续答应 {n} 次，该提议固定")
        k = streak(r["id"], rows, "no")
        if k >= REFUSED:
            out.append(f"已连续拒绝 {k} 次，该问要不要撤")
    d = idle_days(r, rows)
    if d >= STALE_DAYS and form != "管家":
        out.append(f"{d} 天没用过，该问要不要撤")
    return out


def find(data, rid):
    for r in data["routes"]:
        if r["id"] == rid:
            return r
    sys.exit(f"没有这一行：{rid}。先跑 show 看有哪些。")


def status(r, rows):
    base = "直接做" if r["level"] == "fixed" else "先问"
    f = flags(r, rows)
    if f:
        return f"{base}（{'；'.join(f)}）"
    n = streak(r["id"], rows) if r["level"] == "ask" else 0
    return f"{base}（{n}/{STABLE}）" if n else base


def cmd_init(a):
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.exists(ROUTES) and not a.force:
        print(f"路由表已存在：{ROUTES}（如需重置请加 --force）")
        return
    if os.path.exists(EXAMPLE_ROUTES):
        with open(EXAMPLE_ROUTES, encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {"owner": a.owner or "主人", "routes": [], "retired": []}
    if a.owner:
        data["owner"] = a.owner
    for r in data.get("routes", []):
        r["added"] = today()
    save(data)
    print(f"已初始化管家路由表：{ROUTES}（所有者：{data.get('owner', '主人')}，示例路由 {len(data.get('routes', []))} 条）")


def cmd_brief(_):
    data = load()
    rows = ledger_rows()
    owner = owner_name(data)
    script = os.path.join(HERE, "guanjia.py")
    print("# 管家开场简报")
    print(f"你现在是 {owner} 的管家。用户每说一句话，先对一遍下面的路由表：")
    print(f"- 「直接做」的行：对上了就直接启用，开口前用一句话说明在用什么。用完记一笔：python3 {script} log <id> used")
    print(f"- 「先问」的行：对上了先问一句「要不要用 XX？」，答了记一笔：python3 {script} log <id> yes|no")
    print("- 标了「该提议固定」的行：改问「以后这类事我直接用 XX，可以吗？」。同意跑 fix，不同意跑 log <id> no。")
    print("- 「在哪」不是当前目录的行：提示用户去对应目录开会话，不跨目录硬做。")
    print("- 用户纠正你（用错/漏用/做法不对）：马上记 correct <id> --quote \"用户原话\"。纠正比答应要紧。")
    print("- 标了「该问要不要升」「该问要不要撤」的行：等手头事说完问一句，用户拍板后再跑 form 或 retire。")
    print("- 「靠什么」四级：记忆 → 规矩 → skill → 程序。落在记忆和规矩的行最容易漏，对表时多看一眼。")
    print("- 表里没有但有现成东西可用：照样问一句；答应并用了就用 add 加一行。")
    print(f"- 显式呼叫「管家」时，照 {HERE}/SKILL.md 的「显式呼叫管家」一节响应。")
    if os.path.exists(HABITS_DOC):
        print(f"- 习惯档案在 {HABITS_DOC}，动手前先看和当前任务相关的几条。")
    print()
    print("| id | 用户说 | 用什么 | 在哪 | 靠什么 | 现在 |")
    print("|---|---|---|---|---|---|")
    for r in data["routes"]:
        print(
            f"| {r['id']} | {r['say']} | {r['use']} | {r.get('where', '任何目录')} "
            f"| {r.get('form', '未标')} | {status(r, rows)} |"
        )


def cmd_show(_):
    data = load()
    rows = ledger_rows()
    for title, level in (("已固定：直接做", "fixed"), ("还在问", "ask")):
        items = [r for r in data["routes"] if r["level"] == level]
        print(f"\n## {title}（{len(items)} 行）\n")
        print("| 你说 | 我用 | 在哪 | 靠什么 | 现在 | 用过 | 被纠正 | 依据 |")
        print("|---|---|---|---|---|---|---|---|")
        for r in items:
            used = sum(
                1 for x in rows if x.get("id") == r["id"] and x.get("answer") in ("yes", "used")
            )
            print(
                f"| {r['say']} | {r['use']} | {r.get('where', '任何目录')} | {r.get('form', '未标')} "
                f"| {status(r, rows)} | {used} | {corrections(r['id'], rows)} | {r.get('basis', '')} |"
            )
    print("\n靠什么：" + "；".join(f"{k}＝{v}" for k, v in FORM_NOTE.items()) + "。越往后越可靠。")


def cmd_review(_):
    data = load()
    rows = ledger_rows()
    hit = [(r, flags(r, rows)) for r in data["routes"]]
    hit = [(r, f) for r, f in hit if f]
    if not hit:
        print("现在没有该升、该固定或该撤的行。")
        return
    print("下面这些需要你拍板，升、固定和撤都由你定：\n")
    print("| id | 你说 | 靠什么 | 建议事项 |")
    print("|---|---|---|---|")
    for r, f in hit:
        print(f"| {r['id']} | {r['say']} | {r.get('form', '未标')} | {'；'.join(f)} |")


def cmd_correct(a):
    data = load()
    r = find(data, a.id)
    append_ledger({"id": a.id, "answer": "corrected", "note": a.quote, "by": a.by or ""})
    c = corrections(a.id, ledger_rows())
    form = r.get("form", "")
    if c >= CORRECTED and form in FORMS[:-1]:
        print(
            f"记下了。{a.id} 已被纠正 {c} 次，现在靠{form}：等手头事说完，"
            f"问用户要不要升到{FORMS[FORMS.index(form) + 1]}。"
        )
    elif c >= CORRECTED:
        print(f"记下了。{a.id} 已被纠正 {c} 次，它已经是{form or '未标'}：该查为什么没照做。")
    else:
        print(f"记下了。{a.id} 被纠正 {c}/{CORRECTED} 次。连续答应次数从头数。")


def cmd_form(a):
    data = load()
    r = find(data, a.id)
    old = r.get("form", "未标")
    r["form"] = a.form
    save(data)
    append_ledger({"id": a.id, "answer": "form", "note": f"{old}→{a.form}：{a.quote}", "by": a.by or ""})
    print(
        f"{a.id} 现在靠{a.form}（原来是{old}）。纠正次数从头数。"
        "记得删掉旧层级里重复的提醒，避免开场文件只增不减。"
    )


def cmd_retire(a):
    data = load()
    r = find(data, a.id)
    data["routes"].remove(r)
    data.setdefault("retired", []).append({**r, "retired": today(), "retired_quote": a.quote})
    save(data)
    append_ledger({"id": a.id, "answer": "retired", "note": a.quote, "by": a.by or ""})
    print(f"{a.id} 已撤掉，归档在 routes.json 的 retired 列表里备查。")


def cmd_log(a):
    data = load()
    r = find(data, a.id)
    append_ledger({"id": a.id, "answer": a.answer, "note": a.note or "", "by": a.by or ""})
    n = streak(a.id)
    k = streak(a.id, answer="no")
    if a.answer == "used":
        print(f"记下了。{a.id} 用了一次。")
    elif r["level"] == "fixed":
        print(f"记下了。{a.id} 本来就是直接做。")
    elif k >= REFUSED:
        print(f"记下了。{a.id} 已连续拒绝 {k} 次：等手头事说完，问用户这一行要不要撤。")
    elif a.answer == "no":
        print(f"记下了。{a.id} 这次不要，连续答应次数从头数。")
    elif n >= STABLE:
        print(f"记下了。{a.id} 已连续答应 {n} 次：下次改问「以后这类事直接用 {r['use']}，可以吗？」")
    else:
        print(f"记下了。{a.id} 连续答应 {n}/{STABLE} 次，继续先问。")


def cmd_fix(a):
    data = load()
    r = find(data, a.id)
    owner = owner_name(data)
    r["level"] = "fixed"
    r["basis"] = f"{owner} {today()}：「{a.quote}」"
    save(data)
    append_ledger({"id": a.id, "answer": "fixed", "note": a.quote, "by": a.by or ""})
    print(f"{a.id} 已固定：以后直接用 {r['use']}。")


def cmd_unfix(a):
    data = load()
    r = find(data, a.id)
    owner = owner_name(data)
    r["level"] = "ask"
    r["basis"] = f"{owner} {today()} 退回先问：「{a.quote}」"
    save(data)
    append_ledger({"id": a.id, "answer": "unfixed", "note": a.quote, "by": a.by or ""})
    print(f"{a.id} 已退回先问，连续次数从头数。")


def cmd_add(a):
    data = load()
    if any(r["id"] == a.id for r in data["routes"]):
        sys.exit(f"已经有 {a.id} 这一行了。")
    data["routes"].append({
        "id": a.id,
        "say": a.say,
        "use": a.use,
        "where": a.where or "任何目录",
        "level": "fixed" if a.fixed else "ask",
        "form": a.form or "未标",
        "added": today(),
        "basis": a.basis or f"{today()} 新加",
    })
    save(data)
    print(f"加了一行 {a.id}（{'直接做' if a.fixed else '先问'}）。")


def cmd_habit(a):
    os.makedirs(DATA_DIR, exist_ok=True)
    new = not os.path.exists(HABITS_NEW)
    with open(HABITS_NEW, "a", encoding="utf-8") as f:
        if new:
            f.write("# 习惯新增\n\n各家 Harness 记下的新习惯，一行一条。由 guanjia.py habit 追加。\n\n")
        f.write(f"- {today()}（{a.by or '未注明'}）{a.text}\n")
    cmd_habits(a)


def cmd_habits(_):
    owner = "个人"
    if os.path.exists(ROUTES):
        with open(ROUTES, encoding="utf-8") as f:
            owner = owner_name(json.load(f))
    out = [
        f"# {owner}的习惯档案",
        "",
        "生成页，不要手改。重新生成：`python3 guanjia.py habits`。",
        "每条来源目录下可保留详细说明（为什么、怎么用）。",
        "",
    ]
    if os.path.exists(HABITS_NEW):
        with open(HABITS_NEW, encoding="utf-8") as f:
            lines = [x.rstrip() for x in f if x.startswith("- ")]
        if lines:
            out += ["## 各家 Harness 新记的", ""] + lines + [""]
    if os.environ.get("GUANJIA_SCAN_CLAUDE_MEMORY", "1") != "0":
        for path in sorted(glob.glob(CLAUDE_MEMORY_GLOB)):
            with open(path, encoding="utf-8") as f:
                lines = [x.rstrip() for x in f if x.startswith("- ")]
            if not lines:
                continue
            d = os.path.dirname(path)
            proj = os.path.basename(os.path.dirname(d)).lstrip("-") or "全局"
            out += [f"## 在 {proj} 定的（{len(lines)} 条）", "", f"来源目录：`{d}/`", ""] + lines + [""]
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(HABITS_DOC, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"习惯档案已更新：{HABITS_DOC}")


def main():
    p = argparse.ArgumentParser(description="管家（Guanjia）：跨 Harness 个人总入口 CLI")
    s = p.add_subparsers(dest="cmd", required=True)

    x = s.add_parser("init", help="初始化个人 routes.json")
    x.add_argument("--owner", help="你的称呼，如 Dai Jun")
    x.add_argument("--force", action="store_true", help="覆盖已有 routes.json")
    x.set_defaults(fn=cmd_init)

    s.add_parser("brief", help="会话开场简报").set_defaults(fn=cmd_brief)
    s.add_parser("show", help="完整展示路由表与统计").set_defaults(fn=cmd_show)

    x = s.add_parser("log", help="记录一次提议结果或使用次数")
    x.add_argument("id")
    x.add_argument("answer", choices=["yes", "no", "used"])
    x.add_argument("--note")
    x.add_argument("--by")
    x.set_defaults(fn=cmd_log)

    s.add_parser("review", help="列出该升、该固定或该撤的路由").set_defaults(fn=cmd_review)

    x = s.add_parser("form", help="变更路由落脚层级")
    x.add_argument("id")
    x.add_argument("form", choices=FORMS)
    x.add_argument("--quote", required=True)
    x.add_argument("--by")
    x.set_defaults(fn=cmd_form)

    for name, fn in (
        ("fix", cmd_fix),
        ("unfix", cmd_unfix),
        ("correct", cmd_correct),
        ("retire", cmd_retire),
    ):
        x = s.add_parser(name)
        x.add_argument("id")
        x.add_argument("--quote", required=True)
        x.add_argument("--by")
        x.set_defaults(fn=fn)

    x = s.add_parser("add", help="添加一条新路由")
    for k in ("--id", "--say", "--use"):
        x.add_argument(k, required=True)
    x.add_argument("--where")
    x.add_argument("--basis")
    x.add_argument("--fixed", action="store_true")
    x.add_argument("--form", choices=FORMS)
    x.set_defaults(fn=cmd_add)

    x = s.add_parser("habit", help="记录一条跨 Harness 共享习惯")
    x.add_argument("text")
    x.add_argument("--by")
    x.set_defaults(fn=cmd_habit)

    s.add_parser("habits", help="重新生成习惯档案").set_defaults(fn=cmd_habits)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
