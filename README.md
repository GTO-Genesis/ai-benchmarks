# ai-benchmarks
Methodology and benchmark results for AI features used in [GTO Genesis](https://gtogenesis.com).

## Solver Engine AI

Solver Engine AI powers real-time custom flop solves in GTO Genesis. All 1,000 spot definitions, per-spot results, and complete 1,000-spot flop strategy archives (for every release and the exact CFR reference) are published in [`solver-engine-ai/`](solver-engine-ai/) and [GitHub Releases](https://github.com/GTO-Genesis/ai-benchmarks/releases) for independent verification.

We also include results against PioSolver to verify the validity of our internal CFR engine used to grade Solver Engine AI, with scripts so you can reproduce everything yourself.

![Solver Engine AI - Flop Nash Distance by Release](solver-engine-ai/benchmarks/nash_distance_comparison.png)

See [`solver-engine-ai/`](solver-engine-ai/) for methodology, per-release tables, and downloads.

## License

This repository uses two licenses, split by file type.

- **Data and documentation** (CSV, JSON, Markdown and all other non-code files) are licensed under [Creative Commons Attribution 4.0 International](LICENSE) (CC BY 4.0). You may copy, share and adapt them, including commercially, as long as you credit GTO Genesis with a link to https://gtogenesis.com, link to this repository, and say whether you changed anything.
- **Code** (scripts such as `.py` and `.sh` files) is licensed under the [MIT License](LICENSE-CODE). Each script carries the header `SPDX-License-Identifier: MIT`.

Suggested credit for data: "GTO Genesis (https://gtogenesis.com), AI benchmarks, https://github.com/GTO-Genesis/ai-benchmarks, CC BY 4.0".

Copyright (c) 2026 GTO Genesis Ltd.
