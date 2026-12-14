#!/usr/bin/env python3
"""Patch an exact native title, relation label or node image on a new draft copy."""

import argparse
import copy
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

from jy_visual import (
    DRAFT_ROOTS, exact_directory, is_encrypted, main_info, read_draft, register, sha, snapshot, spec_path,
    write_draft,
)
from jy import encrypt_text, material_index
from jy_pack import nid
from PIL import Image, ImageOps, PngImagePlugin

VISUAL = ".koubo-visual.json"
PATCH = ".koubo-patch.json"
NODE = re.compile(r"^Resources/(?:koubo_visual|koubo_patch)(?:/[^/]+)*/[^/]+-node-[a-zA-Z0-9_-]+\.png$")


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def node_resource(source, material):
    path = material.get("path", "")
    if path.startswith("##_draftpath_placeholder_") and "_##/" in path:
        relative = path.split("_##/", 1)[-1]
    elif Path(path).is_absolute() and Path(path).resolve().is_relative_to(source):
        relative = Path(path).resolve().relative_to(source).as_posix()
    else:
        return None
    if NODE.fullmatch(relative) and (source / relative).resolve().is_relative_to(source):
        return relative
    return None


def candidates(source, draft):
    index = material_index(draft)
    original = {}
    for track in draft["tracks"]:
        for segment in track["segments"]:
            key = segment["id"]
            if key in original:
                raise ValueError(f"片段 ID 重复，无法安全更新：{key}")
            kind, item = index.get(segment["material_id"], (None, {}))
            eligible = ((kind == "texts" and track["type"] == "text" and item.get("type") == "text") or
                        (kind == "videos" and track["type"] == "video" and item.get("type") == "photo" and
                         node_resource(source, item)))
            original[key] = (track, segment, kind, item, eligible)
    return {key: ref for key, ref in original.items() if ref[4]}


def label_value(material):
    return json.loads(material["content"])["text"]


def patched_label(material, old, new):
    if not isinstance(new, str) or not new.strip():
        raise ValueError("原生标签的新文字不能为空")
    if label_value(material) != old:
        raise ValueError("旧文字与当前片段不一致。请先重新读取真实的最新版")
    edited = copy.deepcopy(material)
    for field in ("content", "base_content"):
        if not edited.get(field):
            continue
        content = json.loads(edited[field])
        if content.get("text") != old or len(content.get("styles", [])) != 1:
            raise ValueError("标签有独立分段样式或不同的底稿文字，请在剪映手改以保留样式")
        content["text"] = new
        content["styles"][0]["range"] = [0, len(new.encode("utf-16-le")) // 2]
        edited[field] = dump(content)
    if edited.get("recognize_text") == old:
        edited["recognize_text"] = new
    edited["id"] = nid()
    return edited


def patched_image(source, material, old, replacement, pending, output):
    if material["path"] != old:
        raise ValueError("旧图片路径与当前片段不一致。请先重新读取真实的最新版")
    before = source / node_resource(source, material)
    with Image.open(before) as file:
        photo_rect = file.info.get("koubo_photo_rect")
        original = file.convert("RGBA")
    bbox = original.getchannel("A").getbbox()
    if not bbox or bbox == (0, 0, original.width, original.height):
        raise ValueError("节点图片没有可识别的独立可见区，不能安全保持它的位置")
    left, top, right, bottom = bbox
    if photo_rect:
        left, top, right, bottom = map(int, photo_rect.split(","))
        if not (0 <= left < right <= original.width and 0 <= top < bottom <= original.height):
            raise ValueError("节点照片区域不能覆盖到独立画框外")
    else:
        pad = max(2, round(min(right - left, bottom - top) * 0.045))
        left, top, right, bottom = left + pad, top + pad, right - pad, bottom - pad
    dims = right - left, bottom - top
    if min(dims) < 16:
        raise ValueError("节点图原边界太小")
    with Image.open(replacement) as file:
        inset = ImageOps.fit(file.convert("RGBA"), dims, Image.Resampling.LANCZOS)
    original.paste((244, 239, 227, 255), (left, top, right, bottom))
    original.alpha_composite(inset, (left, top))
    edited = copy.deepcopy(material)
    edited["id"] = nid()
    name = f"{edited['id'].lower()}-node-image.png"
    pnginfo = PngImagePlugin.PngInfo()
    if photo_rect:
        pnginfo.add_text("koubo_photo_rect", photo_rect)
    original.save(pending / name, pnginfo=pnginfo)
    edited["path"] = str(output / "Resources/koubo_patch" / pending.name / name)
    return edited


def list_items(source):
    _, draft = main_info(source)
    entries = []
    for key, (track, segment, kind, item, _) in candidates(source, draft).items():
        row = {"segment_id": key, "track": track.get("name", ""), "time": segment["target_timerange"].get("start", 0) / 1_000_000}
        if kind == "texts":
            row["old_text"] = label_value(item)
        else:
            row["old_path"] = item["path"]
        entries.append(row)
    print(json.dumps(entries, ensure_ascii=False, indent=2))


def build(spec, spec_dir, should_register=False):
    source = exact_directory(spec["source"], "source")
    output = exact_directory(spec["output"], "output")
    if source == output or source in output.parents or output.exists() or not output.parent.is_dir():
        raise ValueError("输出必须是不存在的独立目录，且不能位于原草稿内部")
    if should_register and output.parent not in (p.resolve() for p in DRAFT_ROOTS):
        raise ValueError("只有登记到剪映或 CapCut 的草稿根目录才可使用 --register")
    source_hashes = snapshot(source)
    source_file, info = main_info(source)
    visual_bytes = (source / VISUAL).read_bytes()
    manifest = json.loads(visual_bytes)
    if manifest.get("schema") != 1 or manifest.get("style") not in ("behind-word", "pip-board"):
        raise ValueError("这份草稿的原生包装血缘无法识别")
    changes = spec.get("changes", [])
    if not changes or len({row["segment_id"] for row in changes}) != len(changes):
        raise ValueError("本次至少要改一个片段，同一个片段不可重复提交")
    result = copy.deepcopy(info)
    records = []
    with tempfile.TemporaryDirectory(prefix=".koubo-patch-", dir=output.parent) as temp:
        staging = Path(temp)
        pending = staging / nid().lower()
        pending.mkdir()
        by_id = candidates(source, result)
        for row in changes:
            key = row["segment_id"]
            if key not in by_id:
                raise ValueError(f"当前版本没有可修改的标签或节点图片片段：{key}")
            track, segment, kind, old_material, _ = by_id[key]
            expected_fields = {"segment_id", "old_text", "text"} if kind == "texts" else {"segment_id", "old_path", "image"}
            if set(row) != expected_fields:
                raise ValueError(f"片段 {key} 的字段应为：{', '.join(sorted(expected_fields))}")
            if kind == "texts":
                new = patched_label(old_material, row["old_text"], row["text"])
                change = {"old_text": row["old_text"], "text": row["text"]}
            else:
                new = patched_image(source, old_material, row["old_path"], spec_path(row["image"], spec_dir), pending, output)
                change = {"old_path": row["old_path"], "path": new["path"]}
            segment["material_id"] = new["id"]
            result["materials"][kind].append(new)
            records.append({"segment_id": key, "track_id": track["id"], "old_material_id": old_material["id"],
                            "new_material_id": new["id"], **change})
        if snapshot(source) != source_hashes or (source / VISUAL).read_bytes() != visual_bytes:
            raise ValueError("原草稿在修改期间被保存，请从最新版重做")
        draft_staging = staging / "drafts"
        draft_staging.mkdir()
        # 更新随副本一起复制的包装文件地址，避免新草稿继续依赖旧稿。外部原片与用户手调素材保持原引用。
        for kind in ("videos","audios"):
            for mat in result["materials"].get(kind, []):
                raw = mat.get("path", "")
                relative = raw.split("_##/",1)[-1] if raw.startswith("##_draftpath_placeholder_") else ""
                if raw and Path(raw).is_absolute() and Path(raw).is_relative_to(source):
                    relative = Path(raw).relative_to(source).as_posix()
                if relative.startswith(("Resources/koubo_visual/","Resources/koubo_patch/")) and ".." not in Path(relative).parts:
                    if not (source/relative).is_file():
                        raise ValueError(f"未找到旧版包装文件 {relative}")
                    mat["path"] = str(output/relative)
        dst, draft_id, meta = write_draft(source, result, output.name, source_file.read_text(), root=draft_staging)
        if any(pending.iterdir()):
            dest = dst / "Resources/koubo_patch"
            dest.mkdir(parents=True, exist_ok=True)
            pending.rename(dest / pending.name)
        meta.update(draft_fold_path=str(output), draft_root_path=str(output.parent), draft_json_file=str(output / "draft_info.json"))
        mf = dst / "draft_meta_info.json"
        mf.write_text(encrypt_text(dump(meta)) if is_encrypted(mf) else dump(meta), encoding="utf-8")
        actual = read_draft(dst / "draft_info.json")
        if actual != result or (dst / VISUAL).read_bytes() != visual_bytes:
            raise ValueError("副本回读与预计的小范围更新不一致")
        report = {"schema": 1, "source": str(source), "output": str(output), "source_sha256": source_hashes["draft_info.json"],
                  "source_files": source_hashes, "draft_sha256": sha(dst / "draft_info.json"),
                  "visual_sha256": hashlib.sha256(visual_bytes).hexdigest(), "changes": records, "gui_verified": False}
        if (dst / PATCH).is_file():
            previous = sha(dst / PATCH)
            history = dst / ".koubo-patch-history"
            history.mkdir(exist_ok=True)
            (dst / PATCH).rename(history / f"{previous}.json")
        (dst / PATCH).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if output.exists() or snapshot(source) != source_hashes or (source / VISUAL).read_bytes() != visual_bytes:
            raise ValueError("新稿路径被占用，或原草稿又被保存，停止写入")
        dst.rename(output)
    if should_register:
        register(output.parent, [(source.name, output, draft_id, meta)])
    print(f"已另存 {output}，只修改所列 {len(records)} 个片段。请在剪映打开复验当前版。")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", nargs="?", type=Path)
    parser.add_argument("--list", type=Path, metavar="草稿目录")
    parser.add_argument("--register", action="store_true")
    args = parser.parse_args()
    if (args.spec is None) == (args.list is None) or (args.list and args.register):
        parser.error("用修改方案文件，或单独用 --list 草稿目录")
    try:
        if args.list:
            list_items(exact_directory(args.list, "草稿"))
        else:
            build(json.loads(args.spec.read_text(encoding="utf-8")), args.spec.resolve().parent, args.register)
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(1, f"剪映小范围修改未完成：{error}\n")


if __name__ == "__main__":
    main()
