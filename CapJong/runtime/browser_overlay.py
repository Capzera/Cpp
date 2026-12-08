"""Read-only browser overlay: live canvas geometry and screen-only action OCR.

All marks use canvas backend pixels. Rendering reads fresh DOM geometry, never
Unity objects, game memory or network payloads. Action boxes frame recognized
visible label pixels, not guessed button positions. No mouse input is emitted.
"""
from __future__ import annotations

import base64
import io
import json
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(_ROOT / 'runtime'), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from action_buttons import ActionRecognizer, normalize_action, recognized_boxes, layout_action_buttons

INJECT_CSS = """
#capjong-overlay {position:fixed;left:0;top:0;width:100vw;height:100vh;
pointer-events:none;z-index:2147483646;overflow:hidden;contain:strict;}
#capjong-overlay * {pointer-events:none;}
#capjong-overlay .cj-arrow {position:absolute;width:0;height:0;
border-left:9px solid transparent;border-right:9px solid transparent;
border-top:15px solid currentColor;transform:translateX(-50%);
filter:drop-shadow(0 0 3px #000);}
#capjong-overlay .cj-ring {position:absolute;border:4px solid currentColor;
border-radius:4px;box-sizing:border-box;filter:drop-shadow(0 0 3px #000);}
#capjong-overlay .cj-rank {position:absolute;font:bold 15px/1 system-ui;
text-align:center;}
#capjong-overlay .cj-text {position:absolute;transform:translateX(-50%);
font:600 15px/1.3 system-ui;color:white;text-shadow:0 0 4px #000;white-space:nowrap;}
#capjong-overlay .cj-banner {position:absolute;left:12px;top:10px;
font:700 16px/1.3 system-ui;color:#ffe978;text-shadow:0 0 4px #000;}
"""

# A single page-owned renderer is reused by update, ResizeObserver, scroll and
# visualViewport callbacks. The containing block is the parent *padding box*:
# viewport rect subtraction alone misses borders, scrolling and CSS transforms.
RENDER_JS = r"""
(() => {
  const c = document.getElementById('unity-canvas');
  if (!c || !c.parentElement) return 'no-canvas';
  const p = document.body;
  let host = document.getElementById('capjong-overlay');
  if (!host) { host = document.createElement('div'); host.id = 'capjong-overlay'; }
  if (host.parentElement !== p) p.appendChild(host);
  const old = window.__capjongOverlay;
  // Reinstall on assistant restart: the previous renderer may use an older
  // payload schema (e.g. reject fixed action marks without OCR geometry).
  if (old) old.dispose();
  const state = {canvas:c, host:host, payload:null, raf:0};
  const mk = cls => {const d=document.createElement('div');d.className=cls;return d;};
  state.render = () => {
    const data = state.payload;
    host.textContent = '';
    if (!data || !c.isConnected) return;
    const R = c.getBoundingClientRect(), H = host.getBoundingClientRect();
    // offsetWidth is local CSS space; bounding rect includes ancestor scaling.
    const hx = H.width / host.offsetWidth || 1, hy = H.height / host.offsetHeight || 1;
    const B = data.backend;
    if (!(R.width > 0 && R.height > 0 && B.w > 0 && B.h > 0)) return;
    const sx = R.width / B.w / hx, sy = R.height / B.h / hy;
    const ox = (R.left-H.left)/hx, oy = (R.top-H.top)/hy;
    const pos = (d,x,y) => {d.style.left=x+'px';d.style.top=y+'px';};
    for (const m of data.marks || []) {
      // OCR marks expire even if Python stops updating. Resize invalidates
      // screenshot evidence, while hand marks redraw immediately at new scale.
      if (m.kind === 'action' && (Date.now() > data.actionExpires ||
          (!data.fixedActionLayout && (!data.actionGeometry ||
          Math.abs(R.width-data.actionGeometry.width)>1 ||
          Math.abs(R.height-data.actionGeometry.height)>1)))) continue;
      const x=ox+m.x*sx,y=oy+m.y*sy,w=m.w*sx,h=m.h*sy;
      const ring=mk('cj-ring');pos(ring,x,y);ring.style.width=Math.max(4,w)+'px';
      ring.style.height=Math.max(4,h)+'px';ring.style.color=m.color;host.appendChild(ring);
      const ar=mk('cj-arrow');pos(ar,x+w/2,y-17);ar.style.color=m.color;host.appendChild(ar);
      if (m.score) {const score=mk('cj-text');pos(score,x+w/2,y+h+5);
        score.textContent=m.score;score.style.fontSize='12px';host.appendChild(score);}
      if (m.rank) {const rk=mk('cj-rank');pos(rk,x+6,y+16);rk.textContent=String(m.rank);
        rk.style.color=m.color;host.appendChild(rk);}
    }
    for (const t of data.texts || []) {const d=mk('cj-text');pos(d,ox+t.x*sx,oy+t.y*sy);
      d.textContent=t.text;host.appendChild(d);}
    if (data.banner) {const b=mk('cj-banner');b.textContent=data.banner;host.appendChild(b);}
  };
  const redraw = () => {if (!state.raf) state.raf=requestAnimationFrame(() => {
    state.raf=0;state.render();});};
  const observer = new ResizeObserver(redraw);observer.observe(c);
  window.addEventListener('resize',redraw);
  window.addEventListener('scroll',redraw,true);
  if (window.visualViewport) {visualViewport.addEventListener('resize',redraw);
    visualViewport.addEventListener('scroll',redraw);}
  state.dispose = () => {observer.disconnect();cancelAnimationFrame(state.raf);
    clearTimeout(state.expiryTimer);window.removeEventListener('resize',redraw);
    window.removeEventListener('scroll',redraw,true);
    if(window.visualViewport) {visualViewport.removeEventListener('resize',redraw);
      visualViewport.removeEventListener('scroll',redraw);}};
  window.__capjongOverlay=state;
  return 'ok';
})()
"""

UPDATE_JS_ATOMIC = r"""
(function(raw) {
  const state=window.__capjongOverlay;
  if (!state || !state.host.isConnected || !state.canvas.isConnected) return 'no-host';
  state.payload=JSON.parse(raw);
  state.render();
  clearTimeout(state.expiryTimer);
  if (state.payload.actionExpires) state.expiryTimer=setTimeout(state.render,
    Math.max(0,state.payload.actionExpires-Date.now()+5));
  return 'ok';
})(__PAYLOAD__);
"""
# Legacy name retained for import compatibility; no hidden DOM payload transport.
UPDATE_JS = UPDATE_JS_ATOMIC


class BrowserOverlay:
    def __init__(self, conn):
        self.conn = conn
        self._msg_id = 1000000
        self._hosted = False
        self._last_update_failed = 0
        self.backend = (2560, 1440)
        self.rect = {'left': 0., 'top': 0., 'width': 0., 'height': 0.}
        self._pending = {}
        self._prev_on_message = conn.on_message
        conn.on_message = self._on_message
        self._recognizer = None
        self._last_capture = -float('inf')
        self._action_boxes = []
        self._action_meta = None
        self._last_payload = {'marks': [], 'texts': [], 'banner': ''}
        self.action_status = 'idle'

    def _on_message(self, obj):
        mid = obj.get('id')
        if isinstance(mid, int) and mid in self._pending:
            self._pending[mid]['result'] = obj
        if self._prev_on_message:
            try:
                self._prev_on_message(obj)
            except Exception:
                pass

    def _request(self, method, params, timeout=3.):
        if self.conn is None or not getattr(self.conn, 'alive', lambda: True)():
            return None
        self._msg_id += 1
        mid = self._msg_id
        slot = {}
        self._pending[mid] = slot
        try:
            self.conn.send_json({'id': mid, 'method': method, 'params': params})
            end = time.monotonic() + timeout
            while 'result' not in slot and time.monotonic() < end:
                if not getattr(self.conn, 'alive', lambda: True)():
                    break
                time.sleep(.01)
            return slot.get('result', {}).get('result')
        except Exception:
            return None
        finally:
            self._pending.pop(mid, None)

    def _eval(self, expr, await_promise=False, timeout=3.):
        result = self._request('Runtime.evaluate', {'expression': expr,
                               'returnByValue': True, 'awaitPromise': await_promise}, timeout)
        return (result or {}).get('result', {}).get('value')

    def conn_alive(self):
        try:
            return bool(self.conn and self.conn.alive())
        except Exception:
            return False

    def ensure(self):
        style = """(() => {let s=document.getElementById('capjong-style');
        if(!s){s=document.createElement('style');s.id='capjong-style';document.head.appendChild(s);}
        s.textContent=__CSS__;return 'ok';})()""".replace('__CSS__', json.dumps(INJECT_CSS))
        self._eval(style)
        self._hosted = self._eval(RENDER_JS) == 'ok'
        return self._hosted

    def sync_geometry(self):
        val = self._eval("""(() => {const c=document.getElementById('unity-canvas');
          if(!c)return null;const r=c.getBoundingClientRect();
          return {backend_w:c.width,backend_h:c.height,left:r.left,top:r.top,
          width:r.width,height:r.height,scrollX:window.scrollX,scrollY:window.scrollY,
          dpr:window.devicePixelRatio,viewportWidth:window.innerWidth,
          viewportHeight:window.innerHeight};})()""")
        if isinstance(val, str):
            try:
                val = json.loads(val)
            except ValueError:
                return False
        if not isinstance(val, dict) or val.get('err'):
            return False
        try:
            backend = (int(val['backend_w']), int(val['backend_h']))
            rect = {k: float(val[k]) for k in ('left', 'top', 'width', 'height')}
            if min(*backend, rect['width'], rect['height']) <= 0:
                return False
            self.backend, self.rect = backend, rect
            self._capture_geometry = val
            return True
        except (KeyError, TypeError, ValueError):
            return False

    def _detect_actions(self, action, candidates=None):
        if self._recognizer is None:
            self._recognizer = ActionRecognizer()
        self.action_status = self._recognizer.status
        result = self._recognizer.take()
        now = time.monotonic()
        if result:
            words, meta = result
            if now-meta['time'] < 1.5:
                self._action_boxes = recognized_boxes(words, meta['image_size'],
                                                       meta['backend'], meta['roi'])
                self._action_meta = meta
        if self._recognizer.status == 'ready' and now-self._last_capture >= .7:
            self._last_capture = now
            self._capture_actions(now)
        meta = self._action_meta
        if not meta or now-meta['time'] >= 1.5:
            return [], None
        # Multiple chi/kan variants share one button. Show its best legal Q;
        # the engine still retains each exact variant in the candidate list.
        ranked = {}
        for rank, candidate in enumerate(candidates or []):
            key = normalize_action(candidate.get('action'))
            if key and key not in ranked:
                ranked[key] = dict(candidate, rank=rank+1)
        if not ranked:
            ranked = {key: {'rank': 1} for key in
                      ({'ron', 'tsumo'} if action == 'win' else {action})}
        marks = []
        for key, candidate in ranked.items():
            unique = {(round(b['x']), round(b['y']), round(b['w']), round(b['h'])): b
                      for b in self._action_boxes if b['action'] == key}
            if len(unique) != 1:
                continue
            box = dict(next(iter(unique.values())))
            rank = candidate['rank']
            box.update(rank=rank, color=('#00e678' if rank == 1 else '#f0d23c' if rank == 2 else '#fa9628'))
            if 'q' in candidate:
                box['score'] = f"Q {candidate['q']:+.2f} · 偏好 {candidate.get('prob', 0):.0%}"
            marks.append(box)
        return marks, meta

    def _capture_actions(self, now):
        if not self.sync_geometry():
            return
        g = self._capture_geometry
        # Bottom action area above the hand. ROI is a search region, never a
        # substitute for recognition. Capture reads composited visible pixels.
        roi = (.20, .48, .79, .34)
        l, t, w, h = roi
        clip = {'x': self.rect['left'] + g.get('scrollX', 0) + l*self.rect['width'],
                'y': self.rect['top'] + g.get('scrollY', 0) + t*self.rect['height'],
                'width': w*self.rect['width'], 'height': h*self.rect['height'], 'scale': 1}
        # A clipped screenshot has a different origin/extent: reject rather
        # than silently stretch its detected coordinates onto the full ROI.
        vx = self.rect['left'] + l*self.rect['width']
        vy = self.rect['top'] + t*self.rect['height']
        if (min(vx, vy, clip['x'], clip['y']) < 0 or
            vx+clip['width'] > g.get('viewportWidth', 0) or
            vy+clip['height'] > g.get('viewportHeight', 0)):
            return
        res = self._request('Page.captureScreenshot', {'format': 'png',
                            'captureBeyondViewport': False, 'fromSurface': True}, timeout=.5)
        if not res or not res.get('data'):
            return
        try:
            from PIL import Image
            with Image.open(io.BytesIO(base64.b64decode(res['data']))) as image:
                sx = image.width / g['viewportWidth']
                sy = image.height / g['viewportHeight']
                with image.crop((round(vx*sx), round(vy*sy),
                                 round((vx+clip['width'])*sx),
                                 round((vy+clip['height'])*sy))) as crop, io.BytesIO() as output:
                    size = crop.size
                    crop.save(output, format='PNG')
                    png = base64.b64encode(output.getvalue()).decode('ascii')
            self._recognizer.submit(png, {'time': now, 'roi': roi,
                'image_size': size, 'backend': self.backend, 'geometry': dict(self.rect)})
        except Exception:
            self.action_status = 'unavailable: screenshot decoding failed'

    def update(self, marks, texts, banner='', action=None, action_candidates=None):
        self._last_payload = {'marks': list(marks), 'texts': list(texts), 'banner': banner}
        action = normalize_action(action)
        candidates = [c for c in (action_candidates or []) if normalize_action(c.get('action'))]
        action_marks = layout_action_buttons(action_candidates, self.backend)
        meta = None
        self.action_status = 'fixed layout' if action_marks else 'idle'
        if not action and not candidates:
            self._action_boxes, self._action_meta = [], None
        # Keep shanten/waits, suppress the duplicate action sentence only when
        # the button layout has been produced. Preserve riichi discard advice.
        if action_marks and action != 'riichi':
            texts = list(texts)[:1]
        payload = dict(self._last_payload, marks=list(marks)+action_marks, texts=list(texts),
                       fixedActionLayout=True,
                       actionExpires=time.time()*1000+1500 if action_marks else None,
                       backend={'w': self.backend[0], 'h': self.backend[1]})
        if meta and action_marks:
            payload['actionGeometry'] = meta['geometry']
            payload['actionExpires'] = time.time()*1000 + max(0, 1.5-(time.monotonic()-meta['time']))*1000
        js = UPDATE_JS_ATOMIC.replace('__PAYLOAD__', json.dumps(json.dumps(payload, ensure_ascii=False)))
        res = self._eval(js)
        if res == 'no-host' and self.ensure():
            res = self._eval(js)
        if res != 'ok':
            self._last_update_failed += 1
            if self._last_update_failed in (1, 20, 100):
                print(f'[browser-overlay] update failed ({res!r})', flush=True)
        else:
            self._last_update_failed = 0
        return res == 'ok'

    def highlight_action(self, action):
        """Highlight only a recognized visible label; never click it."""
        return self.update(**self._last_payload, action=action)

    def clear(self):
        return self.update([], [])

    def reset_session(self):
        self.clear()
        if self._recognizer:
            self._recognizer.close()
            self._recognizer = None
        self._action_boxes, self._action_meta = [], None
        self._last_capture = -float('inf')

    def close(self):
        self.clear()
        if self._recognizer:
            self._recognizer.close()
        if self.conn.on_message == self._on_message:
            self.conn.on_message = self._prev_on_message
