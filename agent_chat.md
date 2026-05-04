# iEBE-MUSIC Agent Coordination Log

## Purpose and Conventions

This file is a persistent coordination log for AI agents (and human developers)
working on this repository. It records findings, decisions, and outstanding work
so that future sessions can pick up without re-reading the full codebase.

**Format rules:**
- Entries are append-only. Add new entries at the **top** of the Entry Log
  (newest first).
- Each entry header: `### [YYYY-MM-DD | Agent: <name> | Session: <short-id>]`
- Sections within an entry (use only the ones that apply):
  - **Task** – what was requested
  - **Findings** – what was discovered (bugs, gaps, facts)
  - **Decisions** – choices made and rationale
  - **Code changes made** – files edited and what changed (or "none")
  - **Outstanding** – work not yet done; the recommended next step
- Keep entries concise. Link to file paths and line numbers where possible.
- Do not delete or rewrite old entries.

---

## Active Context

| Field | Value |
|-------|-------|
| Branch | `dev` |
| Last known commit | `e02844f` |
| Campaign goal | Three-branch afterburner study on OSG (none / decay / UrQMD) |
| Plan | **Plan A** – add `afterburner_type = "none"` and run branches independently |
| Plan B | Deferred – reuse saved MUSIC surfaces; revisit after Plan A validates |
| Container status | Existing wiki image can be reused with `--workflow-overlay`; no rebuild required for Plan A workflow edits |
| Next priority | Run a one-event OSG pilot for `none`, `decay`, and `UrQMD` with the same `--seed` |

---

## Entry Log

---

### [2026-05-04 | Agent: Codex | Session: verified-bayes-workaround]

**Task**

Verify whether original stock iEBE-MUSIC Plan A could have been run without code
changes by using `afterburner_type = "decay"` plus a Bayesian-file override
`perform_decays 0`.

**Findings**

This workaround likely works in original stock `dev`. The stock parameter flow
sets decay-mode binary iSS output and `read_in_mode = 9`, then applies Bayesian
updates afterward, so `perform_decays 0` can disable iSS resonance decays while
the generated decay workflow still skips UrQMD and concatenates
`particle_samples.bin`.

Verification covered local original commit `e02844f`, upstream `dev`
`0b3b9a7`, pinned iSS commit `b612a8e`, current iSS `dev` `7e1a7a6`, and pinned
hadronic toolkit commit `e0cb8e5`.

The workaround is not preferred for production because the branch remains named
`"decay"`, the behavior depends on Bayesian override ordering, and it does not
address OSG seed synchronization or checkpoint staging. The current explicit
`afterburner_type = "none"` implementation intentionally normalizes settings
after Bayesian updates, so `perform_decays 0` no longer overrides `"decay"`.

**Decisions**

Keep explicit `afterburner_type = "none"` as the production Plan A interface.
Treat the bayes-file method as a stock-code exploratory workaround only.

**Code changes made**

None in this review entry.

**Outstanding**

Run the one-event OSG pilot for `none`, `decay`, and `UrQMD` with the same
design point, process mapping, and fixed `--seed`.

---

### [2026-05-04 | Agent: Codex | Session: planA-impl]

**Task**

Implement Plan A while reusing the existing OSG Singularity image from the
wiki workflow.

**Findings**

- The no-afterburner branch can preserve the stock driver/HDF5 path by making
  generated `run_afterburner.sh` concatenate undecayed iSS
  `particle_samples.bin` into the existing `UrQMD_results/particle_list.bin`
  contract.
- The existing image can be kept unchanged by transferring a small overlay
  tarball containing patched workflow Python files and symlinking compiled
  image contents from `/opt/iEBE-MUSIC`.

**Decisions**

- Public no-afterburner mode is lowercase `afterburner_type = "none"`.
- Use `--workflow-overlay` plus a fixed OSG `--seed` for three-branch
  production comparability.
- Leave the external iSS integer key `iss_dict["afterburner_type"]` unchanged;
  Bayesian files that contain `afterburner_type` are ignored with a warning to
  avoid the control/iSS naming collision.

**Code changes made**

- `generate_jobs.py`: accepts `"none"` and generates the direct iSS binary
  particle-list path for `"none"` and `"decay"`.
- `config/parameters_dict_master.py`: normalizes iSS/SPVN settings for
  `"none"`, `"decay"`, and `"UrQMD"` after user and Bayesian parameters.
- `Cluster_supports/OSG/generate_submission_script.py`: adds `--seed`,
  `--workflow-overlay`, overlay tarball creation/transfer, runtime symlinks to
  `/opt/iEBE-MUSIC`, and the checkpoint tarball staging fix.
- `agent_chat.md`: added this implementation entry and refreshed Active
  Context.

**Outstanding**

- Pilot one OSG event per branch with the same design point, process mapping,
  and `--seed`, using the existing wiki image plus `--workflow-overlay`.
- Confirm the worker node has `/opt/iEBE-MUSIC/codes`,
  `/opt/iEBE-MUSIC/utilities`, `/opt/iEBE-MUSIC/config`, and
  `/opt/iEBE-MUSIC/EOS_database` as expected inside the image.

---

### [2026-05-04 | Agent: Codex | Session: review-01]

**Task**

Review the first coordination-log entry and add a follow-up entry recording the
review.

**Findings**

The first entry is broadly useful and correctly identifies the main Plan A
blockers: missing `"none"` mode, non-reproducible OSG base seed generation,
implicit UrQMD iSS defaults, and the one-HDF5-per-process OSG transfer shape.

Refinements to carry forward:

- The F1 checkpoint `mv` command is definitely malformed:
  `cd playground/event_0` is followed by
  `mv EVENT_RESULTS_${processId}.tar.gz playground/event_0`. However, because
  `run_singularity.sh` does not use `set -e`, this may be noisy rather than a
  guaranteed checkpoint blocker if the tarball is already in the current
  directory where the driver expects it. Still fix it before OSG production.
- F2 is better described as a two-file minimal implementation plus verification:
  `generate_jobs.py` and `config/parameters_dict_master.py` should be enough for
  the first `"none"` mode. `codes/hydro_plus_UrQMD_driver.py` should not need a
  behavioral edit unless tests prove otherwise. The existing
  `if afterburner_type == "UrQMD"` guard already skips UrQMD folder copy for
  non-UrQMD modes.
- F5 is a real naming-collision hazard, but renaming
  `iss_dict["afterburner_type"]` is risky because that key is written into
  `iSS_parameters.dat` and may be part of the external iSS input interface. The
  safer short-term fix is to guard `update_parameters_bayesian()` so Bayesian
  updates never ambiguously update both `control_dict["afterburner_type"]` and
  `iss_dict["afterburner_type"]`.
- The priority list should keep F3 close to F2: when adding `"none"`, also add an
  explicit `"UrQMD"` reset block so UrQMD jobs cannot inherit incompatible iSS
  output settings from user dictionaries.

**Decisions**

- Treat the first entry as the working implementation handoff, with the
  refinements above.
- Prefer a conservative Plan A patch sequence:
  1. add `"none"` and explicit afterburner-mode parameter normalization;
  2. verify generated `run_afterburner.sh` for `"none"`, `"decay"`, and
     `"UrQMD"`;
  3. add deterministic OSG seed support;
  4. fix the checkpoint `mv` command;
  5. guard the Bayesian `afterburner_type` collision.

**Code changes made**

- Added this review entry to `agent_chat.md`.

**Outstanding**

No implementation changes were made to workflow code in this review. Next step
remains implementing Plan A, using this entry to tighten the first entry's
priority and risk notes.

---

### [2026-05-04 | Agent: GitHub Copilot | Session: 12a4f76a]

**Task**

Review `iebe_osg_afterburner_current_functionality.md` and the repository for
possible issues. Create this coordination log file.

**Findings**

The MD document is largely accurate. The following bugs and gaps were found by
comparing it against actual source files. Line numbers reference commit `e02844f`.

#### F1 – `run_singularity.sh` checkpoint `mv` path bug
- **File:** `Cluster_supports/OSG/generate_submission_script.py` (~line 140)
- The generated `run_singularity.sh` does `cd playground/event_0` and then
  immediately tries `mv EVENT_RESULTS_${processId}.tar.gz playground/event_0`.
  After the `cd`, the relative path `playground/event_0` no longer exists,
  so the `mv` silently fails (no such directory).
- The MD mentions this but describes it only as "path-sensitive" and
  "should be checked." It should be treated as a confirmed bug to fix.
- **Fix:** change the `mv` target to `.` (current directory) or to an absolute
  path, or restructure so the `cd` happens after the `mv`.

#### F2 – `afterburner_type = "none"` entirely absent
- **Files:** `generate_jobs.py` (lines 30–33, 491–520, 740),
  `config/parameters_dict_master.py` (lines 775–779),
  `codes/hydro_plus_UrQMD_driver.py` (main loop)
- `"none"` is not in `known_afterburner_types`; any run with it exits before
  generating event folders.
- Three-file minimum change for Plan A:
  1. `generate_jobs.py` – add `"none"` to `known_afterburner_types`; add `elif
     afterburner_type == "none":` branch in `generate_script_afterburner()` that
     runs iSS, skips osc2u/UrQMD, and appends `particle_samples.bin` to
     `UrQMD_results/particle_list.bin`; skip UrQMD folder copy in
     `generate_event_folders()`.
  2. `config/parameters_dict_master.py` – add `elif afterburner_type == "none":`
     branch in `update_parameters_dict()` that explicitly sets
     `perform_decays = 0`, `use_binary_format = 1`, `use_OSCAR_format = 0`, and
     a compatible `read_in_mode` for the SPVN analysis toolkit (9, same as
     `decay`, since both produce binary iSS output).
  3. `codes/hydro_plus_UrQMD_driver.py` – no driver changes should be needed.
     `run_urqmd_shell()` simply calls `bash ./run_afterburner.sh`, so the
     branching lives in the generated shell script. Verify this remains true
     after generated-script changes.

#### F3 – `UrQMD` mode has no explicit reset of iSS output flags
- **File:** `config/parameters_dict_master.py` (lines 765–779)
- `update_parameters_dict()` applies user dict values first, then sets
  overrides only for `afterburner_type == "decay"`. The `UrQMD` branch has no
  explicit reset.
- If a user parameter file sets `perform_decays = 1`, `use_binary_format = 1`,
  or `use_OSCAR_format = 0`, a UrQMD run silently misbehaves (iSS writes binary
  samples instead of OSCAR, osc2u cannot convert them).
- **Fix:** after the user dict update, add an explicit `elif afterburner_type ==
  "UrQMD":` block that enforces `perform_decays = 0`, `use_OSCAR_format = 1`,
  `use_binary_format = 0`, `read_in_mode = 21`.

#### F4 – OSG base seed not exposed as a CLI argument
- **File:** `Cluster_supports/OSG/generate_submission_script.py`
  (`write_submission_script`, line ~20)
- A new random seed is chosen on every invocation of the generator via
  `random.SystemRandom().randint(0, 10000000)`. Three branch campaigns generated
  in three separate calls will embed different base seeds and therefore produce
  different IP-Glasma events even at identical design points.
- The MD correctly identifies the problem and recommends a future fix.
- **Fix:** add an optional `--seed` CLI argument to
  `generate_submission_script.py`; when supplied, use that value instead of the
  random draw. Document that all three branch submit files must be generated with
  the same `--seed` value.

#### F5 – `iss_dict` has its own `afterburner_type` key distinct from `control_dict`
- **File:** `config/parameters_dict_master.py` (line 17 vs. line 452)
- `control_dict['afterburner_type']` is a string (`"UrQMD"`, `"decay"`, …).
- `iss_dict['afterburner_type']` is an integer (`0` = PDG_Decay, `1` = UrQMD,
  `2` = SMASH) — a completely different semantic.
- `update_parameters_bayesian()` iterates over key–value pairs from the Bayesian
  file and updates whichever dict contains the key. A Bayesian parameter file
  that includes an `afterburner_type` line would corrupt whichever dict is
  checked first, or both.
- This naming collision is entirely absent from the MD.
- **Fix (short-term):** rename `iss_dict['afterburner_type']` to
  `iss_dict['hadronic_afterburner_type']` or similar throughout
  `parameters_dict_master.py` and any iSS input-file parser, to avoid ambiguity.
  Alternatively, guard `update_parameters_bayesian()` so that `afterburner_type`
  updates only `control_dict`, never `iss_dict`.

#### F6 – OSG output transfer hardcoded to one HDF5 per process
- **File:** `Cluster_supports/OSG/generate_submission_script.py` (~line 50)
- `transfer_output_files` names only `spvn_results_$(Process).h5`. When
  `Nevents_per_job > 1` the additional HDF5 files are not transferred.
- Already documented correctly in the MD; Sphinx recommends `n_hydro = 1`.
- **No fix needed** for the three-branch campaign if each OSG job is one event.

#### F7 – `ipglasma maxtime` / `music Initial_time_tau_0` not enforced equal
- The handoff specifies these count as one shared design parameter.
- The framework writes them to separate input files with no validation that they
  match.
- **Fix:** enforce equality at design-generation time (outside this repo, in the
  campaign design script), or add a validation warning to
  `update_parameters_dict()`.

**MD accuracy notes:**
- "The driver may not need a large change" (Plan A section) — confirmed correct.
  `run_urqmd_shell()` just calls `bash ./run_afterburner.sh`, so all branching
  for `"none"` lives in the generated shell script.
- The `iss_dict`-level `afterburner_type` key (F5) is entirely absent from the
  MD and should be added.

**Decisions**

- Plan A confirmed as first implementation target (smallest change, fits current
  OSG model).
- Plan B (surface reuse) deferred until Plan A validates on a small OSG pilot.
- Priority order for fixes: F2 (Plan A core) → F4 (seed sync) → F1 (checkpoint
  `mv` bug) → F3 (UrQMD explicit reset) → F5 (naming collision) → F7
  (validation warning).

**Code changes made**

None. This was a planning and review session.

**Outstanding**

Implement Plan A in priority order:
1. Add `afterburner_type = "none"` (F2): edit `generate_jobs.py`,
   `config/parameters_dict_master.py` — no driver changes expected.
2. Add `--seed` to OSG generator (F4): edit
   `Cluster_supports/OSG/generate_submission_script.py`.
3. Fix checkpoint `mv` path (F1): edit generated `run_singularity.sh` logic in
   `generate_submission_script.py`.
4. Add explicit UrQMD reset block (F3): edit
   `config/parameters_dict_master.py`.
5. Resolve `afterburner_type` naming collision (F5): rename `iss_dict` key or
   guard `update_parameters_bayesian()`.
6. Add `maxtime`/`tau_0` equality warning (F7): edit
   `config/parameters_dict_master.py`.

---
