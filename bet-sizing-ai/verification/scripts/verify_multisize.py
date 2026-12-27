#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify single-size vs. multi-size tree simplification cost in PioSOLVER 2/3.

For any spot in `verification/single_size_simplification_{flop,turn,river}.csv`,
reconstructs:
  1. The 5-size root tree (`[33%, 50%, 75%, 100%, all-in]` filtered to legal
     NLHE sizes), and
  2. The best single-size root tree (`best_single_size` from the CSV),
solves both in PioSOLVER via UPI using `methodology/trees.json`, and compares
the resulting simplification EV cost (`EV_multi - EV_best_single`, `% of pot`)
against the published CSV.

Can also export plain-text `.upi` scripts via `--export-upi <dir>` without
PioSOLVER installed.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from pio_common import (
    MULTI_SIZE_MENU,
    PioSession,
    build_range_vec,
    canonical_pio_hand_order,
    choose_scale,
    compute_legal_size_bounds,
    forced_remove_lines,
    format_tree_setup_upi,
    generate_pio_lines,
    load_multisize_csv_row,
    load_trees_spec,
    parse_size_token,
    resolve_spots,
)


def _legal_multisize_root(spot: dict) -> list[int | str]:
    pot = float(spot["pot"])
    actor = spot["actor"]
    last_bet = float(spot["last_bet"])
    stack_hero = float(spot["stacks"][actor])
    x_min, x_max, _ = compute_legal_size_bounds(pot, stack_hero, last_bet)
    legal: list[int | str] = [x for x in MULTI_SIZE_MENU if x_min <= x <= x_max]
    legal.append("allin")
    return legal


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify 1-size vs. 5-size simplification cost in PioSOLVER 2/3.")
    parser.add_argument("--pio", help="Path to PioSOLVER executable (e.g. C:\\PioSOLVER\\PioSOLVER3-pro.exe)")
    parser.add_argument("--repo-root", default=".", help="Path to bet-sizing-ai/ directory (default: .)")
    parser.add_argument("--spots", nargs="+", required=True, help="Spot IDs (e.g. flop_001 turn_001 river_001)")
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
            row = load_multisize_csv_row(repo_root, st, sid)
            best_tok = parse_size_token(row["best_single_size"])
            multi_root = _legal_multisize_root(spot)

            pot_bb = float(spot["pot"])
            eff_stack_bb = max(float(spot["stacks"]["oop"]), float(spot["stacks"]["ip"]))
            pot_in_play_bb = pot_bb + float(spot["last_bet"])
            scale = choose_scale(pot_bb, eff_stack_bb)
            acc_chips = (args.target_explo / 100.0) * pot_in_play_bb * scale

            for label, r_sizes in (
                ("multisize", multi_root),
                (f"best_single_{best_tok}", [best_tok]),
            ):
                lines = generate_pio_lines(spot, trees_spec, r_sizes, scale)
                cmds = format_tree_setup_upi(spot, hand_order, scale, lines)
                cmds += [
                    f"set_accuracy {acc_chips:.6f} chips",
                    f"go {args.max_steps} steps",
                    "wait_for_solver",
                    "calc_results",
                    "exit",
                ]
                dest = out_dir / f"{sid}_{label}.upi"
                dest.write_text("\n".join(cmds) + "\n", encoding="utf-8")
                print(
                    f"Wrote {dest} (street={st}, node={spot['node_type']}, actor={spot['actor']}, "
                    f"root_sizes={r_sizes}, lines={len(lines)}, scale={scale} chips/bb)"
                )
        return 0

    assert args.pio
    with PioSession([args.pio]) as pio:
        hand_order = pio.show_hand_order()
        for spot in selected:
            sid = spot["spot_id"]
            st = spot["street"]
            actor = spot["actor"]
            row = load_multisize_csv_row(repo_root, st, sid)
            best_tok = parse_size_token(row["best_single_size"])
            multi_root = _legal_multisize_root(spot)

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
                f"multi={multi_root}, best_single={best_tok}) ===",
                flush=True,
            )

            evs: dict[str, float] = {}
            skipped = False
            for key, r_sizes in (("multi", multi_root), ("single", [best_tok])):
                lines = generate_pio_lines(spot, trees_spec, r_sizes, scale)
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
                    fname = f"{sid}_multisize.upi" if key == "multi" else f"{sid}_best_single_{best_tok}.upi"
                    (out_dir / fname).write_text("\n".join(cmds) + "\n", encoding="utf-8")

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
                    print(f"  [skip] {key} est={est} MB > --max-ram-mb {args.max_ram_mb}", flush=True)
                    skipped = True
                    break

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
                evs[key] = ev_hero
                print(
                    f"  {key:6s} ({est:5d} MB, {dt:5.1f}s, Pio dEV={res['explo'] / pot_in_play_bb * 100:.4f}%): "
                    f"Hero EV={ev_hero:.5f}",
                    flush=True,
                )

            if not skipped and "multi" in evs and "single" in evs:
                pio_cost = max(0.0, (evs["multi"] - evs["single"]) / pot_in_play_bb * 100.0)
                g_multi = float(row["multi_size_ev"])
                g_single = float(row["best_single_ev"])
                g_cost = float(row["simplification_cost_pct"])
                print(
                    f"  -> Multi EV: GTO Genesis={g_multi:.5f}  Pio={evs['multi']:.5f} "
                    f"(diff={(evs['multi'] - g_multi) / pot_in_play_bb * 100:+.4f}% pot)\n"
                    f"  -> Best-1 EV: GTO Genesis={g_single:.5f}  Pio={evs['single']:.5f} "
                    f"(diff={(evs['single'] - g_single) / pot_in_play_bb * 100:+.4f}% pot)\n"
                    f"  -> Simplification Cost: GTO Genesis={g_cost:.4f}%  Pio={pio_cost:.4f}% "
                    f"(diff={pio_cost - g_cost:+.4f}% pot)",
                    flush=True,
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
