#!/bin/bash
# 把一份测试资料（含登录状态）复制成另一份，供并行的第二个实例使用：
#   clone-profile.sh default agent2   → 然后 PROFILE=agent2 PORT=9334 start.sh
# 只复制本skill资料根目录内的资料；目标已存在时拒绝，避免覆盖正在使用的资料。
set -euo pipefail
umask 077
FROM="${1:?用法: clone-profile.sh <源资料名> <新资料名>}"
TO="${2:?用法: clone-profile.sh <源资料名> <新资料名>}"
for name in "$FROM" "$TO"; do
  case "$name" in *[!a-zA-Z0-9_-]*|[-_]*) echo "资料名仅允许字母、数字、连字符或下划线：${name}" >&2; exit 2;; esac
done
ROOT="${CDP_TEST_BROWSER_HOME:-$HOME/.cdp-test-browser}"
SRC="$ROOT/profiles/$FROM"
DST="$ROOT/profiles/$TO"
[ -d "$SRC" ] || { echo "源资料目录不存在：${SRC}" >&2; exit 1; }
[ -e "$DST" ] && { echo "目标已存在：${DST}。需要重新复制时，请先确认没有浏览器使用它，再手动删除。" >&2; exit 1; }
if [ -L "$SRC/SingletonLock" ]; then
  echo "源浏览器可能正在运行，刚更新的登录状态未必已写入磁盘。若副本未登录，请正常关闭源浏览器后重新复制。" >&2
fi
rsync -a \
  --exclude 'Singleton*' --exclude 'DevToolsActivePort' --exclude 'Cache/' --exclude 'Code Cache/' --exclude 'GPUCache/' \
  --exclude 'DawnGraphiteCache/' --exclude 'DawnWebGPUCache/' --exclude 'GrShaderCache/' \
  --exclude 'ShaderCache/' --exclude 'component_crx_cache/' \
  "$SRC/" "$DST/"
echo "已复制：${SRC} → ${DST}"
