#!/usr/bin/env bash
# 分片并行下载单个 tar（用 curl -r range），绕开单连接限速
# 用法: dl_parallel.sh <url> <out> <nparts>
set -u
URL="$1"
OUT="$2"
N="${3:-8}"

TOTAL=$(curl -sIL --max-time 60 "$URL" | tr -d '\r' | grep -i '^content-length:' | tail -1 | awk '{print $2}')
if [ -z "$TOTAL" ] || [ "$TOTAL" -le 0 ]; then
    echo "无法获取总大小, 退回单连接"
    exec curl -sSL --fail --retry 5 -C - -o "$OUT" "$URL"
fi

echo "total=$TOTAL parts=$N"
CHUNK=$(( (TOTAL + N - 1) / N ))
TMP="${OUT}.parts"
mkdir -p "$TMP"

for i in $(seq 0 $((N-1))); do
    S=$(( i * CHUNK ))
    E=$(( S + CHUNK - 1 ))
    [ "$E" -ge "$TOTAL" ] && E=$((TOTAL - 1))
    (
        for a in 1 2 3 4 5; do
            curl -sSL --fail --max-time 3600 -r "${S}-${E}" -o "$TMP/p$i" "$URL" && \
                [ "$(stat -c %s "$TMP/p$i" 2>/dev/null || echo 0)" -eq $((E - S + 1)) ] && break
            echo "part $i retry $a" >&2
            sleep $((a * 15))
        done
    ) &
done
wait

echo "合并分片..."
cat "$TMP"/p* > "$OUT"
GOT=$(stat -c %s "$OUT" 2>/dev/null || echo 0)
if [ "$GOT" -eq "$TOTAL" ]; then
    rm -rf "$TMP"
    echo "OK $OUT ($((GOT/1048576)) MB)"
else
    echo "大小不符: $GOT != $TOTAL" >&2
    exit 1
fi
