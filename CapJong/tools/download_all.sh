#!/usr/bin/env bash
# 完整下载雀魂牌谱数据集：每个文件用分片并行 + 校验 + 断点续跑
set -u

BASE="https://hf-mirror.com/datasets/nikketryhard/tenhou-houou-mjai/resolve/main"
DEST="${1:-/data/mjai}"
PARTS="${2:-6}"
LOG="$DEST/download.log"
mkdir -p "$DEST"

log() { echo "[$(date '+%F %T')] $*" | tee -a "$LOG"; }

FILES="
majsoul-jade-2024.tar
majsoul-throne-2024.tar
majsoul-jade-2025.tar
majsoul-throne-2025.tar
majsoul-jade-2026.tar
majsoul-throne-2026.tar
majsoul-jade-2023.tar
majsoul-throne-2023.tar
majsoul-jade-2022.tar
majsoul-throne-2022.tar
majsoul-jade-2021.tar
majsoul-throne-2021.tar
majsoul-jade-2020.tar
majsoul-throne-2020.tar
majsoul-jade-2019.tar
majsoul-throne-2019.tar
"

total_size() {
    curl -sIL --max-time 60 "$BASE/$1" | tr -d '\r' \
      | grep -i '^content-length:' | tail -1 | awk '{print $2}'
}

for f in $FILES; do
    url="$BASE/$f"
    out="$DEST/$f"
    want=$(total_size "$f")
    if [ -z "$want" ] || [ "$want" -le 0 ]; then
        log "SKIP  $f (拿不到大小)"
        continue
    fi

    if [ -f "$out" ]; then
        have=$(stat -c %s "$out")
        if [ "$have" -eq "$want" ]; then
            log "SKIP  $f (已完整 $((want/1048576)) MB)"
            continue
        fi
        rm -f "$out"
    fi

    log "GET   $f  ($((want/1048576)) MB, $PARTS 分片)"
    if bash "$(dirname "${BASH_SOURCE[0]}")/dl_parallel.sh" "$url" "$out" "$PARTS" >> "$LOG" 2>&1; then
        log "OK    $f"
        echo "{\"file\":\"$f\",\"bytes\":$want}" >> "$DEST/manifest.json"
    else
        log "FAIL  $f"
    fi
    rm -rf "$out.parts"
done

log "=== 全部完成 ==="
ls -la "$DEST"/*.tar 2>/dev/null
du -sh "$DEST"
