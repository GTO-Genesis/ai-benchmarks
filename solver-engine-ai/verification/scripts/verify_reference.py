#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify GTO Genesis exact reference solves against PioSOLVER 2/3.

Reconstructs any spot from `methodology/spots.json` in PioSOLVER via UPI,
solves it to the configured accuracy, and compares OOP & IP reference EVs
against `benchmarks/reference/results.csv`.

Can also export plain-text `.upi` setup scripts via `--export-upi <dir>` so
you can inspect or run them directly in PioSOLVER without this wrapper.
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
    format_tree_setup_upi,
    generate_pio_lines,
    load_csv_row,
    resolve_spots,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify GTO Genesis reference EVs in PioSOLVER 2/3.")
    parser.add_argument("--pio", help="Path to PioSOLVER executable (e.g. C:\\PioSOLVER\\PioSOLVER3-pro.exe)")
    parser.add_argument("--repo-root", default=".", help="Path to solver-engine-ai/ directory (default: .)")
    parser.add_argument("--spots", nargs="+", required=True, help="Spot names (e.g. p2_8max_245) or 0-based IDs")
    parser.add_argument("--ref-dev", type=float, default=0.02, help="Target exploitability in %% of pot (default: 0.02)")
    parser.add_argument("--max-steps", type=int, default=1500, help="Max CFR steps (default: 1500)")
    parser.add_argument("--max-ram-mb", type=int, default=None, help="Skip trees larger than this estimate (MB)")
    parser.add_argument("--export-upi", help="Write raw .upi script(s) to this directory (no --pio required)")
    args = parser.parse_args()

    if not args.pio and not args.export_upi:
        raise SystemExit("Provide --pio <exe> to run in PioSOLVER, or --export-upi <dir> to write raw .upi scripts.")

    repo_root = Path(args.repo_root).resolve()
    selected = resolve_spots(repo_root, args.spots)

    if args.export_upi and not args.pio:
        out_dir = Path(args.export_upi)
        out_dir.mkdir(parents=True, exist_ok=True)
        hand_order = canonical_pio_hand_order()
        for spot in selected:
            scale = choose_scale(float(spot["pot"]), float(spot["effective_stack"]))
            pot_c = int(round(float(spot["pot"]) * scale))
            lines, _ = generate_pio_lines(spot, scale)
            iso_flop = 0 if ("oop_range" in spot or "ip_range" in spot) else 1
            cmds = format_tree_setup_upi(spot, hand_order, scale, iso_flop, lines)
            cmds += [
                f"set_accuracy {(args.ref_dev / 100.0) * pot_c:.6f} chips",
                f"go {args.max_steps} steps",
                "wait_for_solver",
                "calc_results",
                "exit",
            ]
            dest = out_dir / f"{spot['name']}_ref.upi"
            dest.write_text("\n".join(cmds) + "\n", encoding="utf-8")
            print(f"Wrote {dest} (scale={scale} chips/bb; divide Pio EVs by {scale} to get bb)")
        return 0

    assert args.pio
    with PioSession([args.pio]) as pio:
        hand_order = pio.show_hand_order()
        for spot in selected:
            pot_bb = float(spot["pot"])
            stack_bb = float(spot["effective_stack"])
            rake_pct = float(spot["rake_pct"])
            rake_cap = float(spot["rake_cap"])
            scale = choose_scale(pot_bb, stack_bb)
            pot_c = int(round(pot_bb * scale))
            stack_c = int(round(stack_bb * scale))
            cap_c = rake_cap * scale
            iso_flop = 0 if ("oop_range" in spot or "ip_range" in spot) else 1

            lines, _ = generate_pio_lines(spot, scale)
            if args.export_upi:
                out_dir = Path(args.export_upi)
                out_dir.mkdir(parents=True, exist_ok=True)
                cmds = format_tree_setup_upi(spot, hand_order, scale, iso_flop, lines)
                cmds += [
                    f"set_accuracy {(args.ref_dev / 100.0) * pot_c:.6f} chips",
                    f"go {args.max_steps} steps",
                    "wait_for_solver",
                    "calc_results",
                    "exit",
                ]
                (out_dir / f"{spot['name']}_ref.upi").write_text("\n".join(cmds) + "\n", encoding="utf-8")

            oop_vec = build_range_vec(spot, "oop", hand_order)
            ip_vec = build_range_vec(spot, "ip", hand_order)
            pio.cmd("free_tree", check_error=False)
            pio.cmd("set_threads 0")
            pio.cmd(f"set_isomorphism {iso_flop} 0")
            pio.cmd("set_info_freq 100")
            pio.cmd(f"set_board {spot['board']}")
            pio.cmd(f"set_pot 0 0 {pot_c}")
            pio.cmd(f"set_eff_stack {stack_c}")
            pio.cmd("set_range OOP " + " ".join(f"{x:.6g}" for x in oop_vec))
            pio.cmd("set_range IP " + " ".join(f"{x:.6g}" for x in ip_vec))
            pio.cmd("clear_lines")
            pio.cmd_batch(["add_line " + " ".join(str(x) for x in ln) for ln in lines])

            est = pio.estimate_schematic_tree_mb().get("v4_large", 0)
            if args.max_ram_mb and est > args.max_ram_mb:
                print(f"[skip] {spot['name']} est={est} MB > --max-ram-mb {args.max_ram_mb}", flush=True)
                continue

            t0 = time.monotonic()
            pio.cmd("build_tree")
            if rake_pct > 0.0:
                pio.cmd(f"set_rake {rake_pct / 100.0:.8g} {cap_c:.6g}")
            pio.cmd(f"set_accuracy {(args.ref_dev / 100.0) * pot_c:.6f} chips")
            pio.solve(f"{args.max_steps} steps", pot_chips=float(pot_c))
            ref = pio.calc_results(scale)
            dt = time.monotonic() - t0

            row = load_csv_row(repo_root, "v2", spot["name"])
            g_oop, g_ip = float(row["ref_ev_oop"]), float(row["ref_ev_ip"])
            print(
                f"{spot['name']} ({spot['board']}, est={est}MB, {dt:.1f}s, Pio dEV={ref['explo']/pot_bb*100:.4f}%):\n"
                f"  OOP EV: GTO Genesis={g_oop:.5f}  Pio={ref['ev_oop']:.5f}  diff={(ref['ev_oop']-g_oop)/pot_bb*100:+.4f}% pot\n"
                f"  IP  EV: GTO Genesis={g_ip:.5f}  Pio={ref['ev_ip']:.5f}  diff={(ref['ev_ip']-g_ip)/pot_bb*100:+.4f}% pot",
                flush=True,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
