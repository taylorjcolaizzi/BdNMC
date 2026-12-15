# BdNMC

BdNMC is a Monte Carlo event generator for simulating dark matter production and detector interactions in fixed-target and beam-dump experiments.

The code generates dark matter fluxes and detector event predictions using user-supplied physics and detector parameters. Detailed theoretical background and implementation details can be found in the appendix of Dark Matter Production through Proton Bremsstrahlung and Other Processes. 【1-7bf4e6】

---

## Features

- Dark matter production through multiple production channels
- Dark photon and baryonic dark matter models
- Monte Carlo event generation
- Detector acceptance and scattering calculations
- Configurable detector geometries and materials
- Flexible beam and target configurations
- Multiple output modes for event generation and analysis

---

## Installation

### Clone Repository

```bash
git clone --recursive https://github.com/taylorjcolaizzi/BdNMC.git
cd BdNMC
```

If the repository has already been cloned:

```bash
git submodule update --init --recursive
```

### Requirements

- Linux or macOS
- Bash
- GNU Make
- C++ compiler
- Git

---

## Building

The provided launcher script automatically compiles the project before execution.

To build manually:

```bash
cd build
make main
```

The executable is produced as:

```text
build/main
```

---

## Running Simulations

Run with a parameter card:

```bash
./bin/BDNMC parameter.dat
```

If no parameter file is supplied:

```bash
./bin/BDNMC
```

the default `parameter.dat` located in the repository root is used.

Multiple parameter cards may be run sequentially:

```bash
./bin/BDNMC run1.dat run2.dat run3.dat
```

## Visible Signal Scan

`visible_signal_scan.py` scans dark-photon mass against ε² and produces a CSV
and heatmap under `Events/visible_signal_scan`. Run a small pilot with:

```bash
conda run -n test_env python visible_signal_scan.py \
  --point 350 1e-14 \
  --point 780 1e-15
```

With no `--point` options, it runs the default 100–1000 MeV mass grid in
25 MeV steps and ε² values from 1e-12 to 1e-16 in half-decade steps. The
current provisional assumption is `m_DM = 0.6 m_DP`, which closes the
invisible dark-photon decay channel for this scan. Confirm that mass relation
before interpreting a full scan as a reproduction of the presentation. The
SHIP exclusion contours shown in the presentation are not included.

For the Rivanna array run, first build `build/main` once in a compute session,
then submit from the repository root:

```bash
sbatch visible_signal_slurm.sh
```

The array runs one mass/ε² point per task, writes isolated results under
`Events/visible_signal_array`, and writes each task's scheduler output in the
repository root. Adjust the account and array concurrency limit in the script
to match your allocation.

---

## DUNE ND-LAr Detector Position Scan

`detector_position_scan.py` uses `parameter_template_dune_ndlar.dat` to scan
the on-axis position and positive x offsets in 1 m steps, including the 30.5 m
endpoint. Preview the positions with:

```bash
python3 detector_position_scan.py --dry-run
```

Run the simulations with:

```bash
python3 detector_position_scan.py
```

Each position writes its event and summary files under
`Events/detector_position_scan`; `position_scan.csv` records the predicted
event count. The template uses comprehensive output to retain recoil events,
so the event files may be large.

### DUNE ND-LAr Detector Position and Mass Scan

`detector_position_mass_scan.py` repeats the position grid for each
dark-photon mass, with `dark_matter_mass = dark_photon_mass / 3`. The default
mass grid is 10–130 MeV in 10 MeV steps, below the π⁰-decay production limit
used by the template. Preview the full grid with:

```bash
python3 detector_position_mass_scan.py --dry-run
```

Run the scan with:

```bash
python3 detector_position_mass_scan.py
```

To select a smaller or custom mass grid, pass `--masses-mev` followed by the
dark-photon masses in MeV, for example:

```bash
python3 detector_position_mass_scan.py --masses-mev 20 40 60
```

Each mass/position point writes event and summary files under
`Events/detector_position_mass_scan`; `position_mass_scan.csv` records both
masses, detector position, and predicted event count. With the default grid
this runs 416 simulations, and comprehensive event output can use substantial
disk space.

For Rivanna, build `build/main` once in a compute session, then submit the
one-point-per-task Slurm array from the repository root:

```bash
sbatch detector_position_mass_slurm.sh
```

The array requests one CPU and 1 GB of memory per task, with at most 16 tasks
running concurrently. Update the account, partition, time limit, or concurrency
limit in the script as needed for your allocation.

The launcher can use a newer Python module or virtual-environment executable.
For a Rivanna module whose exact name is known:

```bash
PYTHON_MODULE=python/3.14 sbatch detector_position_mass_slurm.sh
```

Or provide an explicit interpreter:

```bash
PYTHON_BIN=/path/to/python sbatch detector_position_mass_slurm.sh
```

The GPU environment documentation uses Python 3.14.9 on GPU nodes; stock
BdNMC does not require GPU packages, and the stock scan script uses only the
Python standard library.

Each task writes one isolated `result.csv` in that point's directory instead of
concurrently rewriting a shared file. After the array completes, merge the
point files into the final CSV with:

```bash
python3 detector_position_mass_scan.py \
  --output-dir Events/detector_position_mass_array \
  --merge-results
```

Event and summary files are written under `Events/detector_position_mass_array`.

---

## Example Output

For the supplied example parameter card, the simulation should print a result similar to:

```text
Predicted number of signal events = 284.31
Predicted number of signal events from channel 1 pi0_decay = 284.31
```

Small statistical fluctuations are expected due to Monte Carlo sampling.

---

# Parameter Card

Simulation settings are controlled through a plain-text parameter card.

Lines beginning with `#` are ignored.

Units:

- Masses are specified in GeV
- Distances are specified in meters

---

## Random Number Generation

```text
seed 114234
```

Sets the random number generator seed.

If omitted, the seed is generated automatically.

---

## Run Naming

```text
run 14506
```

Optional run identifier.

If not specified, a name is generated automatically.

---

## Physics Model

```text
model Dark_Photon
```

Currently supported models include:

- `Dark_Photon`
- Baryonic dark matter variants

---

## Model Parameters

Example:

```text
epsilon 1e-3
dark_matter_mass 0.005
dark_photon_mass 0.1
alpha_D 0.1
```

### Parameters

| Parameter | Description |
|------------|------------|
| `epsilon` | Kinetic mixing parameter |
| `dark_matter_mass` | Dark matter mass (GeV) |
| `dark_photon_mass` | Dark photon mediator mass (GeV) |
| `alpha_D` | Dark-sector coupling |

---

## Run Parameters

```text
POT 2e20
pi0_per_POT 0.9
samplesize 1000
```

| Parameter | Description |
|------------|------------|
| `POT` | Protons on target |
| `pi0_per_POT` | Average π⁰ production rate per POT |
| `samplesize` | Number of Monte Carlo samples |

Optional:

```text
meson_per_pi0 0.0333
```

---

## Burn-In Configuration

```text
burn_max 1000
burn_timeout 20000
```

The simulation generates dark matter trajectories that intersect the detector and discards events until the burn-in requirement is satisfied.

If the number of attempts exceeds:

```text
burn_max × burn_timeout
```

the burn-in process terminates early and a warning is issued.

---

## Beam Configuration

```text
beam_energy 8.9
```

Beam energy in GeV.

---

# Production Channels

A production channel specifies how dark matter is generated.

Example:

```text
production_channel pi0_decay
```

Supported channels include:

```text
pi0_decay
eta_decay
V_decay
phi_decay
pi0_decay_baryonic
eta_decay_baryonic
V_decay_baryonic
phi_decay_baryonic
piminus_capture
```

---

## Production Distributions

Example:

```text
production_distribution pi0_sanfordwang
```

Supported distributions include:

- `pi0_sanfordwang`
- `k0_sanfordwang`
- `particle_list`
- `proton_brem`

---

### Sanford-Wang Parameterization

Custom fit parameters may be supplied:

```text
sanfordwang_file sanfordwang_parameters.dat
```

---

### Particle List Input

Instead of generating mesons internally, users may provide four-vectors:

```text
production_distribution particle_list
particle_list_file particle_list.dat
```

Format:

```text
px py pz E
```

To specify production positions and times:

```text
particle_list_position true
```

Format:

```text
px py pz E x y z t
```

---

### Proton Bremsstrahlung

Example:

```text
production_channel V_decay
production_distribution proton_brem

ptmax 0.2
zmin 0.3
zmax 0.7
```

These parameters control phase-space generation for proton bremsstrahlung production.

---

# Signal Channels

Signal channels determine how dark matter interacts inside the detector.

Example:

```text
signal_channel NCE_electron
```

Supported channels:

```text
NCE_nucleon
NCE_electron
Pion_Inelastic
Inelastic_Delta_to_Gamma
NCE_nucleon_baryonic
```

---

## Coherent Scattering

Enable coherent scattering:

```text
coherent true
```

Default behavior is incoherent scattering.

---

# Output Configuration

Output event file:

```text
output_file Events/events.dat
```

Summary file:

```text
summary_file Events/summary.dat
```

---

## Output Modes

### Comprehensive

```text
output_mode comprehensive
```

Writes complete event information.

### Summary

```text
output_mode summary
```

Writes only run summaries.

### Particle List

```text
output_mode particle_list
```

Generates particle-list files for reuse as production inputs.

---

# Scattering Energy Cuts

Example:

```text
max_scatter_energy 0.9
min_scatter_energy 0.035
```

These cuts are applied to the outgoing nucleon or electron kinetic energy.

Defaults:

```text
min = 0 GeV
max = 1e9 GeV
```

---

# Detector Configuration

Example detector:

```text
detector sphere

x-position 0.0
y-position -1.9
z-position 491.0

radius 5.0
```

Current detector geometry:

```text
sphere
```

---

# Detector Materials

Materials are specified individually.

Example:

```text
material Carbon

number_density 3.63471e22
proton_number 6
neutron_number 6
electron_number 6
mass 11.2593
```

### Parameters

| Parameter | Description |
|------------|------------|
| `number_density` | Number density of targets |
| `proton_number` | Number of protons |
| `neutron_number` | Number of neutrons |
| `electron_number` | Number of electrons |
| `mass` | Nuclear mass (GeV) |

Multiple materials may be declared and are automatically combined within the detector volume.

Example:

```text
material Carbon
...

material Hydrogen
...
```

---

# Output Files

Typical outputs include:

```text
Events/events.dat
Events/summary.dat
```

The summary file records:

```text
channel_name
mediator_mass
dark_matter_mass
num_events
epsilon
alpha_D
scattering_channel
```

---

# Citation

If you use BdNMC in published work, please cite:

```bibtex
@article{deNiverville:2016rqh,
  title={Dark Matter Production through Proton Bremsstrahlung},
  author={de Niverville et al.},
  eprint={1609.01770},
  archivePrefix={arXiv},
  primaryClass={hep-ph}
}
```

and any additional papers describing the specific production or scattering models used in your analysis.

---

# Troubleshooting

### Missing Submodule

```bash
git submodule update --init --recursive
```

### Build Errors

```bash
cd build
make clean
make main
```

### No Events Generated

Check:

- Production channel configuration
- Detector position and geometry
- Output paths
- Energy cuts
- Physics model parameters

---

# License

Add license information here.
=======
BdNMC is a Monte Carlo event generator for light dark matter produced in proton fixed-target experiments. It
simulates meson decays, proton bremsstrahlung and parton-level production of a mediator, the propagation of dark
matter to a detector, and its scattering there. Full documentation of the physics is in the appendix of
[arXiv:1609.01770](http://arxiv.org/abs/1609.01770).

## Quick start

```bash
git clone https://github.com/pgdeniverville/BdNMC.git
cd BdNMC
git submodule update --init --recursive   # BdNMC_LANL: required by the build
./bin/BDNMC parameter.dat
```

- **What `bin/BDNMC` does:** builds `build/main` with `make` if needed, then runs it on each parameter card given;
  with no argument it uses `parameter.dat`.
- **Card paths:** relative to the directory you run it from.
- **Run directory:** BdNMC runs from the repository root, where it finds `data/`.
- **Sample card:** `parameter.dat` is a commented example that ends with the result to expect.

The makefile sets no optimisation flag. For a faster build, see
[docs/install-and-quickstart.md](docs/install-and-quickstart.md#stock-bdnmc-c).

## Documentation

| Page | Content |
|---|---|
| [docs/install-and-quickstart.md](docs/install-and-quickstart.md) | building and running stock BdNMC; installing and running the GPU port |
| [docs/parameter-card.md](docs/parameter-card.md) | every parameter-card option: keys, blocks, defaults, allowed values, parser behaviour |
| [docs/gpu-validation.md](docs/gpu-validation.md) | how the GPU port is validated against stock BdNMC, and the results |
| [docs/gpu-performance.md](docs/gpu-performance.md) | throughput of stock BdNMC and of the GPU port |
| [docs/test-environments.md](docs/test-environments.md) | the hardware and software the tests ran on |

## GPU port

[`gpu/`](gpu) holds `bdnmc-jax`, a batched JAX port of part of BdNMC that runs on GPUs and CPUs. It reads the same
parameter cards and is validated statistically against this code.

**Implemented and validated:**
- pi0 and eta decay with Sanford-Wang or BMPT production, on-shell and off-shell (off-shell validated for pi0);
- meson decay from a `particle_list` (normalisation and decay products validated; see
  [docs/gpu-validation.md](docs/gpu-validation.md#particle_list) for the parent histograms);
- proton bremsstrahlung (`V_decay` with `proton_brem`);
- sphere and cuboid detectors;
- `NCE_electron` scattering.

**Output:** stock's text event format or HDF5.

**Throughput:** on one NVIDIA A100, with HDF5 output, in float64 (the validated configuration) 120-820x one core of
an optimised stock build on the pi0 cards (depending on the card and the parent sampler) and 96-269x on the brem
cards; in float32, the default, about 1.6-2x more (213-548x on the brem cards). A V100 runs at 55-75 % of an A100.
A whole 8-GPU node does 7.5-52x the work of its 128 CPU cores running stock (float64). See
[gpu/README.md](gpu/README.md).

## Layout

| Path | Content |
|---|---|
| `src/` | BdNMC sources |
| `BdNMC_LANL/` | submodule with the `DMNscattering` sources |
| `build/makefile` | build of `build/main` |
| `bin/BDNMC` | build-and-run script |
| `data/` | tables read at run time (`rratio.dat`, `delta_production_form_factor.dat`), an example Sanford-Wang parameter file (`sanfordwang_parameters.dat`) and an example card that writes a Burman-Smith particle list (`bmpt_gen.dat`) |
| `parameter.dat` | sample parameter card |
| `Parameter_Card_Generator.py` | helper that writes and runs modified cards |
| `docs/` | documentation |
| `gpu/` | JAX port |
