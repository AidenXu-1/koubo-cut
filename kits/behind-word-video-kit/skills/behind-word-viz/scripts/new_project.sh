#!/bin/zsh
# 保留旧建工程入口。仅建中性粗剪，用户确认后用 batch.py style 选简单或高级包装。
set -e
SK="${0:A:h}/.."
P="${1:?工程目录}"
KIT="${SK:A:h:h}"
python3 "$KIT/tools/style.py" init "$P"
# 两种包装和中性粗剪共用锁定的 pnpm 依赖，禁止从任意相邻工程复制。
if [[ -n "${CODEX_SANDBOX:-}" ]]; then
  [[ "${P:A:h}" == "$KIT/projects" ]] || { echo "沙箱内请使用工具包 projects 下的独立工程"; exit 1; }
  (cd "$KIT" && python3 tools/render_request.py install "projects/${P:A:t}")
else
  python3 "$KIT/tools/render_helper.py" --install-project "$P"
fi
echo "✅ 已建中性粗剪工程 $P，当前尚未选择包装。"
