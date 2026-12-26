#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Shared stdlib-only PioSOLVER 2/3 UPI helpers for GTO Genesis benchmark verification."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import re
import select
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Sequence

RANKS = "23456789TJQKA"
RANK_IDX = {r: i for i, r in enumerate(RANKS)}
FLOAT_EPS = 1e-5
PIO_MAX_CHIPS = 60000  # PioSOLVER requires pot & effective stack < 65535


class PioUPIError(RuntimeError):
    pass


class PioTimeoutError(TimeoutError):
    pass


class PioSession:
    """Interactive UPI session with a local PioSOLVER executable."""

    def __init__(self, launch_cmd: Sequence[str], end_string: str = "END", init_timeout: float = 30.0) -> None:
        self.end_string = end_string
        self._buf = b""
        exe_path = Path(launch_cmd[0])
        cwd = str(exe_path.resolve().parent) if exe_path.is_file() else None
        self.proc = subprocess.Popen(
            list(launch_cmd),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=cwd,
            bufsize=0,
        )
        assert self.proc.stdin and self.proc.stdout
        self._send_raw(f"set_end_string {self.end_string}")
        self._read_until_end(timeout=init_timeout)
        res = self.cmd("is_ready", timeout=init_timeout)
        if "is_ready ok!" not in res:
            self.close()
            raise PioUPIError(f"PioSOLVER not ready: {res}")

    def __enter__(self) -> "PioSession":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def _send_raw(self, line: str) -> None:
        assert self.proc.stdin
        self.proc.stdin.write((line + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def _readline_bytes(self, deadline: float | None, timeout: float | None) -> bytes:
        assert self.proc.stdout
        fd = self.proc.stdout.fileno()
        while True:
            nl = self._buf.find(b"\n")
            if nl != -1:
                line = self._buf[: nl + 1]
                self._buf = self._buf[nl + 1 :]
                return line
            if deadline is not None and os.name != "nt":
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise PioTimeoutError(f"Timed out after {timeout}s waiting for {self.end_string}")
                r, _, _ = select.select([fd], [], [], min(rem, 1.0))
                if not r:
                    continue
            chunk = os.read(fd, 65536) if os.name != "nt" else self.proc.stdout.readline()
            if not chunk:
                if self._buf:
                    line = self._buf
                    self._buf = b""
                    return line
                return b""
            self._buf += chunk

    def _read_until_end(self, timeout: float | None = None) -> list[str]:
        lines: list[str] = []
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            raw = self._readline_bytes(deadline, timeout)
            if not raw:
                raise PioUPIError("PioSOLVER stdout closed unexpectedly")
            s = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if s == self.end_string:
                return lines
            lines.append(s)

    def cmd(self, command: str, check_error: bool = True, timeout: float | None = 300.0) -> str:
        self._send_raw(command)
        lines = self._read_until_end(timeout=timeout)
        out = "\n".join(lines)
        if check_error and any(ln.startswith("ERROR:") for ln in lines):
            raise PioUPIError(f"UPI error on {command[:100]!r}:\n{out}")
        return out

    def cmd_batch(self, commands: Sequence[str], check_error: bool = True, timeout: float | None = 300.0) -> list[str]:
        if not commands:
            return []
        assert self.proc.stdin
        self.proc.stdin.write(("\n".join(commands) + "\n").encode("utf-8"))
        self.proc.stdin.flush()
        outputs: list[str] = []
        for c in commands:
            lines = self._read_until_end(timeout=timeout)
            out = "\n".join(lines)
            if check_error and any(ln.startswith("ERROR:") for ln in lines):
                raise PioUPIError(f"UPI error on {c[:100]!r}:\n{out}")
            outputs.append(out)
        return outputs

    def solve(
        self,
        go_arg: str = "",
        timeout: float | None = 3600.0,
        pot_chips: float | None = None,
        plateau_below_pct: float = 0.05,
        plateau_min_delta_pct: float = 0.002,
        plateau_window: int = 3,
    ) -> str:
        go_cmd = f"go {go_arg}".strip()
        self._send_raw(go_cmd)
        self._send_raw("wait_for_solver")
        blocks: list[str] = []
        recent_devs: list[float] = []
        stopped_early = False
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            rem = None if deadline is None else max(0.0, deadline - time.monotonic())
            try:
                lines = self._read_until_end(timeout=rem)
            except PioTimeoutError:
                try:
                    self._send_raw("stop")
                except Exception:
                    pass
                raise
            text = "\n".join(lines)
            blocks.append(text)
            if any(ln.startswith("ERROR:") for ln in lines):
                raise PioUPIError(f"UPI error during solve ({go_cmd!r}):\n{text}")
            if any("wait_for_solver ok!" in ln for ln in lines):
                if stopped_early:
                    self._send_raw("is_ready")
                    while True:
                        sync_lines = self._read_until_end(timeout=30.0)
                        if any("is_ready ok!" in sl for sl in sync_lines):
                            break
                return "\n---\n".join(blocks)
            if pot_chips and not stopped_early:
                for ln in lines:
                    if ln.startswith("Exploitable for:"):
                        try:
                            dev_pct = float(ln.split(":")[1].strip()) / pot_chips * 100.0
                        except ValueError:
                            continue
                        recent_devs.append(dev_pct)
                        if len(recent_devs) > plateau_window:
                            oldest = recent_devs[-1 - plateau_window]
                            if dev_pct <= plateau_below_pct and (oldest - dev_pct) < plateau_min_delta_pct:
                                self._send_raw("stop")
                                stopped_early = True
                        break

    def show_hand_order(self) -> list[str]:
        hands = self.cmd("show_hand_order").strip().split()
        if len(hands) != 1326:
            raise PioUPIError(f"Expected 1326 combos from show_hand_order, got {len(hands)}")
        return hands

    def show_children(self, node_id: str) -> list[str]:
        out = self.cmd(f"show_children {node_id}")
        return [ln.strip() for ln in out.splitlines() if ln.strip().startswith("r:")]

    def estimate_schematic_tree_mb(self) -> dict[str, int]:
        out = self.cmd("estimate_schematic_tree")
        res: dict[str, int] = {}
        for m in re.finditer(r"estimated tree size \(([^)]+)\):\s*(\d+)\s*MB", out):
            res[m.group(1)] = int(m.group(2))
        return res

    def calc_results(self, scale: float) -> dict[str, float]:
        out = self.cmd("calc_results")
        res: dict[str, float] = {}
        for ln in out.splitlines():
            if ln.startswith("EV OOP:"):
                res["ev_oop"] = float(ln.split(":")[1].strip()) / scale
            elif ln.startswith("EV IP:"):
                res["ev_ip"] = float(ln.split(":")[1].strip()) / scale
            elif ln.startswith("OOP's MES:"):
                res["mes_oop"] = float(ln.split(":")[1].strip()) / scale
            elif ln.startswith("IP's MES:"):
                res["mes_ip"] = float(ln.split(":")[1].strip()) / scale
            elif ln.startswith("Exploitable for:"):
                res["explo"] = float(ln.split(":")[1].strip()) / scale
        return res

    def close(self) -> None:
        if self.proc.poll() is not None:
            return
        try:
            self._send_raw("exit")
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()
            try:
                self.proc.wait(timeout=5)
            except Exception:
                pass


def canonical_pio_hand_order() -> list[str]:
    """Return PioSOLVER's standard 1326-combo order (for offline --export-upi)."""
    suits = "cdhs"
    cards = [r + s for r in RANKS for s in suits]
    hands: list[str] = []
    for i in range(len(cards)):
        for j in range(i):
            hands.append(cards[i] + cards[j])
    return hands


def choose_scale(pot_bb: float, stack_bb: float) -> int:
    hi = max(pot_bb, stack_bb)
    for s in (1000, 500, 200, 100, 50, 20, 10, 5, 2, 1):
        if int(round(hi * s)) <= PIO_MAX_CHIPS:
            return s
    raise ValueError(f"pot={pot_bb}, stack={stack_bb} exceed PioSOLVER's 65535 chip limit")


def combo_key(c: str) -> tuple[str, str]:
    c1, c2 = c[:2], c[2:4]
    return (c1, c2) if c1 < c2 else (c2, c1)


def hand_class(c: str) -> str:
    r1, s1, r2, s2 = c[0], c[1], c[2], c[3]
    if RANK_IDX[r1] < RANK_IDX[r2]:
        r1, s1, r2, s2 = r2, s2, r1, s1
    if r1 == r2:
        return r1 + r2
    return r1 + r2 + ("s" if s1 == s2 else "o")


def build_range_vec(spot: dict, side: str, hand_order: list[str]) -> list[float]:
    combo_dict = spot.get(f"{side}_range")
    class_dict = spot.get(f"{side}_169")
    if combo_dict:
        norm = {combo_key(k): float(v) for k, v in combo_dict.items()}
        return [norm.get(combo_key(h), 0.0) for h in hand_order]
    assert class_dict is not None, f"Spot {spot['name']} missing {side}_169 and {side}_range"
    return [float(class_dict.get(hand_class(h), 0.0)) for h in hand_order]


def generate_pio_lines(spot: dict, scale: int) -> tuple[list[list[int]], dict[str, str]]:
    """Build exact PioSOLVER `add_line` sequences and flop path->node_id map
    matching the GTO Genesis tree specification in `methodology/README.md`.
    """
    td = spot["tree_detail"]
    eff_stack = float(spot["effective_stack"])
    pot0 = float(spot["pot"]) / eff_stack
    ai_commit = td.get("ai_commit")
    bb = 1.0 / eff_stack
    stack_chips = int(round(eff_stack * scale))

    bet_sizes = td["bet_sizes"]
    raise_sizes = td["raise_sizes"]
    reraise_sizes = td["reraise_sizes"]

    streets = ["flop", "turn", "river"]
    all_lines: list[list[int]] = []
    flop_path_map: dict[str, str] = {}

    def rec(
        street_idx: int,
        hero: str,
        stacks: list[float],
        pot: float,
        last_bet: float,
        raise_count: int,
        pio_seq: list[int],
        pio_node_id: str,
        art_path: list[str],
    ) -> None:
        h_idx = 0 if hero == "oop" else 1
        opp = "ip" if hero == "oop" else "oop"
        hero_stack = stacks[h_idx]
        st_name = streets[street_idx]

        if street_idx == 0:
            path_str = "root" if not art_path else " -> ".join(art_path)
            flop_path_map[path_str] = pio_node_id

        if last_bet == 0.0:
            cum = pio_seq[-1] if pio_seq else 0
            next_seq = pio_seq + [cum]
            if hero == "oop":
                rec(
                    street_idx, "ip", list(stacks), pot, 0.0, raise_count,
                    next_seq, f"{pio_node_id}:c", art_path + ["check"],
                )
            else:
                if street_idx == 2:
                    all_lines.append(next_seq)
                else:
                    rec(
                        street_idx + 1, "oop", list(stacks), pot, 0.0, 0,
                        next_seq, f"{pio_node_id}:c:?", art_path,
                    )

        if last_bet > 0.0:
            new_stacks = list(stacks)
            new_stacks[h_idx] -= last_bet
            new_pot = pot + 2.0 * last_bet
            cum = pio_seq[-1]
            next_seq = pio_seq + [cum]
            if street_idx == 2 or abs(last_bet - hero_stack) <= FLOAT_EPS:
                all_lines.append(next_seq)
            else:
                rec(
                    street_idx + 1, "oop", new_stacks, new_pot, 0.0, 0,
                    next_seq, f"{pio_node_id}:c:?", art_path,
                )

        if last_bet >= hero_stack - FLOAT_EPS:
            return

        if last_bet == 0.0:
            sizes = bet_sizes[hero][st_name]
        elif raise_count == 1:
            sizes = raise_sizes[hero][st_name]
        else:
            sizes = reraise_sizes[hero][st_name]

        all_in_added = False
        actions_to_take: list[tuple[float, str]] = []
        for pct in sizes:
            bet_size = last_bet + (pct / 100.0) * (pot + 2.0 * last_bet)
            if ai_commit is not None and bet_size < hero_stack - FLOAT_EPS:
                committed_after = (1.0 - hero_stack) + bet_size
                if committed_after >= ai_commit:
                    bet_size = hero_stack
            if bet_size >= hero_stack - FLOAT_EPS:
                bet_size = hero_stack
                if all_in_added:
                    continue
                all_in_added = True
                label = "allin"
            else:
                label = f"bet_{pct}%" if last_bet == 0.0 else f"raise_{pct}%"
            if bet_size < last_bet + bb:
                continue
            actions_to_take.append((bet_size, label))

        if not all_in_added:
            actions_to_take.append((hero_stack, "allin"))

        prev_cum = pio_seq[-1] if pio_seq else 0
        seen_cum: set[int] = set()
        for bet_size, label in actions_to_take:
            new_stacks = list(stacks)
            new_stacks[h_idx] -= bet_size
            new_pot = pot + 2.0 * last_bet
            new_last_bet = bet_size - last_bet
            if label == "allin" or abs(bet_size - hero_stack) <= FLOAT_EPS:
                cum = stack_chips
            else:
                cum = int(round((1.0 - new_stacks[h_idx]) * eff_stack * scale))
                if cum <= prev_cum:
                    cum = prev_cum + 1
                if cum > stack_chips:
                    cum = stack_chips
            if cum in seen_cum:
                continue
            seen_cum.add(cum)
            rec(
                street_idx, opp, new_stacks, new_pot, new_last_bet, raise_count + 1,
                pio_seq + [cum], f"{pio_node_id}:b{cum}", art_path + [label],
            )

    rec(0, "oop", [1.0, 1.0], pot0, 0.0, 0, [], "r:0", [])
    uniq = list(dict.fromkeys(tuple(x) for x in all_lines))
    return [list(x) for x in uniq], flop_path_map


def map_art_action_to_child(art_actions: list[str], pio_children: list[str], pio_node_id: str) -> list[int]:
    bet_indices = [
        i for i, a in enumerate(art_actions)
        if a.startswith("bet_") or a.startswith("raise_") or a == "allin"
    ]
    bet_indices_desc = list(reversed(bet_indices))
    c_idx = next((i for i, a in enumerate(art_actions) if a in ("check", "call")), None)
    f_idx = next((i for i, a in enumerate(art_actions) if a == "fold"), None)

    mapping: list[int] = []
    b_ptr = 0
    for ch in pio_children:
        suffix = ch[len(pio_node_id) + 1 :]
        if suffix.startswith("b"):
            mapping.append(bet_indices_desc[b_ptr])
            b_ptr += 1
        elif suffix == "c":
            assert c_idx is not None
            mapping.append(c_idx)
        elif suffix == "f":
            assert f_idx is not None
            mapping.append(f_idx)
        else:
            raise ValueError(f"Unexpected child suffix {suffix!r} in {ch}")
    if len(mapping) != len(art_actions):
        raise ValueError(f"Action count mismatch at {pio_node_id}: art={art_actions} vs pio={pio_children}")
    return mapping


def build_lock_commands(
    pio: PioSession,
    art: dict,
    flop_path_map: dict[str, str],
    hand_order: list[str],
    side: str,
) -> list[str]:
    cmds: list[str] = []
    for node in art["nodes"]:
        if node["player"] != side:
            continue
        pio_id = flop_path_map[node["path"]]
        children = pio.show_children(pio_id)
        idx_map = map_art_action_to_child(node["actions"], children, pio_id)
        n_act = len(children)

        combo_probs = {combo_key(k): v for k, v in node["combos"].items()}
        uniform = 1.0 / n_act
        vals: list[str] = []
        for art_idx in idx_map:
            for h in hand_order:
                probs = combo_probs.get(combo_key(h))
                if probs is None or sum(probs) <= 0.0:
                    vals.append(f"{uniform:.6f}")
                else:
                    vals.append(f"{probs[art_idx]:.6f}")
        cmds.append(f"set_strategy {pio_id} " + " ".join(vals))
        cmds.append(f"lock_node {pio_id}")
    return cmds


def format_tree_setup_upi(
    spot: dict,
    hand_order: list[str],
    scale: int,
    iso_flop: int,
    lines: list[list[int]],
) -> list[str]:
    pot_c = int(round(float(spot["pot"]) * scale))
    stack_c = int(round(float(spot["effective_stack"]) * scale))
    rake_pct = float(spot["rake_pct"])
    cap_c = float(spot["rake_cap"]) * scale
    oop_vec = build_range_vec(spot, "oop", hand_order)
    ip_vec = build_range_vec(spot, "ip", hand_order)

    cmds = [
        "set_end_string END",
        "set_threads 0",
        f"set_isomorphism {iso_flop} 0",
        "set_info_freq 100",
        f"set_board {spot['board']}",
        f"set_pot 0 0 {pot_c}",
        f"set_eff_stack {stack_c}",
        "set_range OOP " + " ".join(f"{x:.6g}" for x in oop_vec),
        "set_range IP " + " ".join(f"{x:.6g}" for x in ip_vec),
        "clear_lines",
        *["add_line " + " ".join(str(x) for x in ln) for ln in lines],
        "build_tree",
    ]
    if rake_pct > 0.0:
        cmds.append(f"set_rake {rake_pct / 100.0:.8g} {cap_c:.6g}")
    return cmds


def resolve_spots(repo_root: Path, tokens: Sequence[str]) -> list[dict]:
    all_spots = json.loads((repo_root / "methodology" / "spots.json").read_text(encoding="utf-8"))
    by_name = {s["name"]: s for s in all_spots}
    by_id = {str(s["id"]): s for s in all_spots}
    out = []
    for tok in tokens:
        if tok in by_name:
            out.append(by_name[tok])
        elif tok in by_id:
            out.append(by_id[tok])
        else:
            raise SystemExit(f"Unknown spot: {tok}")
    return out


def load_csv_row(repo_root: Path, version: str, spot_name: str) -> dict[str, str]:
    p = repo_root / "benchmarks" / version / "results.csv"
    with open(p, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["name"] == spot_name:
                return row
    raise KeyError(f"Spot {spot_name} not found in {p}")


def load_strategy_artifact(
    spot_name: str,
    version: str,
    repo_root: Path,
    cache_dir: Path,
    allow_download: bool,
) -> dict:
    feat = repo_root / "benchmarks" / version / "artifacts" / f"{spot_name}.json"
    if feat.exists():
        return json.loads(feat.read_text(encoding="utf-8"))
    gz_name = f"strategies-{version}.jsonl.gz"
    gz = None
    for candidate in (cache_dir / gz_name, repo_root / gz_name):
        if candidate.exists():
            gz = candidate
            break
    if gz is None and allow_download:
        idx_path = repo_root / "benchmarks" / version / "artifacts" / "index.json"
        archive_info = json.loads(idx_path.read_text(encoding="utf-8"))["full_archive"]
        url = archive_info["url"]
        expected_sha256 = archive_info.get("sha256")
        cache_dir.mkdir(parents=True, exist_ok=True)
        gz = cache_dir / gz_name
        tmp = cache_dir / f"{gz_name}.part"
        print(f"Downloading {url} -> {gz} ...", flush=True)
        try:
            urllib.request.urlretrieve(url, tmp)
        except (urllib.error.URLError, OSError):
            curl = shutil.which("curl.exe") or shutil.which("curl")
            if not curl:
                raise
            subprocess.run([curl, "-fSL", "-o", str(tmp), url], check=True)
        if expected_sha256:
            h = hashlib.sha256()
            with open(tmp, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest().lower() != expected_sha256.lower():
                tmp.unlink(missing_ok=True)
                raise RuntimeError(f"SHA-256 mismatch for {gz_name}: got {h.hexdigest()}, expected {expected_sha256}")
        tmp.replace(gz)
    if gz and gz.exists():
        with gzip.open(gz, "rt", encoding="utf-8") as f:
            for line in f:
                if f'"{spot_name}"' not in line:
                    continue
                d = json.loads(line)
                if d.get("spot_id") == spot_name:
                    return d
    raise FileNotFoundError(
        f"Strategy for {spot_name} ({version}) not found locally. "
        f"Pass --download to fetch strategies-{version}.jsonl.gz from GitHub Releases."
    )
