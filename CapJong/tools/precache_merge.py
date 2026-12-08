"""Precache merge: copy a donor Chromium profile's Service Worker CacheStorage
into our Edge profile, so Mahjong Soul's art / voice / skin assets are already
on disk and ranked matches don't stall on the loading screen.

Why this works
--------------
Mahjong Soul's web client is Unity WebGL. It ships a Service Worker that caches
every asset under a version prefix (v0.11.215.w/...). The donor profile and our
profile use the *same* browser engine (Edge) and the *same* origin, so the
CacheStorage layout is byte-compatible:

    <profile>/Default/Service Worker/CacheStorage/<origin_hash>/index.txt
    <profile>/Default/Service Worker/CacheStorage/<origin_hash>/<cache_uuid>/...

index.txt is a protobuf map of cache_name -> cache_id(uuid). Both profiles use
the same origin hash `fc224bacd8359413e7a460b65850cc5383591c70`.

Nothing here touches the game client, the network path, or the session: we only
copy static asset bytes. Cookies / login state are never copied.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

ORIGIN_HASH = "fc224bacd8359413e7a460b65850cc5383591c70"

DEFAULT_DONOR = Path(
    r"C:\Users\Administrator\Desktop\雀魂小苏菲v2.0.4\_internal\data\Default"
)
DEFAULT_TARGET = Path(r"D:\CapJongData\captures\edgeprofile\Default")


# --------------------------------------------------------------------------
# minimal protobuf (raw-preserving) codec
# --------------------------------------------------------------------------
def _read_varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = 0
    val = 0
    while True:
        b = buf[i]
        i += 1
        val |= (b & 0x7F) << shift
        if not b & 0x80:
            return val, i
        shift += 7


def _write_varint(val: int) -> bytes:
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def parse_pb(buf: bytes) -> list[tuple[int, int, object]]:
    """Return list of (field_no, wire_type, value).

    value is bytes for wire type 2, int for wire type 0, None otherwise.
    """
    out = []
    i = 0
    n = len(buf)
    while i < n:
        key, i = _read_varint(buf, i)
        fn, wt = key >> 3, key & 7
        if wt == 2:
            ln, i = _read_varint(buf, i)
            out.append((fn, wt, buf[i:i + ln]))
            i += ln
        elif wt == 0:
            v, i = _read_varint(buf, i)
            out.append((fn, wt, v))
        elif wt == 5:
            out.append((fn, wt, buf[i:i + 4]))
            i += 4
        elif wt == 1:
            out.append((fn, wt, buf[i:i + 8]))
            i += 8
        else:
            raise ValueError(f"unsupported wire type {wt}")
    return out


def ser_pb(items: list[tuple[int, int, object]]) -> bytes:
    out = bytearray()
    for fn, wt, val in items:
        out += _write_varint((fn << 3) | wt)
        if wt == 2:
            out += _write_varint(len(val))  # type: ignore[arg-type]
            out += val  # type: ignore[operator]
        elif wt == 0:
            out += _write_varint(val)  # type: ignore[arg-type]
        else:
            out += val  # type: ignore[operator]
    return bytes(out)


def _sub_name_uuid(entry: bytes) -> tuple[str | None, str | None]:
    name = uuid = None
    for fn, wt, val in parse_pb(entry):
        if wt != 2:
            continue
        if fn == 1:
            name = val.decode("utf-8", "replace")
        elif fn == 2:
            uuid = val.decode("utf-8", "replace")
    return name, uuid


# --------------------------------------------------------------------------
# index.txt handling
# --------------------------------------------------------------------------
class CacheIndex:
    """Read/modify a CacheStorage index.txt while preserving unknown fields."""

    def __init__(self, path: Path):
        self.path = path
        self.entries: list[bytes] = []   # raw field-1 sub-messages
        self.meta: list[tuple[int, int, object]] = []
        self.names: dict[str, str] = {}   # cache_name -> cache_id
        if path.exists():
            self.load()

    def load(self) -> None:
        for fn, wt, val in parse_pb(self.path.read_bytes()):
            if fn == 1 and wt == 2:
                assert isinstance(val, bytes)
                self.entries.append(val)
                name, uuid = _sub_name_uuid(val)
                if name and uuid:
                    self.names[name] = uuid
            else:
                self.meta.append((fn, wt, val))

    def add(self, name: str, uuid: str, template: bytes | None) -> None:
        """Append an entry. If `template` given, reuse its metadata fields."""
        if template is not None:
            sub = parse_pb(template)
            new = []
            for fn, wt, val in sub:
                if fn == 1:
                    new.append((1, 2, name.encode("utf-8")))
                elif fn == 2:
                    new.append((2, 2, uuid.encode("utf-8")))
                else:
                    new.append((fn, wt, val))
            entry = ser_pb(new)
        else:
            entry = ser_pb([
                (1, 2, name.encode("utf-8")),
                (2, 2, uuid.encode("utf-8")),
                (3, 0, 0),
                (6, 0, 3),
                (7, 2, name.encode("utf-16-le")),
            ])
        self.entries.append(entry)
        self.names[name] = uuid

    def template_for(self, name: str) -> bytes | None:
        for e in self.entries:
            n, _ = _sub_name_uuid(e)
            if n == name:
                return e
        return None

    def save(self) -> None:
        items: list[tuple[int, int, object]] = [(1, 2, e) for e in self.entries]
        items.extend(self.meta)
        tmp = self.path.with_suffix(".txt.new")
        tmp.write_bytes(ser_pb(items))
        os.replace(tmp, self.path)


def cache_root(profile_default: Path) -> Path:
    return profile_default / "Service Worker" / "CacheStorage" / ORIGIN_HASH


def dir_size(path: Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


# --------------------------------------------------------------------------
# main merge
# --------------------------------------------------------------------------
def merge(donor: Path, target: Path, dry_run: bool = False,
          only: list[str] | None = None, keep_mtime: bool = False) -> int:
    donor_root = cache_root(donor)
    target_root = cache_root(target)

    if not donor_root.exists():
        print(f"[!] donor CacheStorage not found: {donor_root}")
        return 2
    if not target_root.exists():
        print(f"[!] target CacheStorage not found: {target_root}")
        return 2

    d_idx = CacheIndex(donor_root / "index.txt")
    t_idx = CacheIndex(target_root / "index.txt")

    print(f"[i] donor : {len(d_idx.names)} caches, {dir_size(donor_root)/1e6:.1f} MB")
    print(f"[i] target: {len(t_idx.names)} caches, {dir_size(target_root)/1e6:.1f} MB")

    if only:
        wanted = set(only)
    else:
        wanted = set(d_idx.names)

    plan = []
    for name, uuid in d_idx.names.items():
        if name not in wanted:
            continue
        if name in t_idx.names:
            continue
        src = donor_root / uuid
        if not src.exists():
            continue
        plan.append((name, uuid, src))

    print(f"[i] to copy: {len(plan)} caches, "
          f"{sum(dir_size(s) for _, _, s in plan)/1e6:.1f} MB")

    if dry_run:
        for name, uuid, src in plan:
            print(f"    {name:32s} {uuid[:8]}  {dir_size(src)/1e6:8.1f} MB")
        return 0

    # Back up the target index before touching anything.
    idx_path = target_root / "index.txt"
    if idx_path.exists():
        bak = idx_path.with_suffix(".txt.bak")
        shutil.copy2(idx_path, bak)
        print(f"[i] index backed up -> {bak.name}")

    t0 = time.time()
    copied = 0

    def _copy(src: str, dst: str):
        """Copy a file, optionally refreshing its mtime.

        D-157: by default we **stamp the file with the current time**.
        The donor's files carry old mtimes (copy2 preserves them), and
        `tools/cleanup.ps1` treats old files under `captures/` as expired
        frame captures -- which would silently wipe the whole precache.
        Refreshing mtime makes the precache immune to age-based cleanup.
        """
        shutil.copy2(src, dst)
        if not keep_mtime:
            now = time.time()
            os.utime(dst, (now, now))

    for name, uuid, src in plan:
        dst = target_root / uuid
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, copy_function=_copy)
        t_idx.add(name, uuid, d_idx.template_for(name))
        copied += 1
        done = dir_size(target_root) / 1e6
        print(f"    [{copied:3d}/{len(plan)}] {name:32s} "
              f"{dir_size(src)/1e6:8.1f} MB  (total {done:.1f} MB, "
              f"{time.time()-t0:.0f}s)")

    t_idx.save()
    print(f"[+] merged {copied} caches in {time.time()-t0:.0f}s")
    print(f"[+] target now: {len(t_idx.names)} caches, "
          f"{dir_size(target_root)/1e6:.1f} MB")
    return 0


def verify(donor: Path, target: Path) -> int:
    """Report how much of the donor's manifest we now hold."""
    man_path = Path(r"D:\CapJongData\resversion.json")
    d_idx = CacheIndex(cache_root(donor) / "index.txt")
    t_idx = CacheIndex(cache_root(target) / "index.txt")
    if not man_path.exists():
        print("[!] resversion.json missing; run with --dump-manifest first")
        return 2
    man = json.loads(man_path.read_bytes())["res"]
    need: dict[str, int] = {}
    for v in man.values():
        need[v["prefix"]] = need.get(v["prefix"], 0) + 1
    hit = sum(c for p, c in need.items() if p in t_idx.names)
    tot = sum(need.values())
    print(f"[i] manifest resources: {tot}")
    print(f"[+] covered by target profile: {hit} ({hit/tot*100:.1f}%)")
    missing = sorted(((c, p) for p, c in need.items() if p not in t_idx.names),
                     reverse=True)
    print(f"[i] missing prefixes: {len(missing)}")
    for c, p in missing[:10]:
        print(f"    {p:16s} {c:6d} resources")
    return 0


def dump_manifest(donor: Path) -> int:
    """Extract resversion<ver>.w.json from the donor cache -> resversion.json."""
    root = cache_root(donor)
    for name in CacheIndex(root / "index.txt").names:
        if not name.startswith("resversion"):
            continue
        uuid = CacheIndex(root / "index.txt").names[name]
        d = root / uuid
        for p in d.iterdir():
            if not p.is_file() or p.name == "index":
                continue
            blob = p.read_bytes()
            i = blob.find(b'{"res"')
            if i < 0:
                continue
            depth = 0
            j = i
            while j < len(blob):
                c = blob[j:j + 1]
                if c == b"{":
                    depth += 1
                elif c == b"}":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            raw = blob[i:j + 1]
            out = Path(r"D:\CapJongData\resversion.json")
            out.write_bytes(raw)
            obj = json.loads(raw)
            print(f"[+] wrote {out} ({len(obj['res'])} entries) from {name}")
            return 0
    print("[!] no resversion cache found in donor")
    return 2


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--donor", type=Path, default=DEFAULT_DONOR)
    ap.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--dump-manifest", action="store_true")
    ap.add_argument("--only", nargs="*", help="only these cache names")
    ap.add_argument("--keep-mtime", action="store_true",
                    help="keep the donor's original file timestamps "
                         "(default: stamp with current time so that age-based "
                         "cleanup scripts never delete the precache)")
    args = ap.parse_args()

    if args.dump_manifest:
        return dump_manifest(args.donor)
    if args.verify:
        return verify(args.donor, args.target)
    return merge(args.donor, args.target, args.dry_run, args.only,
                 keep_mtime=args.keep_mtime)


if __name__ == "__main__":
    sys.exit(main())
