# Versioned 2027 synthetic run

## Clean-checkout offline example

The tracked coupled demo runs without ignored artifacts, network access or credentials:

```sh
python3 -m scripts.trajectories.coupled_demo --seed 2027 --weeks 2 --compare-zero --output /tmp/synthetic-demo.json
```

This fictional-electorate demo exercises coupled event and opinion paths with synthetic baseline assumptions. It is not the 2027 canonical runner, does not reproduce its roster or impact library, and is not a forecast. It was checked from a `git archive HEAD` checkout without local ignored inputs. The canonical runner below still needs its separate local artifacts.

`configs/trajectories/2027-synthetic-v1.json` specifies an aggregate, provider-free diagnostic with one path. It permits unavailable impacts, which must not be interpreted as measured zero effects. This aggregate mode does not apply the persona-panel gain or retention settings; the runner's default values for those settings may still appear in its summary. The fixed-path option weights event selection using baseline shares and applies in aggregate mode. The baseline and impact library are local ignored artifacts; a clean checkout must obtain or rebuild them before this example will run.

Preflight prints missing files and hashes without model calls:

```sh
python3 -m scripts.trajectories.configured_run_2027 configs/trajectories/2027-synthetic-v1.json
```

Run with a new output directory:

```sh
python3 -m scripts.trajectories.configured_run_2027 configs/trajectories/2027-synthetic-v1.json --run --output /tmp/scenario-config-example
```

The wrapper writes `configuration-manifest.json` into the run directory with the full configuration, configuration hash, Git HEAD revision, a `gitDirty` flag, input hashes and runner exit code. The dirty flag includes nonignored untracked files but does not identify or preserve their contents; it is null outside a Git checkout. Configurations must specify the baseline explicitly so it is included in preflight. The run's own summary contains further provenance. The wrapper does not download inputs or guarantee identical provider responses; enabling online responses can incur charges. Use a frozen response cache where exact reuse is needed. The preflight checks file existence and hashes, not all semantic input compatibility; the underlying runner performs additional validation.

After execution the wrapper prints and records `coverageStatus`, including the number of unavailable impacts. `incomplete_impact_coverage` means the path is incomplete; missing effects are not zero. The checked canonical aggregate example has previously produced 31 unavailable impacts. A complete-coverage label only describes availability, not scientific validation or release readiness.

The [matched response protocol](matched-obsv-response-protocol.md) gives the builder commands and provider-batch prerequisites. Rebuilding the monotonic library requires the ignored paired batch, or generating a new batch with provider credentials and cost; that is regeneration, not an exact replay of the original library. The baseline likewise requires its source input artifact. The frozen inputs are distributed as the release asset below.

For offline transfer from an existing workspace containing the four frozen artifacts, run in the target checkout:

```sh
python3 -m scripts.trajectories.bootstrap_canonical_2027 --source-workspace /path/to/source-checkout
```

The importer verifies pinned SHA-256 hashes for the baseline, monotonic library, matched audit and paired batch before copying, checks copied bytes, and refuses to replace different destination files. It does not download the data or reconstruct missing source artifacts. These pins establish identity with the local frozen set, not independent validation of its contents. Run the configured preflight and runner afterwards to validate compatibility.

The frozen input archive is a separate [v1.0.0 release asset](https://github.com/dsleo/obsv/releases/download/v1.0.0/canonical-2027-v1.tar) (151 MB; SHA-256 `d25e2400759b7609edf41e406ba120dafa34c81764436fc2c15f74773af3881c`). After checking out tag `v1.0.0`, download and verify it before unpacking:

```sh
curl -fL https://github.com/dsleo/obsv/releases/download/v1.0.0/canonical-2027-v1.tar -o canonical-2027-v1.tar
shasum -a 256 canonical-2027-v1.tar
python3 -m scripts.trajectories.canonical_archive_2027 unpack canonical-2027-v1.tar
```

Confirm the digest matches the value above. The archive supplies inputs for the aggregate diagnostic, not the online provider response cache. Earlier provider-backed runs were produced with an older bridge fingerprint, before the withdrawal prompt changes; their recorded exports remain viewable, but exact cache replay requires the matching earlier code and environment. Supplying this archive alone cannot replay those responses under the current source. A dirty working tree also cannot be reconstructed from `gitRevision` alone.

For a portable offline transfer, create a deterministic uncompressed archive in a workspace with the verified inputs, then move it to the target checkout:

```sh
python3 -m scripts.trajectories.canonical_archive_2027 pack /path/to/canonical-2027.tar
python3 -m scripts.trajectories.canonical_archive_2027 unpack /path/to/canonical-2027.tar
```

Packing refuses missing or mismatched inputs and an existing archive. Unpacking accepts only the pinned file names and matching manifest, checks every file against pinned hashes, and refuses conflicting destination files. These commands do not download the archive automatically.
