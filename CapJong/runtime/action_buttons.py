"""Fixed action-button layouts and optional legacy Windows OCR helpers.

The browser overlay projects legal actions onto normalized canvas coordinates;
these helpers never click buttons or download recognition models.
"""
from __future__ import annotations

import base64
import json
import os
import queue
import subprocess
import threading


ALIASES = {
    'chi': {'吃', 'チー', 'chi'},
    'pon': {'碰', 'ポン', 'pon'},
    'kan': {'杠', '槓', 'カン', 'kan'},
    'pass': {'过', '過', '跳过', '跳過', 'pass', 'skip'},
    'riichi': {'立直', 'リーチ', 'riichi'},
    'ron': {'荣和', '榮和', '荣', '榮', 'ロン', 'ron'},
    'tsumo': {'自摸', 'ツモ', 'tsumo'},
    'ryukyoku': {'流局', '九种九牌', '九種九牌', '九種九牌流局', '九种九牌流局', '九種九牌で流局'},
}


def normalize_action(action: str | None) -> str:
    action = str(action or '').strip().lower()
    action = {'reach': 'riichi', 'hora': 'win', 'daiminkan': 'kan',
              'ankan': 'kan', 'kakan': 'kan'}.get(action, action)
    return action if action in {*ALIASES, 'win'} else ''


def label_action(text: str) -> str | None:
    """Exact labels only: e.g. 自动跳过 must never be accepted as 跳过."""
    text = ''.join(str(text).split()).lower()
    return next((key for key, labels in ALIASES.items() if text in labels), None)


def recognized_boxes(words: list[dict], image_size: tuple[int, int],
                     backend: tuple[int, int], roi: tuple[float, float, float, float]):
    """Map actual screenshot pixel boxes to backend coordinates (independent X/Y)."""
    iw, ih = image_size
    bw, bh = backend
    if min(iw, ih, bw, bh) <= 0:
        return []
    left, top, width, height = roi
    # Windows Chinese OCR returns individual characters. Join spatially adjacent
    # pairs only; never join across the substantial gap between real buttons.
    words = [word for word in words
             if not any(token in str(word.get('context', ''))
                        for token in ('自动', '自動', 'AUTO', 'Auto', 'auto'))]
    joined = []
    for first in words:
        for second in words:
            try:
                gap = float(second['x']) - float(first['x']) - float(first['w'])
                glyph_height = min(float(first['h']), float(second['h']))
                text = str(first['text']) + str(second['text'])
                if (0 <= gap <= glyph_height * .5 and
                    abs(float(first['y'])-float(second['y'])) <= glyph_height * .3 and
                    label_action(text)):
                    x, y = float(first['x']), min(float(first['y']), float(second['y']))
                    joined.append({'text': text, 'x': x, 'y': y,
                        'w': float(second['x'])+float(second['w'])-x,
                        'h': max(float(first['y'])+float(first['h']),
                                 float(second['y'])+float(second['h']))-y})
            except (KeyError, TypeError, ValueError):
                continue
    # Prefer the full recognized label over its constituent single character.
    words = [word for word in words if not any(
        float(j['x']) <= float(word.get('x', -1)) and
        float(word.get('x', -1))+float(word.get('w', 0)) <= j['x']+j['w'] and
        float(j['y']) <= float(word.get('y', -1)) and
        float(word.get('y', -1))+float(word.get('h', 0)) <= j['y']+j['h']
        for j in joined)] + joined
    boxes = []
    for word in words:
        action = label_action(word.get('text', ''))
        try:
            x, y, w, h = (float(word[k]) for k in ('x', 'y', 'w', 'h'))
        except (KeyError, TypeError, ValueError):
            continue
        if not action or not (0 <= x < x + w <= iw and 0 <= y < y + h <= ih):
            continue
        boxes.append({'action': action, 'x': (left + x / iw * width) * bw,
                      'y': (top + y / ih * height) * bh,
                      'w': w / iw * width * bw, 'h': h / ih * height * bh,
                      'color': '#00e678', 'kind': 'action'})
    return boxes


# Persistent subprocess: the OS recognizer and async reflection are initialized
# once. PNG data travels through pipes only; no screenshots are written to disk.
_OCR_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.Streams.DataWriter, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 } | Select-Object -First 1
function Await($op, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    $task.GetAwaiter().GetResult()
}
$langs = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
$lang = $langs | Where-Object { $_.LanguageTag -eq 'zh-Hans-CN' } | Select-Object -First 1
if (!$lang) { $lang = $langs | Select-Object -First 1 }
if (!$lang) { throw 'No installed Windows OCR language' }
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
if (!$engine) { throw 'Windows OCR engine unavailable' }
[Console]::Out.WriteLine('{"ready":true}')
while ($null -ne ($line = [Console]::ReadLine())) {
  $stream = $null; $writer = $null; $bitmap = $null
  try {
    $bytes = [Convert]::FromBase64String($line)
    $stream = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    $writer = New-Object Windows.Storage.Streams.DataWriter($stream)
    $writer.WriteBytes($bytes)
    $null = Await ($writer.StoreAsync()) ([uint32])
    $null = $writer.DetachStream()
    $stream.Seek(0)
    $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $words = @()
    foreach ($row in $result.Lines) {
      # Chinese OCR often splits a two-character label into separate words.
      # Offer the whole line plus individual words; Python rejects non-exact labels.
      $xs = @($row.Words | ForEach-Object { $_.BoundingRect.X })
      $ys = @($row.Words | ForEach-Object { $_.BoundingRect.Y })
      $rs = @($row.Words | ForEach-Object { $_.BoundingRect.X + $_.BoundingRect.Width })
      $bs = @($row.Words | ForEach-Object { $_.BoundingRect.Y + $_.BoundingRect.Height })
      if ($xs.Count) {
        $x = ($xs | Measure-Object -Minimum).Minimum; $y = ($ys | Measure-Object -Minimum).Minimum
        $words += @{text=$row.Text; x=$x; y=$y; w=($rs | Measure-Object -Maximum).Maximum-$x; h=($bs | Measure-Object -Maximum).Maximum-$y}
      }
      foreach ($word in $row.Words) {
        $r = $word.BoundingRect
        $words += @{text=$word.Text; context=$row.Text; x=$r.X; y=$r.Y; w=$r.Width; h=$r.Height}
      }
    }
    [Console]::Out.WriteLine((ConvertTo-Json -Compress -Depth 5 -InputObject @{words=$words}))
  } catch { [Console]::Out.WriteLine('{"error":"Windows OCR failed"}') }
  finally {
    if ($bitmap) { $bitmap.Dispose() }
    if ($writer) { $writer.Dispose() }
    if ($stream) { $stream.Dispose() }
    $bytes = $null; $line = $null; $bitmap = $null
    $decoder = $null; $writer = $null; $stream = $null; $result = $null
  }
}
'''


# Proportions estimated from PM's game screenshots. The additional 2026-12-09
# reference confirms equal-width ryukyoku/riichi/pass buttons, in that order.
# Buttons pack right-to-left, ending with pass. One entry per visible button,
# even when multiple chi/kan variants have distinct model scores.
BUTTON_ORDER = ('ryukyoku', 'chi', 'pon', 'kan', 'riichi', 'tsumo', 'ron', 'pass')


def layout_action_buttons(candidates, backend):
    """Project legal scored actions onto the game's fixed button row."""
    ranked = {}
    for rank, candidate in enumerate(candidates or []):
        key = normalize_action(candidate.get('action'))
        if key and key != 'win' and key not in ranked:
            ranked[key] = dict(candidate, rank=rank+1)
    if not ranked:
        return []
    # The cancel button accompanies optional operations on our own draw too;
    # canceling riichi/ankan selection is not a Mortal pass action there.
    if 'pass' not in ranked:
        ranked['pass'] = {}
    # Screenshot layout: pass is the right anchor, chi sits above it when
    # pon/kan/win also exists; the remaining choices pack along the lower row.
    stacked_chi = 'chi' in ranked and any(k in ranked for k in ('pon', 'kan', 'ron', 'tsumo'))
    order = [key for key in BUTTON_ORDER if key in ranked and not (stacked_chi and key == 'chi')]
    bw, bh = backend
    marks = []
    positions = [(key, .625-(len(order)-1-index)*.155, .718)
                 for index, key in enumerate(order)]
    if stacked_chi:
        positions.append(('chi', .625, .595))
    for key, left, top in positions:
        candidate = ranked[key]
        rank = candidate.get('rank')
        if left < 0:
            return []
        mark = dict(action=key, x=left*bw, y=top*bh, w=.12*bw, h=.095*bh,
                    kind='action', rank=rank,
                    color=('#00e678' if rank == 1 else '#f0d23c' if rank == 2 else '#fa9628' if rank else '#8b949e'))
        if 'q' in candidate:
            mark['score'] = f"Q {candidate['q']:+.2f} · 偏好 {candidate.get('prob', 0):.0%}"
        marks.append(mark)
    return marks


class ActionRecognizer:
    """Latest-only OCR worker. Missing OS recognizer fails closed, never guesses."""

    def __init__(self):
        self.status = 'starting'
        self._jobs = queue.Queue(maxsize=1)
        self._result = None
        self._process = None
        self._lock = threading.Lock()
        if os.name != 'nt':
            self.status = 'unavailable: Windows OCR requires Windows'
            return
        threading.Thread(target=self._run, name='action-ocr', daemon=True).start()

    def submit(self, png: str, metadata: dict):
        if self.status != 'ready':
            return False
        try:
            self._jobs.put_nowait((png, metadata))
            return True
        except queue.Full:
            return False

    def take(self):
        with self._lock:
            result, self._result = self._result, None
        return result

    def _run(self):
        try:
            command = base64.b64encode(_OCR_SCRIPT.encode('utf-16-le')).decode('ascii')
            self._process = subprocess.Popen(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand', command],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW)
            # Parent rendering never waits for OS OCR initialization/results.
            if json.loads(self._process.stdout.readline()).get('ready') is not True:
                raise RuntimeError('OCR initialization failed')
            self.status = 'ready'
            while True:
                job = self._jobs.get()
                if job is None:
                    break
                png, metadata = job
                self._process.stdin.write(png + '\n')
                self._process.stdin.flush()
                result = json.loads(self._process.stdout.readline())
                with self._lock:
                    self._result = (result.get('words', []), metadata)
                # Do not retain the last encoded screenshot while waiting for
                # the next job. Results contain text/boxes only.
                del png, job
                if 'error' in result:
                    self.status = 'unavailable: Windows OCR recognition failed'
                    break
        except Exception as exc:
            self.status = f'unavailable: {type(exc).__name__}'
        finally:
            if self._process is not None:
                self._process.terminate()

    def close(self):
        self.status = 'closed'
        if self._process is not None:
            self._process.terminate()
        try:
            self._jobs.put_nowait(None)
        except queue.Full:
            pass
