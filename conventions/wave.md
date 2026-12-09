---
topic: wave
version: 0.1.0
---

# Convention: Wave

Every rustyfarian repo builds against the same upstream stack and the same family crates, so a type that crosses a crate boundary is one type.
Checked by `rustyfarian-cli wave check` in CI (`just ci-wave`) and by the `family-resemblance` skill (`/family-resemblance wave`); this file is the single source of the rules, the wave files are the single source of the versions.

Draft: `version` stays below `1.0.0` until the family has run a few waves on these rules.

Why: rustyfarian-network 0.8.0 shipped requiring pennant `0.7` while the ws2812 crates required pennant `0.9`.
Cargo resolved both, `StatusLed` became two traits, and rustyfarian-rgb-clock, which combines the two repos, could not pass one to the other.

## Who It Applies To

- Rust types (`library`, `firmware`, [card.md](card.md#repo-types)); `python-tool` repos carry no wave.
- rustyfarian-ci owns the wave files and runs the canary.
- A repo is checked only for the wave crates and pins it uses; a repo without the ESP-IDF tier has no `ESP_IDF_VERSION` to compare.

## What a Wave Is

- A wave is one immutable set of versions that every repo must agree on, in one file: `conventions/waves/<name>.toml`.
- The **stack wave** is its `[toolchain]` and `[stack]` tables: the `esp` toolchain, ESP-IDF and its `--cfg` flags, esp-hal and its companion crates, embassy, the `esp-idf-*` crates, `embuild`, and the vocabulary crates `embedded-hal` and `rgb`.
- The **family wave** is its `[family]` and `[tools]` tables: every published family crate, and the rustyfarian-ci, -bench and -cli tags.
- Both live in one file, because a family crate release is built against exactly one stack.
- A value is a Cargo requirement: `"0.9"` names a semver line (`0.9.x`), `"=1.2.2"` an exact version.
- `[resolve] one-copy` lists the stack crates that must resolve to a single version; every `[family]` crate is added to it.
- A crate that upstream itself duplicates (`embedded-hal` 0.2 and 1.0, `embassy-sync`) stays out of `one-copy` and is still checked as a requirement.

## Family Values

The skill's helper reads this block.

```toml
[wave]
dir = "conventions/waves"                      # one <name>.toml per wave; the newest non-draft file is current
declare = "workspace.metadata.rustyfarian.wave" # in the root Cargo.toml; package.metadata in a single-package repo
pin_comment = "wave-pin:"                      # justifies an exact pin the wave does not make
changelog = '^Wave: `?(\d{4}-\d{2}[a-z]?)`?'   # first line under a release heading

# Release order: a repo releases after every repo of a lower rank that it depends on.
[[order]]
rank = 0
repos = ["rustyfarian-ci", "rustyfarian-bench", "rustyfarian-cli"]

[[order]]
rank = 1
repos = ["rustyfarian-ws2812", "rustyfarian-power", "rustyfarian-peripherals"]

[[order]]
rank = 2
repos = ["rustyfarian-network"]

[[order]]
rank = 3
repos = ["rustyfarian-knob"]

[[order]]
rank = 4
repos = ["rustyfarian-rgb-clock"]
```

## Name, Date and Life

- A wave is named after the month it opens, `YYYY-MM`; a second wave in that month adds a letter (`2026-12b`), so names sort by age.
- `[wave] date` is the day it opened; `previous` names the wave before it.
- `status` runs `draft` → `open` → `closed`.
- A `draft` may change; from `open` on, only `status` changes.
- Nothing releases on a `draft`: the release gate fails while the declared wave is one.
- A wave is `closed` when every repo in the order has released on it.
- A wave is also `closed` when a newer wave opens before a repo has released on it: that repo skips the wave and releases on the newer one.
- A skipped wave names the repos that skipped it, and the reason, in its header comment.
- The current wave is the newest file that is not a draft.
- A new wave is needed for a new `[toolchain]` or `[stack]` value, a new semver line of a `[family]` crate, or a new tool tag.
- A release inside a line (`0.9.0` → `0.9.1`) needs no wave.
- A new wave copies the previous file, changes the lines that move and names its reason in the header comment.

## Declaring a Wave

- The root `Cargo.toml` names the wave the repo is built against:

```toml
[workspace.metadata.rustyfarian]
wave = "2026-12"
```

- A repo is checked against the wave it declares, so opening a new wave turns no CI red.
- Being behind the current wave is a warning in CI and a failure at the release gate.
- A repo moves to a new wave in one change: the declaration, the requirements, the pins and the workflows together.

## Release Order

- Rank 0 tags the tools the wave names, before the wave opens; a wave file with a tool tag that does not exist stays a `draft`.
- Then the ranks release in order; repos of one rank release in any order.
- A repo moves to the new wave only when every family crate it requires is published in the wave's line.
- A release that puts another family crate's type in its public API on a new line is a breaking release of its own.
- The order follows the Family diagram in [card.md](card.md#family); a new edge there changes the rank here first.

## Rehearsal

A draft wave is test-driven across the family before anything is tagged or published.

- Each repo moves to the draft on a branch: the declaration, the requirements and the pins, with nothing released.
- The CLI runs from its branch (`cargo install --path` or `--git --branch`), so the draft may name a tool tag that is still to come.
- `just wave` on each branch checks the repo against the draft, which it now declares.
- The canary runs with every moving repo patched in: `wave canary --wave <name> --patch <crate>=<path>`, once per family crate that changes its line.
- A green patched canary shows the family as it will be after the round; a red one is fixed in the draft or on the branches, at no cost.
- The `wave` CI job stays red on those branches, because its pinned CLI binary does not exist yet; the rehearsal is local.
- The wave opens when every branch is green, the patched canary is green and rank 0 has tagged; then the ranks release in order.

## Requirements

- A requirement on a wave crate sits in the wave's line and asks for at least the wave's minimum: `"0.33.5"` in the wave rejects `"0.33"` and accepts `"0.33.7"`.
- Only caret requirements (`"0.9"`, `"^0.9.1"`) and exact ones (`"=1.2.2"`) are used; `~`, `>=`, `*` and ranges are not.
- A workspace declares a wave crate once, in `[workspace.dependencies]`; members inherit it.
- A wave crate never comes from `git`, and no `[patch]` or `[replace]` overrides one on `main`.
- A path dependency on the repo's own crate needs no version; when it carries one, that version follows the wave too.
- A family crate's own `version` sits in its line of the wave it declares.
- A committed `Cargo.lock` holds one version of every `one-copy` crate.

## Exact Pins

- The wave pins a crate exactly for one of three reasons, named in a comment on its line:
  the family uses an API without a semver promise (esp-hal `unstable`), the version is a pre-release, or feature unification breaks across patch versions.
- Where the wave pins exactly, every repo writes the same `=` requirement.
- Where the wave names a line, a published crate never pins exactly: two libraries with different `=` pins cannot be combined at all.
- A `firmware` repo, or a crate with `publish = false`, may pin exactly inside the wave's line.
- Such a pin carries `# wave-pin: <reason>` on its line or in the comment directly above it; the reason names the upstream bug or issue and when to drop the pin.
- A `links` crate (`esp-idf-sys`) needs no exact pin: Cargo refuses a second copy by itself.

## Pins Outside Cargo.toml

| Pin | Wave key | Where a repo sets it |
|:----|:---------|:---------------------|
| ESP-IDF | `toolchain.esp-idf` | `[env] ESP_IDF_VERSION` in every `.cargo/config.toml`; `IDF_VERSION` or `ESP_IDF_VERSION` in workflows |
| `esp` toolchain | `toolchain.esp` | `XTENSA_VERSION` in workflows |
| ESP-IDF `--cfg` flags | `toolchain.idf-cfg` | `rustflags` of every `*-espidf` target in `.cargo/config.toml` |
| rustyfarian-ci | `tools.ci` | `@v1` in workflows and the `act` recipe |
| rustyfarian-bench | `tools.bench` | `rustyfarian-bench@<tag>` in the justfile |
| rustyfarian-cli | `tools.cli` | `cli_version` in the justfile |

- The wave owns these values; [ci.md](ci.md#pins-and-versions) and the bench `pin` in [bench.md](bench.md#family-values) repeat them and follow the current wave.
- The AVR nightly and `ldproxy` stay in ci.md: AVR is an optional platform, and `ldproxy` lives inside `setup-esp-idf`.

## The Check

- `rustyfarian-cli wave check` reads files only: no cargo, no network, no build (rustyfarian-cli ADR-012).
- The wave files are not copied into the repos and not built into the CLI; it reads them from a rustyfarian-ci checkout in `RUSTYFARIAN_CI`.
- The CLI is pinned at the wave's `tools.cli` tag, like every other family tool.
- Every Rust repo has these two recipes:

```just
# check requirements and pins against the declared wave (needs a rustyfarian-ci checkout in RUSTYFARIAN_CI)
[group('quality')]
wave *args:
    RUSTYFARIAN_CI="${RUSTYFARIAN_CI:?set RUSTYFARIAN_CI to a rustyfarian-ci checkout}" rustyfarian-cli wave check {{ args }}

# CI job: check requirements and pins against the declared wave
[group('ci')]
ci-wave: wave
```

- `rust.yml` gains a `wave` job, a thin caller of `host-checks.yml@v1` with `check: wave`.
- The workflow installs the pinned CLI binary, checks out `conventions/waves` from rustyfarian-ci and sets `RUSTYFARIAN_CI`.
- `wave` stays out of `verify`, which must pass without a sibling checkout.
- The release gate runs `just wave --release`: a wave behind the current one fails.
- A release on an older wave needs the explicit opt-out `RELEASE_ALLOW_OLD_WAVE=1` and says so in its CHANGELOG entry.

## The Canary

- rustyfarian-ci resolves a scratch crate that requires `"*"` of every `[family]` crate, with every feature on: `just ci-canary`, which runs `rustyfarian-cli wave canary`.
- It builds nothing; `cargo generate-lockfile` is enough to see two copies.
- It fails when a `one-copy` crate resolves twice, or to a version outside the wave, and names the crate that asked for the stray copy.
- Every feature is on, because a lockfile leaves out optional dependencies nobody enabled.
- It runs on a schedule and on every change under `conventions/waves/`.
- A red canary between two ranks of a wave being rolled out is expected; a red canary on a closed wave is a bug in the last release.
- Before publishing, a library runs it with its own crates patched in: `rustyfarian-cli wave canary --patch <crate>=<path>`.
- That run shows the family as it will be after the release, so a stale requirement fails before `cargo publish`.

## For Consumers

- Take every family crate from one wave: its `[family]` table is the list of versions that belong together, its `[stack]` table what they are built against.
- Each release's CHANGELOG entry starts with `Wave: <name>`; the GitHub Release notes repeat it.
- The tag's root `Cargo.toml` carries the same name in `[workspace.metadata.rustyfarian]`.
- Mixing crates from two waves is unsupported, even where Cargo resolves it.
- An application copies the `[stack]` lines it uses, exact pins included.

## Checks

| ID  | Check                                                                              | Applies to     |
|:----|:-----------------------------------------------------------------------------------|:---------------|
| W01 | The root `Cargo.toml` declares a wave, and that wave has a file                    | Rust types     |
| W02 | Every requirement on a `[stack]` crate agrees with the wave                        | Rust types     |
| W03 | Every requirement on a `[family]` crate, and each own crate's version, is in line  | Rust types     |
| W04 | An exact pin the wave does not make carries `# wave-pin: <reason>`                 | Rust types     |
| W05 | No published crate carries such a pin                                              | library        |
| W06 | `ESP_IDF_VERSION` in `.cargo/config.toml` and the workflows is the wave's          | with ESP-IDF   |
| W07 | The `esp` toolchain version in the workflows is the wave's                         | Rust types     |
| W08 | The rustyfarian-ci, -bench and -cli pins are the wave's                            | Rust types     |
| W09 | A committed `Cargo.lock` holds one version of every `one-copy` crate               | Rust types     |
| W10 | No wave crate comes from `git`, `[patch]` or `[replace]`                           | Rust types     |
| W11 | The declared wave is current (warning; failure at the release gate, as is a draft) | Rust types     |
| W12 | Each release's CHANGELOG entry starts with `Wave: <name>`                          | library        |
| W13 | The canary resolves one copy of every `one-copy` crate, inside the wave            | rustyfarian-ci |
| W14 | `release-dry-run` runs `wave --release` and the patched canary                     | library        |
| W15 | Every `*-espidf` target's `rustflags` carry the wave's `idf-cfg` flags             | with ESP-IDF   |

"with ESP-IDF" means repos with an `ESP_IDF_VERSION` in a `.cargo/config.toml` or a workflow.
`rustyfarian-cli wave check` reports W01–W04 and W06–W11, `rustyfarian-cli wave canary` W13; the skill adds W05, W12, W14 and W15.
Check IDs are stable: retire an ID rather than renumber.
