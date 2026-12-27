#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Shared stdlib-only PioSOLVER 2/3 UPI helpers for GTO Genesis Bet Sizing AI benchmark verification.

Maps all Flop, Turn, and River spot geometries (`u_oop`, `u_ip`, `f_oop`, `f_ip`,
and `facing_raise` for both OOP and IP actors) onto exact PioSOLVER UPI trees
matching `methodology/trees.json`:

- `u_oop` (`actor=oop, last_bet=0`): root `r:0`, no forced prefix.
- `u_ip` (`actor=ip, last_bet=0`): forced prefix `[0]` (OOP checks at `r:0`),
  Hero acts at `r:0:c`.
- `f_ip` / `facing_raise` (`actor=ip, last_bet=b>0`): forced prefix `[b_c]`
  (OOP bets `b_c` at `r:0`), plus `remove_line 0` to prune PioSOLVER's
  auto-added `r:0:c` check branch; Hero acts at `r:0:b<b_c>`.
- `f_oop` / `facing_raise` (`actor=oop, last_bet=b>0`): forced prefix `[0, b_c]`
  (OOP checks at `r:0`, IP bets `b_c` at `r:0:c`), plus `remove_line 0 0` to
  prune PioSOLVER's auto-added `r:0:c:c` check branch; Hero acts at `r:0:c:b<b_c>`.

In every case Hero has invested 0 chips before Hero's decision node, so
`calc_results` returns Hero's exact decision-node EV directly (`ev_oop` when
`actor == "oop"`, `ev_ip` when `actor == "ip"`) with zero offset.
"""

from __future__ import annotations

import csv
import json
import math
import os
import re
import select
import subprocess
import time
from pathlib import Path
from typing import Any, Sequence

RANKS = "23456789TJQKA"
RANK_IDX = {r: i for i, r in enumerate(RANKS)}
FLOAT_EPS = 1e-5
PIO_MAX_CHIPS = 60000  # PioSOLVER requires pot & effective stack < 65535
STREETS = ("flop", "turn", "river")
STREET_TO_IDX = {"flop": 0, "turn": 1, "river": 2}
MULTI_SIZE_MENU = (33, 50, 75, 100)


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

    def __exit__(self, *_exc: object) -> None:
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
        pot_in_play_chips: float | None = None,
        plateau_below_pct: float = 0.05,
        plateau_min_delta_pct: float = 0.002,
        plateau_window: int = 3,
    ) -> str:
        go_cmd = f"go {go_arg}".strip()
        self._send_raw(go_cmd)
        self._send_raw("wait_for_solver")
        blocks: list[str] = []
        recent_explos: list[float] = []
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
            if pot_in_play_chips and not stopped_early:
                for ln in lines:
                    if ln.startswith("Exploitable for:"):
                        try:
                            explo_pct = float(ln.split(":")[1].strip()) / pot_in_play_chips * 100.0
                        except ValueError:
                            continue
                        recent_explos.append(explo_pct)
                        if len(recent_explos) > plateau_window:
                            oldest = recent_explos[-1 - plateau_window]
                            if explo_pct <= plateau_below_pct and (oldest - explo_pct) < plateau_min_delta_pct:
                                self._send_raw("stop")
                                stopped_early = True
                        break

    def show_hand_order(self) -> list[str]:
        hands = self.cmd("show_hand_order").strip().split()
        if len(hands) != 1326:
            raise PioUPIError(f"Expected 1326 combos from show_hand_order, got {len(hands)}")
        return hands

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
    """Choose the largest integer chips-per-bb scale keeping pot & stack <= 60,000."""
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


def build_range_vec(spot: dict[str, Any], side: str, hand_order: list[str]) -> list[float]:
    """Build 1326-element PioSOLVER range vector for 'oop' or 'ip' from spot['ranges']."""
    raw = spot["ranges"][side]
    combo_weights: dict[tuple[str, str], float] = {}
    class_weights: dict[str, float] = {}
    for k, v in raw.items():
        fv = float(v)
        if fv <= 0.0:
            continue
        if len(k) == 4:
            combo_weights[combo_key(k)] = fv
        else:
            class_weights[k] = fv
    if combo_weights and not class_weights:
        return [combo_weights.get(combo_key(h), 0.0) for h in hand_order]
    return [
        combo_weights.get(combo_key(h), class_weights.get(hand_class(h), 0.0))
        for h in hand_order
    ]


def compute_hero_spr(spot: dict[str, Any]) -> float:
    """Compute root Hero SPR matching methodology/trees.json profile selection."""
    actor = spot["actor"]
    opp = "ip" if actor == "oop" else "oop"
    hero_stack = float(spot["stacks"][actor])
    vil_stack = float(spot["stacks"][opp])
    pot = float(spot["pot"])
    last_bet = float(spot["last_bet"])
    allin = min(hero_stack, vil_stack + last_bet)
    return allin / (pot + last_bet)


def select_tree_profile(trees_spec: dict[str, Any], hero_spr: float) -> dict[str, Any]:
    """Select 'shallow', 'mid', or 'deep' profile from methodology/trees.json."""
    lo, hi = trees_spec["spr_thresholds"]
    if hero_spr < float(lo):
        name = "shallow"
    elif hero_spr < float(hi):
        name = "mid"
    else:
        name = "deep"
    return trees_spec["profiles"][name]


def compute_legal_size_bounds(pot: float, stack_hero: float, last_bet: float) -> tuple[int, int, float]:
    """Compute legal non-all-in integer size interval [x_min, x_max] and x_ai."""
    if last_bet <= 0.0:
        x_min = max(1, math.ceil(100.0 / pot - 1e-12))
        x_ai = 100.0 * stack_hero / pot
    else:
        denom = pot + 2.0 * last_bet
        x_min = max(
            math.ceil(100.0 * last_bet / denom - 1e-12),
            math.ceil(100.0 / denom - 1e-12),
        )
        x_ai = 100.0 * (stack_hero - last_bet) / denom
    x_max = math.floor(x_ai - 1.0 + 1e-12)
    return int(x_min), int(x_max), float(x_ai)


def parse_size_token(tok: str | int) -> int | str:
    """Normalize a size token ('reference', 'allin', or positive integer percentage)."""
    if isinstance(tok, int) and not isinstance(tok, bool):
        if tok <= 0:
            raise ValueError(f"Bet/raise size percentage must be > 0, got {tok}")
        return tok
    s = str(tok).strip().lower()
    if s in ("allin", "all-in", "ai"):
        return "allin"
    if s in ("reference", "ref", "check", "call"):
        return "reference"
    val = int(s.rstrip("%"))
    if val <= 0:
        raise ValueError(f"Bet/raise size percentage must be > 0, got {tok!r}")
    return val


def generate_pio_lines(
    spot: dict[str, Any],
    trees_spec: dict[str, Any],
    root_sizes: Sequence[int | str],
    scale: int,
) -> list[list[int]]:
    """Build exact PioSOLVER `add_line` sequences for a Flop, Turn, or River spot.

    `root_sizes` specifies the aggressive candidate action(s) offered to Hero at
    the root decision node (alongside check or fold/call):
      - `[]`: reference tree (Hero only checks or folds/calls at root)
      - `[50]` or `["allin"]`: single-size candidate tree
      - `[33, 50, 75, 100, "allin"]`: multi-size root tree
    """
    street = spot["street"]
    start_st = STREET_TO_IDX[street]
    pot_bb = float(spot["pot"])
    s_oop_bb = float(spot["stacks"]["oop"])
    s_ip_bb = float(spot["stacks"]["ip"])
    eff_stack_bb = max(s_oop_bb, s_ip_bb)
    last_bet_bb = float(spot["last_bet"])
    actor = spot["actor"]
    init_rc = int(spot["raise_count"])

    pot0 = pot_bb / eff_stack_bb
    last_bet0 = last_bet_bb / eff_stack_bb
    init_stacks = [s_oop_bb / eff_stack_bb, s_ip_bb / eff_stack_bb]
    bb = 1.0 / eff_stack_bb
    stack_chips = int(round(eff_stack_bb * scale))

    hero_spr = compute_hero_spr(spot)
    prof = select_tree_profile(trees_spec, hero_spr)
    flop_later_ai_commit = float(trees_spec.get("flop_later_street_allin_commit_threshold", 0.75))

    # Forced root prefix brings PioSOLVER (which always begins with OOP at r:0)
    # to the exact decision node (actor, last_bet, pot, stacks).
    if last_bet_bb <= 0.0:
        forced_prefix: list[int] = [] if actor == "oop" else [0]
    else:
        lb_c = int(round(last_bet_bb * scale))
        if lb_c <= 0 or lb_c >= stack_chips:
            raise ValueError(
                f"Spot {spot['spot_id']}: scaled last_bet_c={lb_c} outside (0, {stack_chips}) at scale={scale}"
            )
        forced_prefix = [lb_c] if actor == "ip" else [0, lb_c]

    parsed_root_sizes = [parse_size_token(t) for t in root_sizes if parse_size_token(t) != "reference"]
    all_lines: list[list[int]] = []

    def _street_sizes(st_idx: int, lb: float, rc: int) -> tuple[list[int], float | None]:
        # On Flop spots, Turn/River use later_street_* and flop_later_street_allin_commit_threshold.
        # On Turn and River spots, all streets use current_street_* with no commitment clamp.
        if start_st == 0 and st_idx > 0:
            ai_commit: float | None = flop_later_ai_commit
            if lb == 0.0:
                return list(prof["later_street_bet_pct"]), ai_commit
            if rc == 1:
                return list(prof["later_street_raise_pct"]), ai_commit
            return list(prof["later_street_reraise_pct"]), ai_commit
        if lb == 0.0:
            return list(prof["current_street_bet_pct"]), None
        if rc == 1:
            return list(prof["current_street_raise_pct"]), None
        return list(prof["current_street_reraise_pct"]), None

    def rec(
        street_idx: int,
        hero: str,
        stacks: list[float],
        pot: float,
        last_bet: float,
        raise_count: int,
        pio_seq: list[int],
        is_root: bool,
    ) -> None:
        h_idx = 0 if hero == "oop" else 1
        opp = "ip" if hero == "oop" else "oop"
        hero_stack = stacks[h_idx]

        # Passive branch: check (when last_bet == 0) or call (when last_bet > 0; fold is auto-added by Pio)
        if last_bet == 0.0:
            cum = pio_seq[-1] if pio_seq else 0
            next_seq = pio_seq + [cum]
            if hero == "oop":
                rec(street_idx, "ip", list(stacks), pot, 0.0, raise_count, next_seq, False)
            else:
                if street_idx == 2:
                    all_lines.append(next_seq)
                else:
                    rec(street_idx + 1, "oop", list(stacks), pot, 0.0, 0, next_seq, False)
        else:
            new_stacks = list(stacks)
            new_stacks[h_idx] -= last_bet
            new_pot = pot + 2.0 * last_bet
            cum = pio_seq[-1]
            next_seq = pio_seq + [cum]
            if street_idx == 2 or abs(last_bet - hero_stack) <= FLOAT_EPS:
                all_lines.append(next_seq)
            else:
                rec(street_idx + 1, "oop", new_stacks, new_pot, 0.0, 0, next_seq, False)

        if last_bet >= hero_stack - FLOAT_EPS:
            return

        actions_to_take: list[tuple[float, bool]] = []  # (bet_size_norm, is_allin)
        if is_root:
            all_in_added = False
            for tok in parsed_root_sizes:
                if tok == "allin":
                    if not all_in_added:
                        all_in_added = True
                        actions_to_take.append((hero_stack, True))
                    continue
                pct = int(tok)
                bet_size = last_bet + (pct / 100.0) * (pot + 2.0 * last_bet)
                if bet_size >= hero_stack - FLOAT_EPS:
                    if not all_in_added:
                        all_in_added = True
                        actions_to_take.append((hero_stack, True))
                    continue
                actions_to_take.append((bet_size, False))
        else:
            sizes, ai_commit = _street_sizes(street_idx, last_bet, raise_count)
            all_in_added = False
            for pct in sizes:
                bet_size = last_bet + (pct / 100.0) * (pot + 2.0 * last_bet)
                if ai_commit is not None and bet_size < hero_stack - FLOAT_EPS:
                    committed_after = (1.0 - hero_stack) + bet_size
                    if committed_after >= ai_commit:
                        bet_size = hero_stack
                if bet_size >= hero_stack - FLOAT_EPS:
                    if all_in_added:
                        continue
                    all_in_added = True
                    actions_to_take.append((hero_stack, True))
                    continue
                if bet_size < last_bet + bb:
                    continue
                actions_to_take.append((bet_size, False))
            if not all_in_added:
                actions_to_take.append((hero_stack, True))

        prev_cum = pio_seq[-1] if pio_seq else 0
        seen_cum: set[int] = set()
        for bet_size, is_allin in actions_to_take:
            new_stacks = list(stacks)
            new_stacks[h_idx] -= bet_size
            new_pot = pot + 2.0 * last_bet
            new_last_bet = bet_size - last_bet
            if is_allin or abs(bet_size - hero_stack) <= FLOAT_EPS:
                cum = stack_chips
            else:
                cum = int(round((1.0 - new_stacks[h_idx]) * eff_stack_bb * scale))
                if cum <= prev_cum:
                    cum = prev_cum + 1
                if cum > stack_chips:
                    cum = stack_chips
            if cum in seen_cum:
                continue
            seen_cum.add(cum)
            rec(
                street_idx,
                opp,
                new_stacks,
                new_pot,
                new_last_bet,
                raise_count + 1,
                pio_seq + [cum],
                False,
            )

    rec(start_st, actor, init_stacks, pot0, last_bet0, init_rc, list(forced_prefix), True)
    uniq = list(dict.fromkeys(tuple(x) for x in all_lines))
    return [list(x) for x in uniq]


def forced_remove_lines(spot: dict[str, Any]) -> list[str]:
    """Return PioSOLVER `remove_line` commands needed to force Villain's opening bet.

    PioSOLVER automatically inserts passive check branches (`r:0:c` and `r:0:c:c`)
    whenever an `add_line` starts with a bet. Removing the unused check line makes
    Villain's forced prefix a true single-child node before Hero's decision.
    """
    if float(spot["last_bet"]) <= 0.0:
        return []
    return ["remove_line 0"] if spot["actor"] == "ip" else ["remove_line 0 0"]


def format_tree_setup_upi(
    spot: dict[str, Any],
    hand_order: list[str],
    scale: int,
    lines: list[list[int]],
) -> list[str]:
    """Format full PioSOLVER UPI tree setup commands (always set_isomorphism 0 0 for combo ranges)."""
    pot_bb = float(spot["pot"])
    eff_stack_bb = max(float(spot["stacks"]["oop"]), float(spot["stacks"]["ip"]))
    pot_c = int(round(pot_bb * scale))
    stack_c = int(round(eff_stack_bb * scale))
    rake_pct = float(spot["rake_pct"])  # 0-100 scale in spots_{street}.json
    rake_cap = spot["rake_cap"]

    oop_vec = build_range_vec(spot, "oop", hand_order)
    ip_vec = build_range_vec(spot, "ip", hand_order)

    cmds = [
        "set_end_string END",
        "set_threads 0",
        "set_isomorphism 0 0",
        "set_info_freq 100",
        f"set_board {spot['board']}",
        f"set_pot 0 0 {pot_c}",
        f"set_eff_stack {stack_c}",
        "set_range OOP " + " ".join(f"{x:.6g}" for x in oop_vec),
        "set_range IP " + " ".join(f"{x:.6g}" for x in ip_vec),
        "clear_lines",
        *["add_line " + " ".join(str(x) for x in ln) for ln in lines],
        *forced_remove_lines(spot),
        "build_tree",
    ]
    if rake_pct > 0.0:
        if rake_cap is None:
            # Uncapped raked spot: pass a cap larger than any reachable pot (cap=0 disables rake in Pio)
            cap_c = float(pot_c + 2 * stack_c)
        else:
            cap_c = float(rake_cap) * scale
        cmds.append(f"set_rake {rake_pct / 100.0:.8g} {cap_c:.6g}")
    return cmds


def load_trees_spec(repo_root: Path) -> dict[str, Any]:
    return json.loads((repo_root / "methodology" / "trees.json").read_text(encoding="utf-8"))


def resolve_spots(repo_root: Path, tokens: Sequence[str]) -> list[dict[str, Any]]:
    """Resolve spot IDs (e.g. flop_001, turn_005, river_017) across all three streets."""
    by_id: dict[str, dict[str, Any]] = {}
    for st in STREETS:
        p = repo_root / "methodology" / f"spots_{st}.json"
        if not p.exists():
            continue
        for sp in json.loads(p.read_text(encoding="utf-8")):
            by_id[sp["spot_id"]] = sp
    out: list[dict[str, Any]] = []
    for tok in tokens:
        if tok not in by_id:
            raise SystemExit(f"Unknown spot_id: {tok!r} (expected e.g. flop_001, turn_005, river_017)")
        out.append(by_id[tok])
    return out


def load_release_csv_row(repo_root: Path, street: str, version: str, spot_id: str) -> dict[str, str]:
    p = repo_root / "benchmarks" / street / version / "results.csv"
    with open(p, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["spot_id"] == spot_id:
                return row
    raise KeyError(f"Spot {spot_id} not found in {p}")


def load_multisize_csv_row(repo_root: Path, street: str, spot_id: str) -> dict[str, str]:
    p = repo_root / "verification" / f"single_size_simplification_{street}.csv"
    with open(p, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["spot_id"] == spot_id:
                return row
    raise KeyError(f"Spot {spot_id} not found in {p}")
