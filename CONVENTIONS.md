# rustyfarian Conventions

Shared conventions for the rustyfarian repos: bench, knob, network, peripherals, power, rgb-clock, ws2812.
One file per topic under [`conventions/`](conventions/); the `family-resemblance` skill checks a repo against them (`/family-resemblance <topic>`).
The family focuses on ESP32-family chips; AVR and STM32 are optional platforms, and no check fails a repo for leaving them out.

| Topic | File | Covers | Check IDs |
|:------|:-----|:-------|:----------|
| `card` | [conventions/card.md](conventions/card.md) | README skeleton, banner, badges, Family diagram, dual licence, GitHub metadata | `C01`–`C24` |
| `ci` | [conventions/ci.md](conventions/ci.md) | GitHub Actions: thin callers, setup actions, pins, jobs, example links, advisory ignores, Dependabot | `A01`–`A22` |
| `just` | [conventions/just.md](conventions/just.md) | Recipe contract: gates, `ci-<job>`, `act`, device recipes, example builds, shared scripts | `J01`–`J27` |
| `bench` | [conventions/bench.md](conventions/bench.md) | Bench checks: board catalogue, rigs, pin, reject patterns, prompts, MACs, pass record | `B01`–`B18` |
| `pogo` | [conventions/pogo.md](conventions/pogo.md) | Bench pogo set (I2C, 3V3, 5V) and button pin: pins per board, module rules, switched supply, charging dock | `P01`–`P07` |

- Each topic file carries `topic` and `version` frontmatter, a rules part, and a `## Checks` table (ID / Check / Applies to).
- Check IDs are stable and prefixed per topic, so a report row never names two rules.
- Change a rule in its topic file and bump that file's `version`; every repo picks it up on its next check.

How this repo itself is built, tested and released is in the [README](README.md).
