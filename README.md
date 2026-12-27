# ai-benchmarks
Methodology and benchmark results for AI features used in [GTO Genesis](https://gtogenesis.com).

## Solver Engine AI

Solver Engine AI powers real-time custom flop solves in GTO Genesis. All 1,000 spot definitions, per-spot results, and complete 1,000-spot flop strategy archives (for every release and the exact CFR reference) are published in [`solver-engine-ai/`](solver-engine-ai/) and [GitHub Releases](https://github.com/GTO-Genesis/ai-benchmarks/releases) for independent verification.

We also include results against PioSOLVER to verify the validity of our internal CFR engine used to grade Solver Engine AI, with scripts so you can reproduce everything yourself.

<img src="solver-engine-ai/benchmarks/nash_distance_comparison.png" alt="Solver Engine AI - Flop Nash Distance by Release" width="720">

See [`solver-engine-ai/`](solver-engine-ai/) for methodology, per-release tables, and downloads.

## Bet Sizing AI

Bet Sizing AI suggests optimal bet and raise sizes on Flop, Turn, and River in GTO Genesis. All 1,500 spot definitions (500 per street) and per-spot results are published in [`bet-sizing-ai/`](bet-sizing-ai/) for independent verification.

The same exact CFR engine verified against PioSOLVER in [`solver-engine-ai/verification/`](solver-engine-ai/verification/) is used to grade Bet Sizing AI. We also include a single-size vs. multi-size tree study, a convergence audit, and scripts so you can reproduce any spot yourself.

<img src="bet-sizing-ai/benchmarks/flop/ev_loss_breakdown_comparison.png" alt="Bet Sizing AI - Flop EV Loss Breakdown (v1 vs. v2)" width="720">

See [`bet-sizing-ai/`](bet-sizing-ai/) for Flop, Turn, and River plots, methodology, per-release tables, and verification scripts.

## Try It Yourself & External Checks

You can run a free custom `QsTs7h` flop solve at [gtogenesis.com/try-ai-solver](https://gtogenesis.com/try-ai-solver). All spot definitions, per-spot results, strategy archives, and PioSOLVER verification scripts in this repository are published so anyone can verify the numbers independently. We welcome third-party reproductions and critical findings via [GitHub issues](https://github.com/GTO-Genesis/ai-benchmarks/issues) or pull requests.

## License

This repository uses two licenses, split by file type.

- **Data and documentation** (CSV, JSON, Markdown and all other non-code files) are licensed under [Creative Commons Attribution 4.0 International](LICENSE) (CC BY 4.0). You may copy, share and adapt them, including commercially, as long as you credit GTO Genesis with a link to https://gtogenesis.com, link to this repository, and say whether you changed anything.
- **Code** (scripts such as `.py` and `.sh` files) is licensed under the [MIT License](LICENSE-CODE). Each script carries the header `SPDX-License-Identifier: MIT`.

Suggested credit for data: "GTO Genesis (https://gtogenesis.com), AI benchmarks, https://github.com/GTO-Genesis/ai-benchmarks, CC BY 4.0".

Copyright (c) 2026 GTO Genesis Ltd.
