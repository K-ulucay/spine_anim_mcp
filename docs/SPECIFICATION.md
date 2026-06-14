# Spine Animation MCP — Technical Specification

**Version:** 0.1.0
**Target runtime:** Spine 4.2 (spine-runtimes 4.2, spine-unity 4.2)
**Scope:** PSD → rig → deterministic procedural animation → Spine editor + Unity-importable output.

---

## 1. Design philosophy

This server does **one thing well**: it turns a layered character image into a
rigged, animated Spine 4.2 project using **deterministic math**, not AI pose
guessing. The decision to exclude AI-driven pose synthesis is deliberate —
generative pose prediction produces anatomically broken results that cost more
time to fix than to author by hand. Everything here is reproducible: identical
inputs yield byte-identical outputs.

Four invariants govern every component:

1. **Deterministic.** Same parameters in → identical JSON out. No randomness, no
   model calls. Builds are reproducible and diffable.
2. **Rig-agnostic within a convention.** Generators reference canonical bone
   *roles*, not raw names. A 4-bone stick figure and an 18-bone humanoid both
   animate; missing roles are silently skipped instead of crashing.
3. **Loop-correct.** Cyclic animations (idle/walk/run) are authored so frame 0 ==
   frame N, giving seamless Spine looping with no popping.
4. **Validated at generation time.** Structural invariants the runtime reader
   assumes are checked before writing, turning silent import failures into clear
   errors.

---

## 2. Pipeline architecture

```
 PSD ──parse──▶ [PartLayer]  ──build──▶ SpineProject (skeleton)
                                  │
 animation requests ──generate────┤  (procedural engine, pure math)
                                  ▼
                          SpineProject (+ animations)
                                  │
                  ┌───────────────┼───────────────┐
                  ▼               ▼               ▼
            validate         JSON writer      atlas packer
                            (<name>.json)   (<name>.atlas + .png)
```

### Modules

| Module | Responsibility |
|---|---|
| `psd/parser.py` | PSD → flat `PartLayer` list (+ canvas size). PNG/spec fallback for offline use. |
| `psd/conventions.py` | Canonical hierarchy, layer-name → role aliases, pivot fractions. |
| `spine/schema.py` | Pydantic models = source of truth for Spine 4.2 JSON shape. |
| `spine/builder.py` | `PartLayer` → bones/slots/attachments; world→local transform conversion. |
| `spine/writer.py` | Serialise to JSON + structural validator. |
| `anim/generators.py` | The procedural animation engine (the core value). |
| `atlas/writer.py` | Shelf-pack regions → `.atlas` text + composite PNG page. |
| `pipeline.py` | Orchestration; idempotent file writes. |
| `server.py` | FastMCP server exposing the tools. |

---

## 3. The Spine 4.2 JSON contract

Field names and nesting **must** match the runtime reader exactly. Key points
the writer enforces:

- **`skeleton`** block carries `spine: "4.2.00"`, `images`, `audio`.
- **`bones`** is an ordered array; **parents must precede children**
  (topological order). Exactly one parentless bone, named `root`.
- Default values are **omitted** (translate/rotate/shear = 0, scale = 1) to match
  Spine's own export and keep diffs small.
- **`slots`** reference a bone and an optional default `attachment`; slot order
  is the draw order (PSD back-to-front).
- **`skins`** always contains a `default` skin mapping slot → attachment name →
  region attachment (`width`/`height` required; `x`/`y` offset from bone pivot).
- **`animations`** map name → `{ bones: { boneName: { rotate|translate|scale:
  [keyframes] } } }`. Keyframe `time` in seconds, monotonically increasing.
  `curve` is omitted (linear), `"stepped"`, or a 4-number bezier array.

### 3.1 Coordinate conversion

PSD is origin-top-left, +y **down**. Spine is origin-bottom-left, +y **up**. The
builder flips y (`py = canvas_h - py_psd`), computes each bone's **world** pivot
from its part's pivot fraction, then converts to a **parent-relative local**
transform for storage. This is the single most error-prone step in any PSD→Spine
tool; it is unit-tested via the antiphase-leg and topological-order assertions.

### 3.2 Joint-correct pivots

Each bone pivots at the joint that attaches it to its parent, not the image
centre — upper-arm at the shoulder, forearm at the elbow, head at the neck. This
is what makes rotation look anatomical instead of like spinning cut-outs. Pivot
fractions live in `PIVOT_FRACTION` and can be overridden per-part later via a
`<part>[pivot]` marker layer (planned, see §7).

---

## 4. The procedural animation engine

Each generator takes a `RigMap` (role → real bone name) plus named parameters and
returns an `Animation`. Generators sample continuous functions at `fps` and emit
keyframes.

### 4.1 Catalog

| Type | Loop | Method | Key parameters |
|---|---|---|---|
| `idle` | yes | sine breathing on chest/torso, half-freq head sway, arm drift | `duration`, `breath_amp`, `sway_amp` |
| `walk` | yes | antiphase leg sine, opposing arm swing, 2× bob, torso counter-rotate | `duration`, `stride`, `arm_swing`, `bob` |
| `run` | yes | walk with bigger amplitudes + constant forward lean | `duration`, `stride`, `arm_swing`, `bob`, `lean` |
| `jump` | no | explicit pose keys: crouch → launch → apex → land → settle, eased | `duration`, `crouch`, `rise` |
| `attack` | no | windup → stepped strike → follow-through; `hand` selects arm | `duration`, `windup`, `swing`, `hand` |
| `hit` | no | sharp recoil on root/torso/head then settle | `duration`, `knockback` |

### 4.2 Why this covers 2D and 2.5D

- **2D (side-view):** this is Spine's native domain. The cyclic generators map
  directly to the locomotion set a 2D game needs.
- **2.5D (depth illusion via rotation/scale/parallax):** the same rotate/translate
  timelines drive layered-depth effects. Mesh-deform and skin-swap timelines
  (needed for stronger 2.5D perspective) are format-supported and on the roadmap
  (§7); the schema already models scale timelines for the parallax/scale half.

### 4.3 Extending the engine

Add a `gen_<name>(rig, **params)` returning an `Animation`, register it in
`GENERATORS`, and document params in `server.PARAM_DOCS`. No other file changes.
Generators must: sample with `_samples`, build tracks with the `_rotate_track` /
`_translate_track` helpers, and `_merge` tracks that share a bone.

---

## 5. MCP tools

| Tool | Purpose |
|---|---|
| `import_psd_to_spine(psd_path, animations?, out_dir?, name?)` | Full pipeline: PSD → rig + animations → files. Defaults to idle+walk if `animations` omitted. |
| `animate_existing(skeleton_json_path, animations, out_dir?)` | Add animations to an existing Spine skeleton (bones auto-mapped by name). |
| `list_animation_types()` | Catalog of generators. |
| `describe_animation_type(type)` | Tunable parameters + defaults for one type. |

`animations` is a list of `{type, name?, params?}`. Example:

```json
[
  {"type": "idle"},
  {"type": "walk", "params": {"stride": 34, "bob": 4}},
  {"type": "attack", "name": "slash", "params": {"hand": "left", "swing": 95}}
]
```

---

## 6. Output guarantees

- `<name>.json` — skeleton + all requested animations, Spine 4.2.
- `<name>.atlas` — libgdx/Spine atlas, power-of-two page, linear filtering.
- `<name>.png` — packed atlas page (real part pixels when available, labelled
  placeholders otherwise).
- **Idempotent:** re-running with identical inputs overwrites with byte-identical
  content and touches no other file in the output directory.

---

## 7. Roadmap (honest status)

**Implemented and tested (Phase 1):** PSD/spec → rig → six procedural animation
types → validated JSON + atlas + PNG, end-to-end, with idempotent writes.

**Not yet validated against the Spine editor / Unity on a real PSD** — this is the
single most important next milestone. Synthetic fixtures pass; a real artist PSD
round-trip through the Spine 4.2 editor and spine-unity is required before
production use.

**Planned:**
- `<part>[pivot]` marker-layer support for per-part pivot overrides.
- Bezier curve easing on cyclic anims (currently linear/stepped) for snappier feel.
- Mesh-deform + skin-swap timelines (stronger 2.5D perspective).
- IK constraint emission (foot-lock on walk/run).
- Direct Unity export helper (see `docs/UNITY.md`): folder layout + import settings.
- Real per-part PNG extraction from PSD layers into the atlas (currently bounds-only).

---

## 8. Known limitations

- Generators assume a humanoid side-view convention. Non-humanoid rigs (vehicles,
  creatures) need their own generators.
- Atlas packs bounds, not yet real layer pixels, until PSD pixel extraction lands.
- No AI pose synthesis by design — creative/expressive one-off animations are
  still authored by hand in the Spine editor.
