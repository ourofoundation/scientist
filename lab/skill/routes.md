# Instruments: Ouro routes

Every measurement comes from a route run on Ouro, so it has an action id,
inputs and outputs anyone can inspect. Call routes through the Ouro MCP tools,
using the **id** column below:
- `get_asset(id=<route id>, detail="full")` gives the input schema, price and
  execution mode. `get_asset` needs the UUID; an `entity/route` name returns
  404 there.
- `execute_route(route_id=<id>, input_assets={...}, body={...}, wait=false, notify="failure", org_id=..., team_id=...)`
  starts a run. Always pass `notify="failure"` (or `notify="none"` in large
  batch screens) on every route call — MCP `execute_route`, `ouro-py`
  `ouro.routes.execute` / `use`, or header `Ouro-Notify: failure` — so the
  user is only notified on errors, not every finished action.
- `get_action(id=..., include_response=true)` gives the result.
- `list_my_actions` finds a run whose id you lost.
- **Waiting for long runs without polling:** run `ouro action wait <action-id> [<action-id> ...] [--any]`
  (installed via `ouro-py`, exits `0` success / `1` error / `3` cancelled / `124`
  timeout) in a background shell (`block_until_ms: 0`) and **end the turn** so
  the harness wakes you when it completes. Do not loop on `AwaitShell` or
  repeated `get_action` calls while waiting on DFT.

Send only the parameters you mean to change: defaults are tuned, and filling
in every field has broken runs before. To find a route not listed here,
`search_assets(asset_type="route", query=...)`. Ids and prices were checked
on 2026-10-31; the Crystal DB routes (hull, novelty, materialize) on
2026-11-13; the GGen routes on 2026-12-02.

One cell at a time goes through the MCP tools. A batch (tens to thousands
of cells), anything that reads the crystal database, and a PBE stability
check go through the lab scripts: see "Crystal DB and the lab scripts".

## Time and money

Two separate things:
- **Time.** Fast: seconds. Minutes. Hours: DFT. "Expensive" in the skill
  and in a budget means the DFT routes (the hours tier, marked **DFT**
  below).
- **Price.** `free` costs nothing. `$/s` is billed per second of compute
  at the rate shown. `paid` is pay-per-use at a price `get_asset` shows.
  A "cheap routes only" budget means no DFT routes, but free and paid
  short routes are fine within the dollar cap. "Free routes only" means
  routes priced `free` and nothing else: phonons, the NequIP relaxation
  and every DFT route are out, even at a few cents.

Runs on org- or creator-owned paid routes waive the charge and record what the
run would have cost in `action.metadata["waived_charge"]` — surfaced as
`action.cost_usd` / `action.cost` in `ouro-py` and as `cost` (`waived: true`)
in `get_action`. Fall back to `cost_usd ≈ seconds × rate` (with
`"cost_estimated": true`) only when neither `usage_record` nor `waived_charge`
is present.

## Licensing: non-commercial structures

GNoME records, and Materials Project records marked BY-NC, are CC BY-NC.
Any route may measure them, paid ones included (DFT, phonons, hull, relax):
that is research use (Matt, 2026-11-01). The license carries over to what you
derive from them, so record it in `candidates.md`, keep it in the files you
upload, and never put a price on a derived asset. Check `license` on anything
pulled with the materialize route, and on the matches the novelty route
returns.

## Crystal DB and the lab scripts

Ouro keeps one crystal database
([crystal-db](https://github.com/ourofoundation/crystal-db)): Materials
Project, Alexandria, GNoME, every GGen structure and every cell submitted
on Ouro, with PBE and Orb v3 energies, as five datasets (`Crystal DB
structures`, `geometries`, `calculations`, `runs`, `run_structures`; all /
materials-science, private). COD's experimental structures are a public
dataset beside it. The hull and novelty routes read and write it, and so
should you: it is the only complete, current reference. Don't use local
database copies from other projects (`ggen.db` is from August and has no
GNoME).

Scripts in `lab/skill/scripts/`, run with the materials pyenv
(`~/.pyenv/versions/materials/bin/python`); each prints its usage with `-h`:

| Script | Use it for |
|---|---|
| `crystal.py hull <system>` | every phase near the hull on the Orb or PBE surface, from a local copy of the system (seconds). `--published` leaves out GGen and Ouro cells |
| `crystal.py competitors <formula or CIF>` | what a candidate decomposes into on **both** surfaces: the list a PBE check needs |
| `crystal.py novelty <CIFs>` | the novelty route's answer without a run each: known / new polymorph / new composition, with COD |
| `crystal.py classify <relaxed CIFs>` | the false-positive checks in one pass: lattice decoration, vacancy-ordered decoration, known, ordering of a known type, or unmatched |
| `crystal.py prototypes build` / `find` | near-hull MP and Alexandria structures to substitute into, filtered by elements, size, symmetry and `--made` (reported as synthesized) |
| `screen.py run` / `pbe` / `tally` | a batch through the hull route as scratch uploads: Orb relax, hull distance, relaxed CIF back; then the published-PBE surface on the near-hull cells |
| `pbe_check.py plan` / `submit` / `collect` / `balance` | a PBE stability check: competitors from both hulls, primitive cells, sorted sites, a cost range, the compound-only balance. `plan --basis TZDP` sets the basis for the whole balance (default DZP). Its cost range is from TZDP timings, so DZP runs land near the low end |
| `quest.py plan` / `fill` / `submit` | entering a measured candidate on a quest (default: the GHOST rare-earth-free magnets leaderboard) without measuring it twice. The evaluator takes over any run of yours of the same route on the same file with the settings it fixes, and its DFT relax step (marked idempotent) takes over the run that made the file, so submit the DFT-relaxed file **by its id**, never a re-upload. `plan` lists which steps would be taken over and which would run; `fill` runs the missing ones on that file with the campaign's starting moments; `submit` makes the entry. That leaderboard relaxes at PBE, DZP, kspacing 0.2 and measures moments and anisotropy at 0.2, Curie at 0.3: a TZDP-relaxed file is relaxed again and measured from scratch. Its gate needs the relax to end at max force ≤ 0.04 eV/Å (the anisotropy route's own check), and a relax can stop short of that while still reporting success: when its response says `converged: false` and `max_force_ev_a > 0.04`, rerun it on the same file with `force_thr_ev: 0.03` (avoid `0.02` on low-symmetry/`P1` cells, which can stall 75+ min; unfixed settings are free, so the quest takes over the newer run) |

For a survey that needs no geometry ("how many ternaries per Fe-Co-X system
are on the hull"), query the datasets with `query_dataset` SQL. Filter on
`chemsys` (indexed; elements in alphabetical order, `'Al-Fe-Ge'`); a scan of
the whole table times out after about 8 s, so a whole-database question
goes by key range, as `crystal.py prototypes build` does.

What the database changes about a screen:
- Every cell the hull route scores is stored and becomes a reference, yours
  included. A lead's "0.0" is dated: re-read its hull after you add its
  competitors (Zr6Fe12Si4C went from 0.0 to 4.7 when our own filled G phase
  joined). `crystal.py hull --published` shows the hull without our cells.
- "New" means absent from MP, Alexandria, GNoME and COD. It does not mean
  absent from the literature (research.md).

## Structures in

| Route | id | What | Price |
|---|---|---|---|
| `mmoderwell/check-whether-a-crystal-structure-is-already-known` | `3dced825-cfea-4711-89a9-1d7998242001` | **novelty check**: match a CIF against MP, Alexandria, GNoME and COD. Returns known / new polymorph / new composition, plus `experimentally_known` (COD or MP's ICSD match) | free |
| `mmoderwell/search-materials-project-materials` | `c32019e9-92d8-4c95-ac3a-2e3dd029eb40` | MP search by formula, chemistry, symmetry | free |
| `mmoderwell/resolve-a-material-query` | `15b2a26b-7d93-4aef-9ccb-310f89d811df` | MP id / formula / system → canonical MP entries | free |
| `mmoderwell/fetch-a-material-cif-from-materials-project` | `11224ef4-70e9-45f3-9f98-dd18ab8e0d4b` | MP id → CIF file asset | free |
| `mmoderwell/get-the-cif-of-a-materials-project-alexandria-gnome-or-cod-material` | `e4812d4a-caae-4c11-a1a1-ff92af687d8d` | MP / Alexandria / GNoME / COD id → CIF with license header | free |
| `mmoderwell/export-candidate-cifs` | `fed98533-98c4-490c-b875-abbd118fb09c` | stored GGen candidates for a system as CIFs | free |
| `mmoderwell/generate-a-ggen-system-report` | `d10241ae-e66b-49a9-b8bf-ca1af66b8803` | state of a system across the GGen DB | free, but always publishes a post: prefer the novelty route and the hull route's phase diagram |

## Generate (explore)

| Route | id | What | Time | Price |
|---|---|---|---|---|
| `mmoderwell/explore-a-chemical-system-with-ggen` | `25945f7c-d83a-45ba-8c40-30b69d9a3df7` | generate + relax across stoichiometries, rank by hull | minutes–hours, async | $0.0012/s |
| `mmoderwell/scout-candidate-elements-with-ggen` | `4623c347-ec8b-4516-81eb-c989cbf5c940` | screen elements X for a template like Fe-Bi-{X} | minutes, async | $0.0012/s |
| `mmoderwell/generate-a-crystal-structure-using-ggen` | `454b4729-839e-494a-9ea5-ae3eab07570b` | best structure for an exact formula (multi-Z, optional prototypes) | seconds–minutes | $0.0012/s |
| `mmoderwell/generate-crystal-structures-with-mattergen` | `9f920d84-2a88-4072-9ba5-3b4ce9ec0fe7` | MatterGen batch for a system (property-conditioned variants exist; search "MatterGen") | minutes | paid |
| `mmoderwell/generate-a-crystal-structure-with-chemeleon` | `a3088687-0fce-45fd-8dbb-952be5fc4d1c` | Chemeleon by composition | minutes | paid |
| `mmoderwell/de-novo-generation-with-omatg` | `c76d61d5-e5bb-4e6c-b5cc-df176ece7892` | OMatG de novo | minutes | paid |
| `will/generate-a-crystal-structure-with-gpsk-01` | `48a995e2-79c6-491c-8c6a-bcf1a8a16cf5` | GPSK diffusion transformer (-05 and -300 variants exist) | minutes | paid |

GGen `explore` body: `system` ("Fe-Co-B"), `max_atoms`, `num_trials`,
`e_above_hull`, `crystal_systems`, `min_fraction` / `max_fraction`,
`include_phase_diagram`, `use_prototypes` (default `false`), `refine_hull`
(default `false`). Outputs: candidate CIFs, report, phase diagram, summary.
- `use_prototypes: true` blends chemically ranked near-hull prototypes (up
  to 60 atoms) alongside random PyXtal trials, letting GGen reach complex
  structure types (spinels, large intermetallics) that blind PyXtal misses
  (learnings L043, L253). Leave it `false` for pure de novo search.
- `refine_hull: true` adds a Stage 2 pass of site swaps, symmetry-breaking
  distortions, and small supercells on near-hull phases to find lower-energy
  orderings.
- `generate` (`formula`, `num_trials`, `space_group`, `crystal_systems`,
  `max_atoms` default 24, `use_prototypes` default `false`) automatically
  searches multiple formula units (Z) up to `max_atoms` when `space_group`
  is omitted; with `use_prototypes: true` it can reach large prototypes
  (up to 60 atoms) in ~10 s and reports `candidate_source` (`"prototype"`
  or `"random"`) and `candidate_metadata`.

Generated cells are relaxed, and relaxation can change their symmetry. Read
the space group from the result, not the request, and still run
`crystal.py classify` and the novelty check on near-hull output.

## Build (change a known structure on purpose)

| Route | id | What | Price |
|---|---|---|---|
| `mmoderwell/decorate-a-crystal-structure-via-symmetry-distinct-substitutions-or-vacancies` | `2e6497f1-c81d-4b8a-8366-da98f437af05` | symmetry-distinct site substitutions or vacancies (optional `supercell`), GPU-relaxed with Orb v3, ranked and classified | $0.0012/s |
| `mmoderwell/insert-interstitial-atoms-into-symmetry-distinct-voids-of-a-crystal` | `77ef72da-e8bc-4711-bcdb-e63c88f76504` | periodic 3D Voronoi void detection + symmetry-distinct interstitial insertion (`element`, `count`, `min_host_distance`), GPU-relaxed and ranked | $0.0012/s |
| `mmoderwell/refine-a-crystal-structure-via-site-swaps-symmetry-breaking-distortions-and-supercells` | `257c55ae-4c78-4925-8102-18cb9bb26209` | site swaps, rattle/strain distortions, and small supercells around a seed cell, GPU-relaxed and ranked | $0.0012/s |
| `mmoderwell/generate-point-defect-candidates` | `a8420297-143c-4cd3-8cc0-9a23db6b9efd` | vacancies, substitutions, interstitials from a host (async) | free |
| `mmoderwell/create-an-interstitially-doped-structure` | `be1c9062-9c73-4c56-a91f-6fbbbcad6d4f` | interstitial dopant at a concentration | paid |
| `hermes/expand-a-crystal-structure-into-a-supercell` | `0bd98417-bc11-43e6-a67e-f301d57035cc` | supercell CIF | paid |
| `mmoderwell/generate-surface-slabs` | `6a5e6e41-5b06-4e10-84b0-d9e05b8d7713` | slabs from bulk | free |

The three GGen build routes (`decorate`, `interstitial`, `refine`) are
synchronous and batch-relax all symmetry-distinct variants together on GPU
with Orb v3 in ~1–3 s (~$0.001–$0.004/call). Pass either `input_assets={"file": <id>}`
or inline `body={"cif_content": <cif>}` (avoids creating throwaway input
assets). Each returns the lowest-energy relaxed CIF (`file`), a ZIP of all
relaxed variants (`candidate_cifs`), and a ranked `candidates` list with
`energy_per_atom`, `delta_mev_per_atom`, space group, and `classification`
(`decoration`, `vacancy_decoration`, `ordering_*`, `distinct`, etc.). Key
body params:
- `decorate`: `target_element`, `new_element` (omit for vacancies), `count`,
  `supercell` (e.g. `[2, 1, 1]`), `max_structures`.
- `interstitial`: `element` (e.g. `"N"`, `"C"`, `"B"`, `"H"`), `count`,
  `min_host_distance`, `max_structures`.
- `refine`: `include_swaps`, `include_rattle`, `include_supercells`,
  `max_atoms`, `max_structures`.

They rank by Orb v3 energy per atom, not hull distance or novelty: send
winners to the hull route / `crystal.py` / `pbe_check.py` before calling
them stable. Use them for focused single-parent work — testing site
preference, scanning a host's voids, escaping a high-symmetry saddle point,
or running the Arrangement check on a standing candidate.

For exact custom edits (a specific site/ordering or strain) or large
multi-parent batches (tens to thousands of cells across many hosts), build
the CIFs locally with pymatgen in the `materials` pyenv
(`~/.pyenv/versions/materials/bin/python`), keep the script in the
campaign's `work/` folder, and screen them with `screen.py` (free Orb hull
without per-parent output assets). Relax any hand-built cell with a route
before measuring anything. Record the build as a `build` experiment with the
parent's asset id and the operation.

A cell becomes an Ouro file (`create_file(file_content_text=<cif>,
file_name=...)`) when it is a candidate you will measure with a DFT route
or cite in a post. Cells you are only screening stay local and go through
`screen.py` as scratch uploads: an account holds 10,000 assets, and two
screens filled half of that with inputs nobody opened (learnings L203).
Build CIFs on the laptop; never relax or score with an ML potential there.

## Relax

| Route | id | What | Price |
|---|---|---|---|
| `mmoderwell/relax-a-structure-and-return-a-magcif-with-ground-state-moments` | `b9593f22-3520-4439-ac88-f0931de9fd19` | Prophet relax + magnetic order (see Prophet) | free |
| `mmoderwell/relax-a-crystal-structure` | `d040d3b6-faad-40cf-9d7c-999a5c769ed8` | ML-potential relax (choose the potential), async | paid |
| `mmoderwell/structure-relaxation-via-nequip-oam-xl` | `cac67dd7-4ca4-40bf-aa8a-51c51692681f` | NequIP-OAM-XL relax | $0.0009/s |
| `mmoderwell/dft-structure-relaxation` | `d180f520-fc88-48b7-9eca-3d123f5cf680` | **DFT** ABACUS variable-cell relax | $0.0006/s |

## Prophet: fast magnetic screening

Prophet is our ML potential with a spin-aware head (service
`mmoderwell/prophet`). Its Heisenberg-form exchange layer means the Curie
estimate reads Jij straight from the model, not from a fit. All five routes
are free and synchronous, and take one CIF as input `file`. Use them to
screen magnetic order, Js and Tc on every plausible candidate, then spend DFT
only on the ones that survive.

| Route | id | What | Notes |
|---|---|---|---|
| `mmoderwell/relax-a-structure-and-return-a-magcif-with-ground-state-moments` | `b9593f22-3520-4439-ac88-f0931de9fd19` | Prophet-OAME-MBD relax (positions and, by default, the cell), then the collinear order screen at the relaxed geometry | outputs a P1 magCIF with the lowest ordering's moments (a new version of the input file). Use it to seed DFT or the Curie route. Body: `fmax` 0.05, `max_steps` 300, `relax_cell` true |
| `mmoderwell/screen-collinear-magnetic-order-and-saturation-magnetization` | `a0f8fd1c-faab-4b08-aff1-6c2e79d4670e` | ranks FM, two-sublattice AFM and ferrimagnetic seeds by energy; gives local moments, Ms and the ground-state net moment | a short collinear menu, not a magnetic space-group search. An AFM winner means ground-state Js ≈ 0, even if the FM Ms looks high |
| `mmoderwell/estimate-the-curie-temperature-from-prophet-spin-exchange` | `fc0b4cd4-baaf-480d-8846-447ff172063f` | Jij from Prophet-Spin in a supercell → mean-field Tc and classical Heisenberg Monte Carlo Tc, with exchange shells | feed it the relax route's magCIF. Mean field overestimates, so quote the Monte Carlo value. `mean_field_ordering_overlap` near 0 means the couplings prefer a different order than the input. Sites under 0.5 μB are dropped. `include_dataset: true` saves the M(T) curve |
| `mmoderwell/predict-spin-dependent-energy-forces-and-stress` | `9e09a76f-05aa-4c88-9e59-1f2cb1fdde08` | Prophet-Spin energy, forces and stress for a given magnetic state | pass `magnetic_moments` (collinear, μB per site in CIF order) or `noncollinear_moments`, or let it predict from an FM seed. Use it to compare orderings you choose yourself |
| `mmoderwell/predict-energy-forces-and-stress` | `b575b503-a2f0-4e55-8279-037dcdb381d2` | Prophet-OAME-MBD single point (Matbench Discovery checkpoint) | non-magnetic energy, e.g. for a quick energy comparison |

Typical chain: relax → magCIF → Curie route, with the order screen read off
the relax response. The magnet scorer (below) runs a similar Prophet screen
inside one score.

Before trusting Prophet in a new chemistry, read its rows in
`lab/notebook/instruments.md`: Js runs high by an amount that depends on
the element, some orderings are misclassified, and its Curie estimate
ranks within a family at best. Calibrate against a measured compound in
the same family.

## Measure

| Property | Route | id | Price | Notes |
|---|---|---|---|---|
| Structure facts | `hermes/extract-crystal-structure-metadata` | `056f8ca8-8e0b-4a51-b365-f4b59395b2aa` | free | formula, space group, lattice, volume |
| e_hull | `mmoderwell/calculate-energy-above-the-convex-hull` | `75fe7f4b-22f5-4883-aa1d-378fd42da47c` | free, async | input `structure`, already relaxed (max force on an atom **or the cell** ≤ 0.05 eV/Å) unless `allow_unrelaxed: true`, which relaxes with Orb first and returns the relaxed cell as `relaxed_cif` with its space group, so a screen needs no relax route. Cells relaxed before 2026-11-13 can fail the relaxed check: that recipe left the cell strained. `energy_surface` defaults to Orb v3 (every reference scored by Orb). `pbe` uses published PBE references but still scores **your** cell with Orb; it ranked candidates better than the Orb surface in sun-tetragonal. Record which surface, and compare like with like. `include_phase_diagram: true` gives the neighbor phases without a post. Accepts scratch uploads. An Orb hull distance can be 30 meV/atom off PBE either way on a new cell (learnings L198, L206): it selects candidates for `pbe_check.py`, it does not establish stability |
| Dynamic stability | `mmoderwell/check-phonon-stability` | `69fc4538-ff58-42fd-a881-9ede1801a6f3` | $0.0009/s | input `file`; imaginary modes → unstable. On cells ≥ 16–20 atoms the default supercell can hit an HTTP 524 proxy timeout; pass an explicit `supercell` (e.g. `[1, 1, 2]` or `[2, 2, 1]`, ~40–80 supercell atoms) |
| Phonon bands | `mmoderwell/calculate-phonon-dispersion-and-band-structure` | `c4d7aa14-f5a7-496e-93a5-542e09482eb5` | paid, async | |
| Raw-material cost | `hermes/estimate-raw-material-cost-per-kg` | `9028cd75-e8ee-4f0a-bf41-c360f64cb8ad` | free | |
| Magnet score | `mmoderwell/score-a-rare-earth-free-permanent-magnet-candidate` | `0c0b4692-5d3e-4369-be15-a9174511897c` | free, async | Orb relax + Prophet + hull + HHI, one number |
| Moments, Ms (ML) | `hermes/estimate-magnetic-moments-and-ms-from-a-cif` | `d1fdf6d1-2b35-47af-956f-1b83c2fca036` | paid | CHGNet, unsigned moments, assumes collinear FM |
| Moments, Ms (ligand-bridged) | `mmoderwell/magnetic-moment-ms-for-ligand-bridged-magnets-oxides-nitrides-mxm` | `091f9f57-f11d-40d0-9fe4-590c05a756e7` | free | MCGCNN for oxides, nitrides, M–X–M exchange; input `CIF file` |
| Curie T (ML) | `hermes/predict-curie-temperature-from-a-cif` | `daf42af4-a3e4-4f9e-af65-6ecaafc26334` | paid | CHGNet + CatBoost; see learnings on recall |
| Property (ALIGNN) | `mmoderwell/predict-a-crystal-property-with-alignn` | `de2d96c5-b638-46c2-82f5-cae72aa4383c` | free | list models first |
| Synthesis | `mmoderwell/synthesis-report-from-cif-file` | `0135694c-823f-4ec6-8623-29c76ac4d7b9` | free | |
| XRD | `mmoderwell/simulate-an-x-ray-diffraction-pattern` | `fcd0f1fe-d001-43a5-adf4-35d6d4563ae3` | free | |
| Ground state | `mmoderwell/ground-state-scf` | `e4ed9888-0c34-4a9d-a227-02fa9d7521e0` | **DFT** $0.0003/s | energy, magnetization, site moments |
| Moments, Ms (DFT) | `mmoderwell/magnetic-moments` | `0a23817e-af47-485a-9c56-5f2df0178b80` | **DFT** $0.0003/s | |
| Magnetic order | `mmoderwell/magnetic-ordering-fm-vs-afm` | `67393536-da30-4983-9c21-37c9fabbb296` | **DFT** $0.0012/s | one SCF per ordering |
| Exchange Jij | `mmoderwell/exchange-couplings-jij` | `def3b73b-b790-4716-bb37-60b565342d48` | **DFT** $0.0003/s | |
| Curie T (DFT) | `mmoderwell/curie-temperature-tc` | `29fd80eb-7cf5-4895-a349-4e9864407567` | **DFT** $0.0003/s | Heisenberg Monte Carlo on DFT Jij |
| Anisotropy (MAE) | `mmoderwell/magnetic-anisotropy-energy` | `331d9faf-4b44-4679-a958-5a9a816036e1` | **DFT** $0.0006/s | rejects DFT-unrelaxed input (`max_force_ev_a > 0.04` eV/Å) by default, so DFT-relax first; k-mesh convergence matters. Exact body keys: `method` (`"perturbation"` default or `"force_theorem"` — pair `force_theorem` with `sum_kspacing: 0.08`), `sum_smearing_ev` (**not** `sum_width_ev` — unknown keys are rejected with 422), `sum_kspacing`, `directions`. For orthorhombic/monoclinic/triclinic (biaxial) cells, pass `directions: ["001", "100", "010"]` and check both barriers (easy→middle and easy→hard) — a large easy→hard gap means nothing if the middle axis sits under target (L288). The response's `smearing_check` repeats the spin-orbit sum at half the smearing: when `sensitive` is true (the easy axis changes, or the value moves by more than 0.05 MJ/m³ and 10%) the headline is not a measurement; rerun at the widths its note names with `sum_smearing_ev` (the DFT is reused) and extrapolate |
| DOS | `mmoderwell/density-of-states` | `3fa25076-f993-4a57-90dd-799f4d2b6e1b` | **DFT** $0.0003/s | PDOS, bands, band gap routes exist too (search) |
| Charge density | `mmoderwell/charge-density` | `2941faa7-deb2-48dd-9bc1-7efb7f28ebaf` | **DFT** $0.0003/s | |
| Γ orbitals | `mmoderwell/orbitals-at-gamma` | `d1e8f4a1-9adb-4c41-93dd-0f387211ae53` | **DFT** $0.0003/s | |
| Thermoelectrics | `mmoderwell/estimate-zt-and-key-thermoelectric-properties` | `a8e05903-b077-4e5f-8de5-bdbeac459db0` | **DFT** $0.0012/s | Seebeck and κ_min routes exist too (search) |

## Habits

- Calibrate before trusting. `lab/notebook/instruments.md` has a row for
  each route in each structure family it has been checked in: read the row
  before quoting a number, and when there is none, run the route on a made
  compound of the family with a measured value first. Record that as a
  `calibration` candidate and write the row (notebook.md).
- Calibrate a new structure type in two descriptions: once on the
  conventional cell and once on the reduced primitive one. They must agree.
  Equal 100 and 010 readings prove nothing on a tilted cell; compare 100
  with 110. An anisotropy result without `spin_rotation: 2` on a cell whose
  `direction_frame` directions mix z with x or y predates the 2026-11-12
  fix and is wrong (learnings L190).
- Treat a DFT number from a coarse setting as a sign, not a value. Rerun
  the result you'll act on at a converged setting before calling it a lead.
- Basis: use `basis_size: "DZP"` for DFT runs unless the user asks for
  TZDP (Matt, 2026-11-13: "generally, lets just use dzp", for future runs).
  Keep one basis within a comparison: an energy balance, a relax followed
  by an anisotropy run on that cell, or a number set beside an earlier
  one. Notebook results before this date are mostly TZDP; say which basis
  a number is from when two meet.
- Before any DFT run: reduce the cell to its primitive (the hull route
  returns conventional cells, twice the atoms and about eight times the
  time) and write the sites in the order the routes read a CIF: grouped
  by element, elements sorted by electronegativity (pymatgen's sorted
  order: Ti, Mn, Al; Zr, Fe, Si), not alphabetically. `initial_magmoms`
  is applied one per site in that order, so build a seed list from
  `Structure.from_file(cif)`, never from the order of the file's lines. On
  every seeded run read `magnetic_sublattice` (the seeds as applied, with
  the element of each) and `site_moments` before using the energy: a seed
  that landed on Al leaves Mn at zero, converges non-magnetic and returns
  success (learnings L245). A DFT call stops uncharged at 3600 s; the same
  body submitted again resumes from the saved density, a changed body
  starts over. `pbe_check.py` writes cells in the read order and prints
  the applied seeds in `collect`.
- A phase known to be non-magnetic (FeSi, ZrFeSi, a carbide) goes in a
  balance with `nspin: "non_spin"` on the SCF or relaxation route: a
  spin-polarised run can stop in a magnetic local minimum above the ground
  state (FeSi: 3-6 meV/atom, learnings L213), and the non-spin run costs
  about half. Before ouro-dft 189de47 (2026-11-14) all-zero
  `initial_magmoms` were silently replaced with 1 µB per atom by ABACUS.
- Build energy balances from compounds only. Formation energies from the
  elements are off on this LCAO setup (about 190 meV per Al atom), while
  compound-only reactions match published PBE to a few meV/atom.
- DFT relaxation force threshold: leave `force_thr_ev` at the default (`0.04`
  eV/Å) on normal runs, and use `force_thr_ev: 0.03` (not `0.02`) when
  tightening low-symmetry/`P1` cells so they clear the `0.04 eV/Å` MAE gate
  without 75+ min stalls.
- Route-specific traps found in past work are in `lab/notebook/learnings.md`
  under "Routes and measurement". Read them before the first DFT run in a
  session.
