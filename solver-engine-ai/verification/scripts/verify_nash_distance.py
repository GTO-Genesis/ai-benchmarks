#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify GTO Genesis node-locked flop Nash Distance (exploitability) in PioSOLVER 2/3.

Reconstructs any spot from `methodology/spots.json`, solves the exact reference
(once per spot), then node-locks OOP's and IP's published AI flop strategies
(`v1`, `v1.1`, `v2`) in PioSOLVER with isomorphism disabled (`set_isomorphism 0 0`)
and compares locked EVs and Nash Distance against `benchmarks/<version>/results.csv`.

Pass `--export-upi <dir>` alongside `--pio` to also write plain-text `.upi`
scripts containing the exact `set_strategy` + `lock_node` commands.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from pio_common import (
    PioSession,
    build_lock_commands,
    build_range_vec,
    choose_scale,
    format_tree_setup_upi,
    generate_pio_lines,
    load_csv_row,
    load_strategy_artifact,
    resolve_spots,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify GTO Genesis flop Nash Distance in PioSOLVER 2/3.")
    parser.add_argument("--pio", required=True, help="Path to PioSOLVER executable (e.g. C:\\PioSOLVER\\PioSOLVER3-pro.exe)")
    parser.add_argument("--repo-root", default=".", help="Path to solver-engine-ai/ directory (default: .)")
    parser.add_argument("--cache-dir", default=".pio-cache", help="Cache directory for downloaded strategy archives")
    parser.add_argument("--download", action="store_true", help="Auto-download strategies-<version>.jsonl.gz from GitHub Releases")
    parser.add_argument("--spots", nargs="+", required=True, help="Spot names (e.g. p2_8max_245) or 0-based IDs")
    parser.add_argument("--versions", nargs="+", default=["v2"], choices=["v1", "v1.1", "v2"], help="Model releases to verify")
    parser.add_argument("--ref-dev", type=float, default=0.02, help="Reference target dEV in %% of pot (default: 0.02)")
    parser.add_argument("--lock-dev", type=float, default=0.05, help="Locked solve target dEV in %% of pot (default: 0.05)")
    parser.add_argument("--ref-max-steps", type=int, default=1500, help="Max CFR steps for reference solve (default: 1500)")
    parser.add_argument("--lock-max-steps", type=int, default=1200, help="Max CFR steps for locked solves (default: 1200)")
    parser.add_argument("--max-ram-mb", type=int, default=None, help="Skip trees larger than this estimate (MB)")
    parser.add_argument("--export-upi", help="Optional directory to also write raw locked .upi scripts")
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()
    cache_dir = Path(args.cache_dir)
    selected = resolve_spots(repo_root, args.spots)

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

            lines, flop_path_map = generate_pio_lines(spot, scale)
            oop_vec = build_range_vec(spot, "oop", hand_order)
            ip_vec = build_range_vec(spot, "ip", hand_order)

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

            est = pio.estimate_schematic_tree_mb().get("v4_large", 0)
            if args.max_ram_mb and est > args.max_ram_mb:
                print(f"[skip] {spot['name']} est={est} MB > --max-ram-mb {args.max_ram_mb}", flush=True)
                continue

            print(f"\n=== {spot['name']} ({spot['board']}, pot={pot_bb}, stack={stack_bb}, rake={rake_pct}%/{rake_cap}, est={est} MB) ===", flush=True)

            def rebuild(iso_flop: int) -> None:
                pio.cmd("free_tree", check_error=False)
                pio.cmd(f"set_isomorphism {iso_flop} 0")
                pio.cmd("build_tree")
                if rake_pct > 0.0:
                    pio.cmd(f"set_rake {rake_pct / 100.0:.8g} {cap_c:.6g}")

            # 1. Exact Reference solve
            ref_iso = 0 if ("oop_range" in spot or "ip_range" in spot) else 1
            rebuild(ref_iso)
            t0 = time.monotonic()
            pio.cmd(f"set_accuracy {(args.ref_dev / 100.0) * pot_c:.6f} chips")
            pio.solve(f"{args.ref_max_steps} steps", pot_chips=float(pot_c))
            ref = pio.calc_results(scale)
            print(f"  Pio REF ({time.monotonic()-t0:.1f}s): EV=({ref['ev_oop']:.5f}, {ref['ev_ip']:.5f}) dEV={ref['explo']/pot_bb*100:.4f}%", flush=True)

            # 2. Node-locked solves per release
            for ver in args.versions:
                art = load_strategy_artifact(spot["name"], ver, repo_root, cache_dir, args.download)
                row = load_csv_row(repo_root, ver, spot["name"])

                # Lock OOP
                rebuild(0)
                oop_lock_cmds = build_lock_commands(pio, art, flop_path_map, hand_order, "OOP")
                for c in oop_lock_cmds:
                    pio.cmd(c)
                t0 = time.monotonic()
                pio.cmd(f"set_accuracy {(args.lock_dev / 100.0) * pot_c:.6f} chips")
                pio.solve(f"{args.lock_max_steps} steps", pot_chips=float(pot_c))
                lo = pio.calc_results(scale)
                t_oop = time.monotonic() - t0

                # Lock IP
                rebuild(0)
                ip_lock_cmds = build_lock_commands(pio, art, flop_path_map, hand_order, "IP")
                for c in ip_lock_cmds:
                    pio.cmd(c)
                t0 = time.monotonic()
                pio.cmd(f"set_accuracy {(args.lock_dev / 100.0) * pot_c:.6f} chips")
                pio.solve(f"{args.lock_max_steps} steps", pot_chips=float(pot_c))
                li = pio.calc_results(scale)
                t_ip = time.monotonic() - t0

                if args.export_upi:
                    out_dir = Path(args.export_upi)
                    out_dir.mkdir(parents=True, exist_ok=True)
                    base_upi = format_tree_setup_upi(spot, hand_order, scale, 0, lines)
                    tail = [
                        f"set_accuracy {(args.lock_dev / 100.0) * pot_c:.6f} chips",
                        f"go {args.lock_max_steps} steps",
                        "wait_for_solver",
                        "calc_results",
                        "exit",
                    ]
                    (out_dir / f"{spot['name']}_{ver}_lock_oop.upi").write_text(
                        "\n".join(base_upi + oop_lock_cmds + tail) + "\n", encoding="utf-8"
                    )
                    (out_dir / f"{spot['name']}_{ver}_lock_ip.upi").write_text(
                        "\n".join(base_upi + ip_lock_cmds + tail) + "\n", encoding="utf-8"
                    )

                nd_oop = (ref["ev_oop"] - lo["ev_oop"]) / pot_bb * 100.0
                nd_ip = (ref["ev_ip"] - li["ev_ip"]) / pot_bb * 100.0
                nd_mean = (nd_oop + nd_ip) / 2.0
                g_oop = float(row["oop_nash_distance_pct"])
                g_ip = float(row["ip_nash_distance_pct"])
                g_mean = float(row["mean_nash_distance_pct"])
                print(
                    f"  {ver:4s} ({t_oop:.1f}s + {t_ip:.1f}s):\n"
                    f"    OOP ND:  GTO Genesis={g_oop:.4f}%  Pio={nd_oop:.4f}%  (diff={nd_oop-g_oop:+.4f}%)\n"
                    f"    IP  ND:  GTO Genesis={g_ip:.4f}%  Pio={nd_ip:.4f}%  (diff={nd_ip-g_ip:+.4f}%)\n"
                    f"    Mean ND: GTO Genesis={g_mean:.4f}%  Pio={nd_mean:.4f}%  (diff={nd_mean-g_mean:+.4f}%)",
                    flush=True,
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
