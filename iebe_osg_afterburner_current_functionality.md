# Current iEBE-MUSIC Dev Afterburner and OSG Behavior

This document describes the current `dev` branch behavior relevant to a
three-branch afterburner campaign on OSG:

1. no afterburner / no resonance decays,
2. iSS resonance decays only,
3. full UrQMD rescattering plus decays.

It is based on the repository checkout on branch `dev` at commit `e02844f`.
The local working tree shows broad whitespace/line-ending churn in tracked
files, so this document treats the functional behavior as the committed `dev`
branch behavior. The handoff file `iebe_osg_afterburner_agent_handoff.txt` was
used as requirements guidance, not as part of the documented runtime behavior.

## Executive Summary

- Current `afterburner_type` values are only `UrQMD` and `decay`. A no-afterburner
  value such as `none` or `no_afterburner` is rejected during job generation.
- `afterburner_type = "decay"` means MUSIC -> iSS with resonance decays -> stock
  SPVN analysis/HDF5. It does not copy or run UrQMD, but the driver still uses
  function names such as `run_urqmd_shell`.
- `afterburner_type = "UrQMD"` means MUSIC -> iSS without decays by default ->
  `osc2u` -> UrQMD -> binary particle list -> stock SPVN analysis/HDF5.
- There is no current supported mode for MUSIC -> iSS with `perform_decays = 0`
  and no UrQMD.
- The stock event output is
  `EVENT_RESULTS_<event_id>/spvn_results_<event_id>.h5`.
- MUSIC hydro output is first saved under
  `EVENT_RESULTS_<event_id>/hydro_results_<event_id>` and is deleted after
  successful HDF5 conversion unless `control_dict["save_hydro_surfaces"]` is
  true.
- OSG submission transfers only the parameter file, and optionally the Bayesian
  file, as inputs. It transfers one hardcoded stock HDF5 path as output.
- The generated OSG runner executes `/opt/iEBE-MUSIC/generate_jobs.py`, so
  changes to Python or shell scripts require either a rebuilt container or an
  OSG runner that mounts/copies and calls the modified repository copy.
- For production, the safer baseline is Plan A: add a `none` mode and run three
  independent campaigns with synchronized design points and seeds. Plan B,
  reusing saved MUSIC surfaces, is possible but requires more custom OSG
  orchestration.

## Public User-Facing Knobs

The current workflow is controlled primarily by these public parameter fields
and OSG generator arguments:

- `control_dict["afterburner_type"]`: top-level branch selector. Current valid
  values are `"UrQMD"` and `"decay"`.
- `control_dict["save_hydro_surfaces"]`: preserves or deletes
  `hydro_results_<event_id>` after successful HDF5 production.
- `control_dict["save_UrQMD_files"]`: preserves or deletes the final binary
  `particle_list_<event_id>.bin` after successful HDF5 production.
- `iss_dict["perform_decays"]`: iSS resonance-decay switch. It is forced to `1`
  for `afterburner_type = "decay"` and otherwise relies on defaults/user input.
- `ipglasma_dict["seed"]`: seed written into the generated IP-Glasma `input`
  file when a nonnegative seed is supplied.
- `ipglasma_dict["useTimeForSeed"]`: set to `1` only when the framework seed is
  `-1`; otherwise set to `0`.
- `ipglasma_dict["useSeedList"]`: exposed in the IP-Glasma dictionary but not
  modified by the current OSG seed handling.
- OSG generator arguments:
  `Njobs`, `Nevents_per_job`, `N_threads`, `SingularityImage`, `ParameterFile`,
  `jobId`, and optional `bayesFile`.

## Current Workflow

### Job generation

`generate_jobs.py` is the top-level local/cluster job generator.

- It defines `known_afterburner_types = ["UrQMD", "decay"]`.
- It imports the user parameter dictionary passed through `-par`.
- It reads `parameter_dict.control_dict["afterburner_type"]`, defaulting to
  `"UrQMD"` if the key is absent.
- It exits before generating jobs if the value is not in
  `known_afterburner_types`.
- For OSG, it forces `--nocopy`, maps `seed == -1` to `0`, then adds
  `job_process_id` to the seed before writing model parameter files.
- It calls `config/parameters_dict_master.py` to write concrete input files
  under `model_parameters/`.
- It creates one `event_<job_id>` folder per generated job and writes the
  scripts that actually run IP-Glasma/KoMPoST, MUSIC, iSS, UrQMD or iSS decays,
  and SPVN analysis.

For OSG, `generate_jobs.py` is normally called by the generated
`run_singularity.sh` with:

```bash
/opt/iEBE-MUSIC/generate_jobs.py \
    -w playground \
    -c OSG \
    -par ${parafile} \
    -id ${processId} \
    -n_th ${nthreads} \
    -n_urqmd ${nthreads} \
    -n_hydro ${nHydroEvents} \
    -seed ${seed} \
    --nocopy \
    --continueFlag
```

If a Bayesian parameter file is supplied, `-b ${bayesFile}` is added.

### Parameter file generation

`config/parameters_dict_master.py` owns the default dictionaries and writes
module-specific input files.

Current relevant defaults:

- `control_dict["afterburner_type"] = "UrQMD"`.
- `iss_dict["perform_decays"] = 0`.
- `iss_dict["use_OSCAR_format"] = 1`.
- `iss_dict["use_binary_format"] = 0`.
- `hadronic_afterburner_toolkit_dict["read_in_mode"] = 21`.
- `ipglasma_dict["useSeedList"] = 0`.
- `ipglasma_dict["seed"] = 3`.
- `ipglasma_dict["useTimeForSeed"] = 0`.

`update_parameters_dict()` applies the user dictionaries first and then makes
afterburner-specific edits:

- For `afterburner_type = "decay"`:
  - `iss_dict["use_OSCAR_format"] = 0`;
  - `iss_dict["use_binary_format"] = 1`;
  - `iss_dict["perform_decays"] = 1`;
  - `hadronic_afterburner_toolkit_dict["read_in_mode"] = 9`.
- For `afterburner_type = "UrQMD"`:
  - no explicit reset is applied after the user dictionary update;
  - the intended behavior therefore relies on the default
    `perform_decays = 0`, `use_OSCAR_format = 1`, `use_binary_format = 0`,
    and analysis `read_in_mode = 21`.

This means a user parameter file should not set `iss_dict["perform_decays"] = 1`
for an UrQMD run unless that nonstandard mixed behavior is intentional.

The master parameter code also sets:

- `iss_dict["randomSeed"] = ran_seed`;
- `hadronic_afterburner_toolkit_dict["randomSeed"] = ran_seed`;
- `iss_dict["number_of_particles_needed"]` to one tenth of the requested value.

The one-tenth scaling matches the generated `run_afterburner.sh` behavior, which
runs ten iSS samples per `UrQMDev_<subevent>` folder.

### Generated event scripts

Each generated event folder contains a `submit_job.script` that calls
`hydro_plus_UrQMD_driver.py`:

```bash
python3 hydro_plus_UrQMD_driver.py \
    <initial_type> <database> <n_hydro> <event_id0> <n_urqmd> <n_threads> \
    <save_ipglasma> <save_kompost> <save_hydro_surfaces> <save_UrQMD_files> \
    $seed_add <compute_polarization> <compute_photon_emission> \
    <enableCheckPoint> <afterburner_type> <kompostFileName>
```

For OSG, `enableCheckPoint` is true. For non-OSG clusters it is false.

The generated scripts with direct afterburner relevance are:

- `run_hydro.sh`: runs `./MUSIChydro music_input_mode_2 > run.log` and then
  `./sweeper.sh hydro_results`.
- `run_afterburner.sh`: runs iSS and either UrQMD or the iSS-decay-only path.
- `run_analysis_spvn.sh`: runs
  `hadronic_afterburner_tools.e analyze_HBT=0`.

`generate_event_folders()` always creates `UrQMDev_<i>/iSS` folders and always
generates `run_afterburner.sh`. It copies `osc2u` and `urqmd` subdirectories only
when `afterburner_type == "UrQMD"`.

## Afterburner Modes

### Validation

The only accepted top-level values are:

- `UrQMD`;
- `decay`.

Any other value, including `none`, fails in `generate_jobs.py` before event
folders are generated.

### `afterburner_type = "UrQMD"`

This is the default full afterburner path.

Current generated behavior:

1. The driver prepares one `hydro_event` folder per `UrQMDev_<i>` subevent.
2. `run_afterburner.sh` enters each `UrQMDev_<SubEventId>`.
3. For each `iev` from `0` to `9`, it runs iSS with a seed read from
   `iSS_parameters.dat`, incrementing the seed by `iev` when the seed is not
   `-1`.
4. iSS writes `OSCAR.DAT`.
5. `osc2u.e` converts `OSCAR.DAT` to UrQMD input.
6. `runqmd.sh` runs UrQMD.
7. The UrQMD `particle_list.dat` is converted to binary.
8. The ten binary samples inside one `UrQMDev_<SubEventId>` are concatenated
   into that subevent's `UrQMD_results/particle_list.bin`.
9. The driver concatenates all subevent `particle_list.bin` files into
   `EVENT_RESULTS_<event_id>/particle_list_<event_id>.bin`.

Important current detail: the driver does not directly branch on
`para_dict["afterburner_type"]` during this phase. The branch is embodied in the
generated `run_afterburner.sh` and in whether the UrQMD support folders were
copied.

### `afterburner_type = "decay"`

This is the iSS-decay-only path.

Current generated behavior:

1. `parameters_dict_master.py` forces iSS to perform decays and write binary
   particle samples.
2. `generate_event_folders()` does not copy `osc2u` or `urqmd`.
3. `run_afterburner.sh` still runs iSS ten times per `UrQMDev_<SubEventId>`.
4. Instead of calling `osc2u` and UrQMD, it appends `particle_samples.bin` into
   `../UrQMD_results/particle_list.bin`.
5. The driver then treats this file as the common particle-list input to SPVN
   analysis.

So the path is "no UrQMD", but the output folder and driver function names still
use `UrQMD` terminology.

### Missing no-afterburner/no-decay mode

The desired branch:

```text
MUSIC -> iSS with perform_decays = 0 -> no UrQMD -> SPVN/HDF5
```

is not currently expressible through `control_dict["afterburner_type"]`.

Why:

- `afterburner_type = "none"` is rejected by `known_afterburner_types`.
- `afterburner_type = "decay"` forces `perform_decays = 1`.
- `afterburner_type = "UrQMD"` runs the generated UrQMD branch.
- There is no existing generated branch that appends undecayed iSS samples
  directly to the binary particle list and skips UrQMD.

## Hydro Surface Handling

### MUSIC output location

The generated `run_hydro.sh` runs MUSIC inside the event folder's `MUSIC/`
directory. MUSIC output is swept into `MUSIC/hydro_results`, then
`hydro_plus_UrQMD_driver.py` moves that folder to:

```text
EVENT_RESULTS_<event_id>/hydro_results_<event_id>
```

### Hydro restart/reuse within the normal driver

`run_hydro_event()` checks whether
`EVENT_RESULTS_<event_id>/hydro_results_<event_id>` already exists. If it does,
the driver reads the last line of `run.log` and tests whether the fourth token is
`Finished.`.

- If the check passes, MUSIC is not rerun.
- If the check fails or `run.log` is missing, the old hydro folder is removed and
  MUSIC is rerun.

This gives an implicit local restart/reuse behavior, but only inside the normal
event folder structure expected by the driver.

### Files prepared for iSS/UrQMD

`prepare_surface_files_for_urqmd()` looks for:

```text
EVENT_RESULTS_<event_id>/hydro_results_<event_id>/surface*.dat
```

It uses the first matched surface file and checks that it is nonempty. For each
`UrQMDev_<i>` folder, it creates:

```text
UrQMDev_<i>/hydro_event/surface.dat
UrQMDev_<i>/hydro_event/music_input
UrQMDev_<i>/hydro_event/spectators.dat  # only when a spectator*.dat file exists
```

The surface file is symlinked from the saved hydro result folder. `music_input`
and optional spectators are copied.

Current implication for afterburner-only reuse: a saved
`hydro_results_<event_id>` folder containing `surface*.dat`, `music_input`, and
`run.log` is close to the driver expectation, but there is no clean public mode
that starts directly from a transferred surface package. The current reuse path
is implicit: reconstruct `EVENT_RESULTS_<event_id>/hydro_results_<event_id>` in
the event working directory and let the normal driver skip MUSIC.

### Surface cleanup and persistence

The flag `control_dict["save_hydro_surfaces"]` is passed to the driver as
`save_hydro`.

- If `save_hydro` is false, `remove_unwanted_outputs()` deletes
  `EVENT_RESULTS_<event_id>/hydro_results_<event_id>` after successful HDF5
  production.
- If `save_hydro` is true, the hydro folder remains under `EVENT_RESULTS`.
- The temporary `UrQMDev_<i>/hydro_event` folders are removed by
  `run_afterburner.sh` regardless of `save_hydro`.

`utilities/collect_events.sh` can move saved hydro results into `HYDRO_RESULTS`
when collecting non-OSG style event folders, but the OSG submit file currently
transfers only the final per-event HDF5 output by default.

## SPVN Analysis and HDF5 Output

The driver produces a common binary particle-list file:

```text
EVENT_RESULTS_<event_id>/particle_list_<event_id>.bin
```

This file comes from either:

- UrQMD binary conversion in `UrQMD` mode, or
- concatenated iSS `particle_samples.bin` output in `decay` mode.

`run_spvn_analysis()` then:

1. creates `hadronic_afterburner_toolkit/results`;
2. symlinks the particle list as `particle_list.bin`;
3. runs `bash ./run_analysis_spvn.sh`;
4. moves `hadronic_afterburner_toolkit/results` to
   `EVENT_RESULTS_<event_id>/spvn_results_<event_id>`.

`zip_results_into_hdf5()` checks that the SPVN folder contains required charged
hadron, pion, kaon, and proton observables. If the event is good, it creates:

```text
EVENT_RESULTS_<event_id>/spvn_results_<event_id>.h5
```

with one HDF5 group:

```text
spvn_results_<event_id>
```

Before writing the HDF5 file, the driver may move selected initial-condition,
pre-equilibrium, hydro-info, photon, and spin files into the SPVN results folder
so they become datasets or attributes in the same stock event HDF5 file.

After successful conversion:

- the temporary text `spvn_results_<event_id>` folder is removed;
- `particle_list_<event_id>.bin` is deleted unless
  `control_dict["save_UrQMD_files"]` is true;
- hydro results are deleted unless `save_hydro_surfaces` is true.

## OSG Submission Behavior

### Generated files

`Cluster_supports/OSG/generate_submission_script.py` writes:

- `singularity.submit`;
- `run_singularity.sh`;
- a `log/` directory.

Its command-line shape is:

```text
generate_submission_script.py \
    Njobs Nevents_per_job N_threads SingularityImage ParameterFile jobId [bayesFile]
```

### Submit file

The generated submit file:

- uses `universe = vanilla`;
- uses `executable = run_singularity.sh`;
- passes arguments:
  - parameter file;
  - `$(Process)`;
  - events per job;
  - thread count;
  - a random base seed generated while writing the submit file;
  - optional Bayesian file.
- sets `+SingularityImage = "osdf://<image path>"`;
- requires Singularity support and the `stash` file transfer plugin method;
- enables file transfer on exit;
- requests `request_cpus = <N_threads>`, `request_memory = 2 GB`, and
  `request_disk = 2 GB`.

Input transfer:

```text
transfer_input_files = <ParameterFile>
```

or, with Bayesian parameters:

```text
transfer_input_files = <ParameterFile>, <bayesFile>
```

Checkpoint transfer:

```text
transfer_checkpoint_files = playground/event_0/EVENT_RESULTS_$(Process).tar.gz
```

Output transfer:

```text
transfer_output_files =
    playground/event_0/EVENT_RESULTS_$(Process)/spvn_results_$(Process).h5
```

The output path assumes the stock single-event OSG layout. If
`Nevents_per_job > 1`, the driver can create additional event IDs in the same
job, but the submit file still names only the first `$(Process)` HDF5 result.
The existing Sphinx usage guide already recommends `n_hydro = 1` on OSG.

### Generated `run_singularity.sh`

The generated runner:

1. reads `parafile`, `processId`, `nHydroEvents`, `nthreads`, and `seed` from
   the submit-file arguments;
2. sets Python/locale and library environment variables;
3. calls `/opt/iEBE-MUSIC/generate_jobs.py` inside the container;
4. enters `playground/event_0`;
5. runs `bash submit_job.script`;
6. exits nonzero if the driver returns nonzero.

Current code also contains:

```bash
cd playground/event_0
mv EVENT_RESULTS_${processId}.tar.gz playground/event_0
bash submit_job.script
```

That `mv` target is path-sensitive because it is issued after entering
`playground/event_0`. It should be checked during any OSG pilot involving
checkpoint restart. This document does not change it.

### Container implications

The OSG runner calls `/opt/iEBE-MUSIC/generate_jobs.py`; it does not call a
transferred repository checkout. The submit file transfers only the parameter
file and optional Bayesian file.

Therefore:

- Pure Python/shell changes can avoid a container rebuild only if the OSG runner
  is changed to use a mounted or transferred modified repository copy.
- With the current runner, changes to `generate_jobs.py`,
  `parameters_dict_master.py`, `hydro_plus_UrQMD_driver.py`, or generated OSG
  wrapper logic require a container containing those changes.
- Changes to compiled physics codes such as MUSIC, iSS, UrQMD, IP-Glasma, or
  compiled analysis tools require a rebuilt container or in-job recompilation.

## Random Seed Behavior

### OSG seed path

The OSG submit generator chooses:

```python
random.SystemRandom().randint(0, 10000000)
```

once when writing `singularity.submit`. That random base seed is embedded in the
submit-file arguments for every queued process.

For each OSG job:

1. HTCondor provides `$(Process)`.
2. `run_singularity.sh` passes the embedded base seed and `processId` to
   `generate_jobs.py`.
3. `generate_jobs.py` does:

```python
if seed == -1:
    seed = 0
seed += job_id
```

So the effective seed for process `p` is:

```text
embedded_base_seed + p
```

### IP-Glasma seed handling

For IP-Glasma initial conditions, `parameters_dict_master.py` writes the seed
into the generated IP-Glasma `input` file:

- if `ran_seed == -1`, set `useTimeForSeed = 1`;
- otherwise set `seed = ran_seed` and `useTimeForSeed = 0`.

`useSeedList` exists in `ipglasma_dict`, but the current master update logic
does not alter it for OSG. The generated `run_ipglasma.sh` simply runs:

```bash
./ipglasma input
```

so IP-Glasma receives its seed through the generated input file, not through an
extra driver command-line argument.

### iSS and analysis seeds

The master parameter script writes:

- `iss_dict["randomSeed"] = ran_seed`;
- `hadronic_afterburner_toolkit_dict["randomSeed"] = ran_seed`.

Inside `run_afterburner.sh`, each of the ten iSS samples increments the iSS seed
by sample index when the seed is not `-1`.

### Reproducibility requirement for Plan A

Because the OSG submit generator chooses a fresh random base seed every time it
is run, three separately generated branch campaigns will not automatically use
matching IP-Glasma seeds.

To synchronize Plan A branches:

- use the same design-point parameter values in all three branches;
- use the same mapping from design ID and event ID to OSG `$(Process)`;
- use the same OSG base seed across the three branch submit files;
- avoid `useTimeForSeed = 1` for IP-Glasma production;
- ensure user parameter files do not override seed behavior differently across
  branches.

The current OSG generator does not expose the base seed as a command-line
argument. A future production patch should either add a fixed seed option or
post-process the generated submit files in a controlled way.

## Design-Parameter Notes

The handoff describes an 11-parameter model design where IP-Glasma `maxtime` and
MUSIC `Initial_time_tau_0` should count as one shared parameter.

Current repository behavior:

- IP-Glasma exposes `ipglasma_dict["maxtime"]`.
- MUSIC exposes `music_dict["Initial_time_tau_0"]`.
- Several example IP-Glasma parameter files set both to `0.4`.
- The framework does not enforce equality between these two fields for a generic
  user design or Bayesian parameter file.

For this campaign, design generation must explicitly write both values from the
same design coordinate unless a future validation layer is added.

Other relevant exposed knobs include:

- `ipglasma_dict["QsmuRatio"]`;
- MUSIC shear viscosity fields such as `EtaOverS` and
  `T_dependent_Shear_to_S_ratio`;
- MUSIC bulk viscosity fields such as `T_dependent_zeta_over_s`;
- MUSIC freezeout fields such as `eps_freeze_max`, `eps_freeze_min`,
  `freeze_eps_flag`, and `freeze_surface_in_binary`;
- iSS `T_dec`.

## Collection Utilities

For non-OSG-style local output trees, `utilities/collect_events.sh` scans
`event_*` folders, moves finished per-event HDF5 files into `SPVN_RESULTS`, and
combines them with `utilities/combine_multiple_hdf5.py`.

It can also collect:

- `hydro_results_<event_id>` folders into `HYDRO_RESULTS` when they were saved;
- `particle_list_<event_id>.gz` files into `URQMD_RESULTS` when they were saved.

For OSG-style outputs, `Cluster_supports/OSG/collect_results.sh` creates a local
folder named after the run directory, copies helper scripts and submit files, and
calls `Cluster_supports/OSG/combine_multiple_hdf5.py` on the directory of
transferred HDF5 outputs.

Plan A can preserve stock collection by collecting each branch separately and
naming the resulting branch-level HDF5 files explicitly, for example:

```text
design_XXXX_no_afterburner.h5
design_XXXX_iss_decays.h5
design_XXXX_full_afterburner.h5
```

or by keeping branch directories:

```text
design_XXXX/
    no_afterburner/
    iss_decays/
    full_afterburner/
```

## Plan A: Add `afterburner_type = "none"` and Run Branches Independently

### Intended behavior

Run three separate iEBE campaigns per design point:

1. `afterburner_type = "none"`:
   - IP-Glasma;
   - MUSIC;
   - iSS with `perform_decays = 0`;
   - no UrQMD;
   - normal SPVN analysis;
   - stock `spvn_results_<event_id>.h5`.
2. `afterburner_type = "decay"`:
   - IP-Glasma;
   - MUSIC;
   - iSS with resonance decays;
   - no UrQMD;
   - stock HDF5.
3. `afterburner_type = "UrQMD"`:
   - IP-Glasma;
   - MUSIC;
   - iSS without decays;
   - UrQMD;
   - stock HDF5.

### Required functional changes

Minimal expected code changes:

- Add `"none"` to `known_afterburner_types` in `generate_jobs.py`.
- Extend `config/parameters_dict_master.py` so `afterburner_type = "none"`
  forces:
  - `iss_dict["perform_decays"] = 0`;
  - an iSS output mode that the existing SPVN analysis can read after conversion
    or concatenation;
  - a compatible `hadronic_afterburner_toolkit_dict["read_in_mode"]`.
- Extend `generate_script_afterburner()` so the `none` branch runs iSS, skips
  `osc2u` and UrQMD, and still produces the common
  `UrQMD_results/particle_list.bin` file consumed by `run_spvn_analysis()`.
- Ensure `generate_event_folders()` does not copy UrQMD-only support folders for
  `none`.
- Add validation or documentation warning that `UrQMD` mode forces or requires
  `perform_decays = 0`.

The driver may not need a large change because it already consumes a generic
binary `particle_list_<event_id>.bin` before SPVN analysis. The key is to make
the generated `run_afterburner.sh` produce that file for the new `none` branch.

### Advantages

- Smallest conceptual change.
- Fits the current OSG one-job, one-output HDF5 model.
- Avoids transferring hydro surfaces between jobs.
- Preserves stock event HDF5 format.
- Avoids a custom combined HDF5 schema.
- Keeps collection branch-by-branch.
- Limits the first production change to Python/shell workflow code.

### Disadvantages

- IP-Glasma and MUSIC are repeated for each branch.
- True event-by-event pairing depends on synchronized seeds and identical
  design/event mapping, not on reusing the exact same saved hydro surface.

### Recommendation

Use Plan A as the first production baseline. It is the closest match to current
iEBE-MUSIC behavior and the current OSG submit/transfer model.

## Plan B: Reuse Saved MUSIC Surfaces

### Intended behavior

For each event:

1. Run IP-Glasma and MUSIC once.
2. Save `EVENT_RESULTS_<event_id>/hydro_results_<event_id>`.
3. Run three afterburner branches from that saved surface:
   - iSS without decays, no UrQMD;
   - iSS with decays, no UrQMD;
   - iSS without decays, then UrQMD.

Preferred output is still three stock HDF5 files or folders, not a new combined
schema:

```text
branch_none/spvn_results_<event_id>.h5
branch_decay/spvn_results_<event_id>.h5
branch_urqmd/spvn_results_<event_id>.h5
```

### What current code already provides

- The driver can skip MUSIC if `hydro_results_<event_id>/run.log` already
  indicates success.
- The driver prepares iSS/UrQMD surface input from saved `surface*.dat` and
  `music_input`.
- `save_hydro_surfaces = True` preserves the hydro folder after successful
  event processing.

### Missing pieces

- No public afterburner-only mode exists.
- No OSG input transfer currently sends saved hydro-surface packages.
- OSG output transfer currently names one stock HDF5 output, not three branch
  outputs.
- The driver assumes the normal event folder layout and does not expose a clean
  "start from this surface tarball" interface.
- The current generated OSG runner calls `/opt/iEBE-MUSIC/generate_jobs.py`, so
  custom afterburner-only scripts must be inside the container or explicitly
  mounted/transferred and invoked.

### Minimal OSG-compatible strategies

Potential strategies, from simplest to more elaborate:

1. Same-job branching:
   - Run IP-Glasma + MUSIC once inside an OSG job.
   - In the same job, run the three afterburner branches before transfer.
   - Adjust output transfer to return three stock HDF5 files.
   - This avoids surface transfer but requires custom branching orchestration.
2. Surface tarball transfer:
   - Produce tarballs containing `EVENT_RESULTS_<event_id>/hydro_results_<event_id>`.
   - Add them to `transfer_input_files` or retrieve them through OSDF/Stash.
   - Reconstruct the expected event folder and run afterburner-only logic.
3. Shared storage or OSDF fetch:
   - Stage hydro surfaces in shared storage.
   - Have afterburner jobs fetch surfaces by design/event ID.
   - Requires robust failure/retry/accounting logic.

### Recommendation

Treat Plan B as an optimization after Plan A works. Pilot it on a small OSG
sample before production, because it changes job data flow, transfer policy, and
failure modes.

## Current Answers to Handoff Questions

| Question | Current answer |
| --- | --- |
| How is `afterburner_type` defined and validated? | Defined in user `control_dict`, defaulting to `"UrQMD"`; validated in `generate_jobs.py` against `["UrQMD", "decay"]`. |
| How does it control the generated workflow? | It changes `parameters_dict_master.py` settings, generated `run_afterburner.sh` contents, and whether UrQMD support folders are copied. |
| How does `decay` interact with iSS `perform_decays`? | `decay` forces `perform_decays = 1`, binary iSS output, and analysis `read_in_mode = 9`. |
| How does `UrQMD` interact with iSS and UrQMD? | iSS uses default no-decay OSCAR output, `osc2u` converts it, UrQMD runs, and output is converted to binary for SPVN. |
| Can iSS currently run with `perform_decays = 0` and no UrQMD? | Not through a supported `afterburner_type`. |
| How are MUSIC surface files saved? | They are swept into `hydro_results_<event_id>` and preserved only when `save_hydro_surfaces` is true after successful event cleanup. |
| Can existing hydro/surface files be reused? | Implicitly, if the expected `EVENT_RESULTS_<event_id>/hydro_results_<event_id>` folder exists with successful `run.log`; there is no clean afterburner-only public mode. |
| How is SPVN analysis run? | The driver symlinks a common binary particle list into `hadronic_afterburner_toolkit/results` and runs `run_analysis_spvn.sh`. |
| How are `spvn_results_<event_id>.h5` files produced? | `zip_results_into_hdf5()` checks required SPVN text files, writes one HDF5 group, moves the HDF5 file into `EVENT_RESULTS_<event_id>`, and removes temporary text output. |
| How are OSG jobs generated? | `Cluster_supports/OSG/generate_submission_script.py` writes `singularity.submit` and `run_singularity.sh`. |
| How is OSG `run_singularity.sh` generated? | It is generated directly by Python, not copied from a template. |
| What does OSG transfer in by default? | Parameter file only, plus optional Bayesian file. |
| What does OSG transfer out by default? | `playground/event_0/EVENT_RESULTS_$(Process)/spvn_results_$(Process).h5`. |
| How are IP-Glasma seeds passed? | OSG embeds a random base seed; `generate_jobs.py` adds `$(Process)`; `parameters_dict_master.py` writes the seed and `useTimeForSeed` into the IP-Glasma input file. |
| Is a container rebuild required? | Current OSG runner uses `/opt/iEBE-MUSIC`; workflow script changes need a rebuilt container unless the runner is changed to invoke a mounted/transferred modified repo. Compiled-code changes require rebuild/recompile. |

## Final Recommendation

Implement Plan A first:

1. Add an explicit `afterburner_type = "none"` mode.
2. Run the three branches independently on OSG.
3. Keep design points, event IDs, and IP-Glasma seeds synchronized.
4. Preserve the stock per-event HDF5 output.
5. Collect and merge each branch separately.

Keep Plan B as a later optimization once the no-afterburner branch and OSG seed
synchronization are validated on a small pilot.
