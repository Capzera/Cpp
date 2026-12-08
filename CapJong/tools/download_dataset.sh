#!/usr/bin/env bash
# 下载雀魂牌谱数据集（HF mirror），带退避重试 + 大小校验 + manifest
set -u

BASE="https://hf-mirror.com/datasets/nikketryhard/tenhou-houou-mjai/resolve/main"
DEST="${1:-/data/mjai}"
MANIFEST="$DEST/manifest.json"
LOG="$DEST/download.log"

mkdir -p "$DEST"

log() { echo "[$(date '+%F %T')] $*" | tee -a "$LOG"; }

# 目标：优先近年的玉/王座（牌谱质量与"高段位"更相关）
FILES="
majsoul-jade-2024.tar
majsoul-jade-2025.tar
majsoul-jade-2026.tar
majsoul-throne-2024.tar
majsoul-throne-2025.tar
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

fetch_head_size() {
    # 拿 Content-Length（部分响应下为 0）
    local url="$1"
    curl -sIL --max-time 60 "$url" 2>/dev/null \
      | tr -d '\r' | awk 'BEGIN{IGNORECASE=1} /^content-length:/ {v=$2} END{if(v+0>0) print v}'
}

for f in $FILES; do
    url="$BASE/$f"
    out="$DEST/$f"

    if [ -f "$out" ]; then
        # 已存在则校验大小
        have=$(stat -c %s "$out" 2>/dev/null || echo 0)
        want=$(fetch_head_size "$url")
        if [ "$want" -gt 0 ] && [ "$have" -eq "$want" ]; then
            log "SKIP  $f  (已完整, $((have/1048576)) MB)"
            continue
        fi
        if [ "$want" -gt 0 ] && [ "$have" -ne "$want" ]; then
            log "RESUME $f  (本地 $have != 远端 $want, 重新下载)"
            rm -f "$out"
        else
            log "SKIP  $f  (已存在, 大小未知但先信任)"
            continue
        fi
    fi

    ok=0
    for attempt in 1 2 3 4 5 6; do
        log "GET   $f  (尝试 $attempt/6)"
        # -C - 断点续传；--speed-limit/--speed-time 掉速过早就重试
        if curl -sSL --fail --retry 3 --retry-delay 10 \
                -C - --speed-limit 100000 --speed-time 60 \
                --max-time 7200 -o "$out" "$url"; then
            have=$(stat -c %s "$out" 2>/dev/null || echo 0)
            want=$(fetch_head_size "$url")
            if [ "$want" -le 0 ] || [ "$have" -eq "$want" ]; then
                log "OK    $f  ($((have/1048576)) MB)"
                ok=1
                break
            fi
            log "WARN  $f 大小不符: 本地 $have / 远端 $want, 重试"
        else
            log "FAIL  $f 下载出错"
        fi
        sleep $((attempt * 30))
    done

    if [ "$ok" -eq 1 ]; then
        have=$(stat -c %s "$out" 2>/dev/null || echo 0)
        echo "{\"file\":\"$f\",\"bytes\":$have}" >> "$MANIFEST"
    else
        log "GIVEUP $f"
    fi
done

log "=== 全部完成 ==="
ls -la "$DEST"
