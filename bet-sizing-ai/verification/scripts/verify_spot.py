#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify GTO Genesis Bet Sizing AI candidate-size exact CFR solves in PioSOLVER 2/3.

Reconstructs any spot from `methodology/spots_{flop,turn,river}.json` using the
static SPR-keyed continuation trees in `methodology/trees.json`, solves each
requested candidate size in PioSOLVER via UPI, and compares Hero EVs against
`benchmarks/{street}/{version}/results.csv`.

Can also export plain-text `.upi` scripts via `--export-upi <dir>` without
PioSOLVER installed.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from pio_common import (
    PioSession,
    build_range_vec,
    canonical_pio_hand_order,
    choose_scale,
    forced_remove_lines,
    format_tree_setup_upi,
    generate_pio_lines,
    load_release_csv_row,
    load_trees_spec,
    parse_size_token,
    resolve_spots,
)


def _size_file_tag(tok: int | str) -> str:
    if tok == "reference":
        return "ref"
    if tok == "allin":
        return "allin"
    return f"s{tok}"


def _resolve_candidate_sizes(
    spot: dict,
    row: dict[str, str] | None,
    explicit_sizes: list[str] | None,
    all_sizes: bool,
) -> list[int | str]:
    if explicit_sizes:
        return list(dict.fromkeys(parse_size_token(s) for s in explicit_sizes))
    if all_sizes:
        return [int(x) for x in spot["menu_sizes"]] + ["allin"]
    if row is not None:
        return list(dict.fromkeys([parse_size_token(row["best_true_size"]), parse_size_token(row["pick_size"])]))
    return [int(spot["menu_sizes"][0]), "allin"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Bet Sizing AI candidate-size EVs in PioSOLVER 2/3.")
    parser.add_argument("--pio", help="Path to PioSOLVER executable (e.g. C:\\PioSOLVER\\PioSOLVER3-pro.exe)")
    parser.add_argument("--repo-root", default=".", help="Path to bet-sizing-ai/ directory (default: .)")
    parser.add_argument("--spots", nargs="+", required=True, help="Spot IDs (e.g. flop_001 turn_005 river_017)")
    parser.add_argument("--version", default="v2", choices=["v1", "v2"], help="Release CSV to compare against (default: v2)")
    parser.add_argument("--sizes", nargs="+", default=None, help="Candidate sizes to verify (e.g. 33 50 allin reference)")
    parser.add_argument("--all-sizes", action="store_true", help="Verify every size in the spot's candidate menu")
    parser.add_argument("--target-explo", type=float, default=0.02, help="Target exploitability in %% of pot_in_play (default: 0.02)")
    parser.add_argument("--max-steps", type=int, default=2000, help="Max CFR steps (default: 2000)")
    parser.add_argument("--max-ram-mb", type=int, default=None, help="Skip trees larger than this estimate (MB)")
    parser.add_argument("--export-upi", help="Write raw .upi script(s) to this directory (no --pio required)")
    args = parser.parse_args()

    if not args.pio and not args.export_upi:
        raise SystemExit("Provide --pio <exe> to run in PioSOLVER, or --export-upi <dir> to write raw .upi scripts.")

    repo_root = Path(args.repo_root).resolve()
    trees_spec = load_trees_spec(repo_root)
    selected = resolve_spots(repo_root, args.spots)

    if args.export_upi and not args.pio:
        out_dir = Path(args.export_upi)
        out_dir.mkdir(parents=True, exist_ok=True)
        hand_order = canonical_pio_hand_order()
        for spot in selected:
            sid = spot["spot_id"]
            st = spot["street"]
            try:
                row = load_release_csv_row(repo_root, st, args.version, sid)
            except (FileNotFoundError, KeyError):
                row = None
            sizes = _resolve_candidate_sizes(spot, row, args.sizes, args.all_sizes)
            pot_bb = float(spot["pot"])
            eff_stack_bb = max(float(spot["stacks"]["oop"]), float(spot["stacks"]["ip"]))
            pot_in_play_bb = pot_bb + float(spot["last_bet"])
            scale = choose_scale(pot_bb, eff_stack_bb)
            acc_chips = (args.target_explo / 100.0) * pot_in_play_bb * scale

            for tok in sizes:
                root_sizes = [] if tok == "reference" else [tok]
                lines = generate_pio_lines(spot, trees_spec, root_sizes, scale)
                cmds = format_tree_setup_upi(spot, hand_order, scale, lines)
                cmds += [
                    f"set_accuracy {acc_chips:.6f} chips",
                    f"go {args.max_steps} steps",
                    "wait_for_solver",
                    "calc_results",
                    "exit",
                ]
                dest = out_dir / f"{sid}_{_size_file_tag(tok)}.upi"
                dest.write_text("\n".join(cmds) + "\n", encoding="utf-8")
                print(
                    f"Wrote {dest} (street={st}, node={spot['node_type']}, actor={spot['actor']}, "
                    f"size={tok}, lines={len(lines)}, scale={scale} chips/bb)"
                )
        return 0

    assert args.pio
    with PioSession([args.pio]) as pio:
        hand_order = pio.show_hand_order()
        for spot in selected:
            sid = spot["spot_id"]
            st = spot["street"]
            actor = spot["actor"]
            row = load_release_csv_row(repo_root, st, args.version, sid)
            sizes = _resolve_candidate_sizes(spot, row, args.sizes, args.all_sizes)

            pot_bb = float(spot["pot"])
            eff_stack_bb = max(float(spot["stacks"]["oop"]), float(spot["stacks"]["ip"]))
            pot_in_play_bb = pot_bb + float(spot["last_bet"])
            rake_pct = float(spot["rake_pct"])
            rake_cap = spot["rake_cap"]
            scale = choose_scale(pot_bb, eff_stack_bb)
            pot_c = int(round(pot_bb * scale))
            stack_c = int(round(eff_stack_bb * scale))
            pot_in_play_c = pot_in_play_bb * scale
            acc_chips = (args.target_explo / 100.0) * pot_in_play_c

            oop_vec = build_range_vec(spot, "oop", hand_order)
            ip_vec = build_range_vec(spot, "ip", hand_order)

            print(
                f"\n=== {sid} ({st}, {spot['board']}, {spot['node_type']}, actor={actor}, "
                f"pot={pot_bb}, last_bet={spot['last_bet']}, stack={eff_stack_bb}, "
                f"rake={rake_pct}%/{rake_cap}) ===",
                flush=True,
            )

            solved_ev: dict[str, float] = {}
            for tok in sizes:
                root_sizes = [] if tok == "reference" else [tok]
                lines = generate_pio_lines(spot, trees_spec, root_sizes, scale)
                if args.export_upi:
                    out_dir = Path(args.export_upi)
                    out_dir.mkdir(parents=True, exist_ok=True)
                    cmds = format_tree_setup_upi(spot, hand_order, scale, lines)
                    cmds += [
                        f"set_accuracy {acc_chips:.6f} chips",
                        f"go {args.max_steps} steps",
                        "wait_for_solver",
                        "calc_results",
                        "exit",
                    ]
                    (out_dir / f"{sid}_{_size_file_tag(tok)}.upi").write_text("\n".join(cmds) + "\n", encoding="utf-8")

                pio.cmd("free_tree", check_error=False)
                pio.cmd("set_threads 0")
                pio.cmd("set_isomorphism 0 0")
                pio.cmd("set_info_freq 100")
                pio.cmd(f"set_board {spot['board']}")
                pio.cmd(f"set_pot 0 0 {pot_c}")
                pio.cmd(f"set_eff_stack {stack_c}")
                pio.cmd("set_range OOP " + " ".join(f"{x:.6g}" for x in oop_vec))
                pio.cmd("set_range IP " + " ".join(f"{x:.6g}" for x in ip_vec))
                pio.cmd("clear_lines")
                pio.cmd_batch(["add_line " + " ".join(str(x) for x in ln) for ln in lines])
                for rm_cmd in forced_remove_lines(spot):
                    pio.cmd(rm_cmd)

                est = pio.estimate_schematic_tree_mb().get("v4_large", 0)
                if args.max_ram_mb and est > args.max_ram_mb:
                    print(f"  [skip] size={tok} est={est} MB > --max-ram-mb {args.max_ram_mb}", flush=True)
                    continue

                t0 = time.monotonic()
                pio.cmd("build_tree")
                if rake_pct > 0.0:
                    cap_c = float(pot_c + 2 * stack_c) if rake_cap is None else float(rake_cap) * scale
                    pio.cmd(f"set_rake {rake_pct / 100.0:.8g} {cap_c:.6g}")
                pio.cmd(f"set_accuracy {acc_chips:.6f} chips")
                pio.solve(f"{args.max_steps} steps", pot_in_play_chips=pot_in_play_c)
                res = pio.calc_results(scale)
                dt = time.monotonic() - t0
                ev_hero = res["ev_oop"] if actor == "oop" else res["ev_ip"]
                solved_ev[str(tok)] = ev_hero

                ref_note = ""
                if str(tok) == row["best_true_size"]:
                    g_ev = float(row["best_size_ev"])
                    ref_note = f" | GTO Genesis best={g_ev:.5f} (diff={(ev_hero - g_ev) / pot_in_play_bb * 100:+.4f}% pot)"
                elif str(tok) == row["pick_size"]:
                    g_ev = float(row["picked_size_ev"])
                    ref_note = f" | GTO Genesis {args.version}_pick={g_ev:.5f} (diff={(ev_hero - g_ev) / pot_in_play_bb * 100:+.4f}% pot)"

                print(
                    f"  size={str(tok):>9s} ({est:5d} MB, {dt:5.1f}s, Pio dEV={res['explo'] / pot_in_play_bb * 100:.4f}%): "
                    f"Hero EV={ev_hero:.5f}{ref_note}",
                    flush=True,
                )

            best_k = row["best_true_size"]
            pick_k = row["pick_size"]
            if best_k in solved_ev and pick_k in solved_ev:
                pio_lost = max(0.0, (solved_ev[best_k] - solved_ev[pick_k]) / pot_in_play_bb * 100.0)
                g_lost = float(row["ev_lost_pct"])
                print(
                    f"  -> {args.version} EV Lost (best={best_k}, pick={pick_k}): "
                    f"GTO Genesis={g_lost:.4f}%  Pio={pio_lost:.4f}%  (diff={pio_lost - g_lost:+.4f}% pot)",
                    flush=True,
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
