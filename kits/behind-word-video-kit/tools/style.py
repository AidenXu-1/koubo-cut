#!/usr/bin/env python3
"""先搭中性粗剪工程，粗剪通过并选定包装之后才装入对应模板。"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from datetime import datetime

import gate

KIT = Path(__file__).resolve().parents[1]
NEUTRAL_ROOT = '''import React from "react";
import { Composition } from "remotion";

export const RemotionRoot: React.FC = () => (
  <>
  </>
);
'''
# 两个模板的依赖、配置和入口相同。共用已有依赖清单供渲染助手校验，不载入任何包装组件。
BASE = KIT / "skills/behind-word-viz/assets/template"
SHARED = (".gitignore", "package.json", "remotion.config.ts", "tsconfig.json")
PACKAGING = (*SHARED, "src", "_work", ".pack_assets", "eslint.config.mjs", "qa.mjs",
             "render_chunks.sh", "scripts_subset.sh", "_gate/review.md", "_gate/storyboard.md",
             "_gate/rounds", "_gate/receipts/package.md", "_gate/receipts/package.challenge.json",
             "_gate/user_confirmed_package.txt", "_gate/user_confirmed_export.txt",
             "_gate/style.json")


def init(project):
    project = Path(project)
    if project.is_symlink() or project.parent.is_symlink():
        raise SystemExit("粗剪工程须为真实目录")
    project.mkdir(parents=True, exist_ok=True)
    folder = project / "_gate"
    if (any(p != folder for p in project.iterdir()) or folder.is_symlink()
            or folder.exists() and any(p.name not in ("episode.json", "user_selected_clip.txt")
                                        or p.is_symlink() for p in folder.iterdir())):
        raise SystemExit("目标已有工程或其他文件，不覆盖。请使用新目录")
    folder.mkdir(exist_ok=True)
    (project / "src").mkdir()
    (project / "public").mkdir()
    for rel in (*SHARED, "src/index.ts"):
        shutil.copy2(BASE / rel, project / rel)
    (project / "src/Root.tsx").write_text(NEUTRAL_ROOT, encoding="utf-8")
    (folder / "neutral.json").write_text('{"version":1,"route":"remotion"}\n', encoding="utf-8")
    print(f"已建粗剪工程 {project}。接入素材，按手册通过 pnpm 共享仓准备依赖，粗剪通过后再选包装。")


def build_template(project, staging, name):
    pack = KIT / "skills" / (name + "-viz")
    assets = pack / "assets"
    shutil.copytree(assets / "template", staging, dirs_exist_ok=True)
    # 与接入粗剪时共用一处 Composition 定义，两个粗剪文件直接保留已确认的原件内容。
    root = staging / "src/Root.tsx"
    root.write_text(gate.preview_root(root.read_text(encoding="utf-8")), encoding="utf-8")
    for rel in ("src/edl_preview.ts", "src/EdlPreview.tsx"):
        shutil.copy2(project / rel, staging / rel)
    public = staging / "public"
    (public / "fonts").mkdir(exist_ok=True)
    shutil.copy2(assets / "fonts/Cherolina.otf", public / "fonts")
    shutil.copytree(assets / "sfx", public / "sfx", dirs_exist_ok=True)
    if name == gate.PIP_STYLE:
        (public / "img").mkdir(exist_ok=True)
        (staging / ".pack_assets").write_text(str(assets) + "\n", encoding="utf-8")
        font_cmd = ["zsh", staging / "scripts_subset.sh"]
    else:
        font_cmd = ["zsh", pack / "scripts/subset_font.sh", staging]
    subprocess.run(font_cmd, cwd=staging, check=True)


def publish(project, staging, stamps):
    # 预览视频和人声原位保留。切换风格时整套旧包装、手改和审片材料一并存档。
    public = project / "public"
    old_assets = {p.name for p in public.iterdir() if not p.name.startswith("cut_")}
    new_assets = {p.name for p in (staging / "public").iterdir()}
    paths = [*PACKAGING, *("public/" + p for p in sorted(old_assets | new_assets))]
    history = project / "_gate/style-history" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    history.mkdir(parents=True)
    archived, installed = [], []
    try:
        for rel in paths:
            target = project / rel
            if target.exists() or target.is_symlink():
                old = history / rel
                old.parent.mkdir(parents=True, exist_ok=True)
                target.rename(old)
                archived.append(rel)
            if (staging / rel).exists():
                (staging / rel).rename(target)
                installed.append(rel)
        # 保留粗剪所有已核验的字节，拒绝与正在重剪的版本交叉。
        _, after = gate.check_chain(gate.Gate(project, "package"))
        if after != stamps:
            raise SystemExit("粗剪发生变化，已撤销本次包装切换，请重新核对")
    except BaseException:
        for rel in reversed(installed):
            (project / rel).rename(staging / rel)
        for rel in reversed(archived):
            (history / rel).rename(project / rel)
        raise
    print(f"已保留此前工程内容：{history}")


def choose(project, name, reply):
    project = Path(project)
    if project.is_symlink() or not (project / "_gate/neutral.json").is_file():
        raise SystemExit("仅支持本轮新建的中性工程，旧工程维持原有选择")
    project = project.resolve()
    for rel in ("_gate", "_gate/neutral.json", "_gate/receipts", "_gate/style-history", "src", "public"):
        if (project / rel).is_symlink():
            raise SystemExit(f"拒绝通过符号链接更换包装：{rel}")
    if name not in gate.STYLES or gate.style_reply(project, reply) != name:
        raise SystemExit("请按本条在包装选择时的明确原话登记简单或高级口播包装")
    fd = os.open(project, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _, stamps = gate.check_chain(gate.Gate(project, "package"))
        if stamps is None:
            raise SystemExit("请先通过当前粗剪的 preview")
        if gate.project_style(project) == name:
            print("已按本次粗剪选过该风格，保留现有工程")
            return
        if any((project / "_gate" / (s + ".json")).exists() for s in ("package", "accept", "export")):
            raise SystemExit("该版本已有包装验收记录。请先用 batch.py revise --stage package 收存旧记录")
        preview = stamps["preview"]
        choice = {"style": name, "reply": reply.strip(), "preview_seal": preview["seal"],
                  "preview_passed_at": preview["passed_at"]}
        with tempfile.TemporaryDirectory(dir=project, prefix=".packaging-") as tmp:
            staging = Path(tmp)
            build_template(project, staging, name)
            (staging / "_gate").mkdir()
            (staging / gate.STYLE_FILE).write_text(json.dumps(choice, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            publish(project, staging, stamps)
    finally:
        os.close(fd)
    print("已选" + ("简单口播包装" if name == gate.BEHIND_STYLE else "高级口播包装") + "。下一步对当前工程运行 rc_finalize.py。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("init").add_argument("project", type=Path)
    select = actions.add_parser("choose")
    select.add_argument("project", type=Path)
    select.add_argument("style", choices=gate.STYLES)
    select.add_argument("--reply", required=True)
    args = parser.parse_args()
    if args.action == "init":
        init(args.project)
    else:
        choose(args.project, args.style, args.reply)


if __name__ == "__main__":
    main()
