# 2026-11-10 Claude: arms from shoulder points (hands-enabled sides only)

Hsinlung's yardstick: restore the source as closely as possible. Old hand_back YMCA kept hands at the source position but dropped the elbow (upper arm 15-18 deg median off source, up to 30; "M" read as flexing).
- `optional_geometry.arm_chain`: a hands-enabled arm starts at a `shoulder<Side>` point (neck root + source Neck1->Arm offset, turned with the torso line). Shoulder / upper arm / forearm share the old upper_arm+forearm total in the clip's own source proportions; directions are the true source bone directions (no width folding).
- `wrist_rotations` (hands only): soft wrist turn, penalty `optional_geometry.wrist_adapt` = 10, so a palm on the bigger drawn head stays out of it.
- YMCA after: upper/forearm 2 deg median, 90th pct 8-14, max 9-18 (was 13-18 median, max 21-32). Remaining gap is in hands-on-head frames: drawn head radius 0.18 is ~1.8x the source head, so arms cannot wrap it exactly as in the source.
- off/off path untouched (rerun in Linux torch: 5e-5 m vs the Windows result, platform float noise). wave / rub_hands / squat_down / stand_up_support_back hand_back versions and _review-ymca sheets were NOT regenerated and are stale vs this code.
- Hand is drawn like the foot: one more joint past the forearm, SAME line width as the limbs. `optional_geometry.palm_radius` removed (his call 11-10: "把小臂前面加一个关节", not a thickness question).
- Backup of previous code and YMCA result: ../_bak-shoulder-1110/

# Optional hands and segmented back

**Review limitation:** live browser inspection was blocked. `cua.getBrowser({url: 'http://127.0.0.1:8765/'})` returned `The browser access host is unavailable`. `cua.computer.launch_app({app: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'})` was rejected by automatic approval with `Computer Use was not approved to use Microsoft Edge`; no further reason was supplied. Generated pictures were inspected directly. HTTP and page-script checks passed; they do not establish live browser layout or playback quality.

**Status:** requested items 1–5 are implemented and generated. All six main sheets and enlarged detail crops were inspected. Work stopped after visual review and relevant checks. No Godot launch, Godot integration/playback edits, motion-source edits, installation, Docker use, commit, or memo update. The test server was stopped. Unrelated workspace changes were preserved, including the pre-existing mapper/parameter changes.

## What changed

- Independent per-version `hands: off/left/right/both` and `back: off/segmented`. Missing options in old previews mean off/off. Uploads snapshot the choices; existing source clips can be saved as another version without resampling FBX.
- Hands retain `handLeft/Right` as palm contact anchors. Each enabled side adds a named wrist and palm tip. The elbow-to-anchor path shares the original forearm length budget. Palm direction follows the source wrist-to-middle-finger segment relative to the forearm, under the same solved arm/elbow rotation; source wrist flexion therefore survives the solve.
- The source five-point spine is sampled by arc length into three segments, aligned to the existing torso direction, with curvature controlled separately. Their total length shares the old torso budget. Neck, head and both arms move with the chain end. Arms still start at the neck root.
- Optional geometry participates in the same contact/support/temporal solve. Head contact samples distinguish elbow/wrist/palm tip; visible arm/palm segments enter head clearance, and added points enter ground clearance. Back contacts use continuous source arc coordinates on the corresponding target segments. Head-feature observations share enabled wrist/palm geometry instead of adding another visible wrist adjustment.
- Outputs retain the original 14 names/semantics and append optional names. Version 2 metadata includes options, source identity, named points, actual edges and explicit edge role/side/radius. Each result includes parameter and option snapshots, full-precision NPZ, preview JSON, measurements, and a self-contained `index.html`.
- The import page displays source, selected target and a same-source comparison together with shared frame/time/camera controls. Drawing uses edge metadata, while old previews retain their legacy rendering path.

## Open YMCA

From this directory, double-click `start.bat`, or run:

```powershell
python server.py
```

Open `http://127.0.0.1:8765/#Ymca_Dance_hand_back`. Select `Ymca_Dance_hand_back` in the generated list if needed. Its switches read both/segmented. `Ymca_Dance_original` is the regenerated off/off counterpart; the original existing `Ymca_Dance` also remains. The comparison selector accepts either off/off version of this source. Playback, scrubbing, speed, view rotation and zoom are shared across panels.

To make another version, open either YMCA version, choose the two switches, optionally enter a name, then click **当前源 → 按所选开关另存**. The source and existing outputs remain available. Changes to switches take effect when the new version is mapped, rather than modifying an existing saved result.

For opening without the server, double-click either:

- `out/Ymca_Dance_original/index.html`
- `out/Ymca_Dance_hand_back/index.html`

These embedded players need no network requests. The server page supplies the third comparison panel and version-saving controls.

## Default regression: observed results

Before editing, all three sources were rerun with a saved copy of the then-current mapper/parameters. Each exactly matched its existing NPZ. After editing, all three were rerun with off/off and compared over every frame and all 14 points, using full-precision arrays.

| Source | Frames | FPS before/after | Maximum coordinate difference | Maximum 3D point distance |
| --- | ---: | ---: | ---: | ---: |
| Ymca_Dance | 136 | 30 / 30 | 0 m | 0 m |
| Flair | 51 | 30 / 30 | 0 m | 0 m |
| Push_Up | 47 | 30 / 30 | 0 m | 0 m |

The post-change results also match the pre-change reruns exactly. Evidence: `out/_review-ymca/default-comparison.json`, `checks.json`. The three regenerated versions end in `_original`; existing input/output folders were not overwritten. Temporary baseline copies were removed after recording the results.

## Palm parameters and visual choice

Stored in `../params.json`, under `optional_geometry`:

| Parameter | Value | Meaning |
| --- | ---: | --- |
| palm_length | 0.16 m | Wrist-to-tip centreline length |
| palm_radius | 0.02 m | 4 cm drawn diameter |
| palm_anchor_fraction | 0.5 | Anchor halfway along palm |
| back_curvature | 1.0 | Preserve sampled source curvature before length normalization |

The original limb diameter stays 10.5 cm. `out/_review-ymca/palm-style-study.png` compares 12 cm / 10.5 cm diameter, 16 cm / 6 cm diameter, and the chosen 16 cm / 4 cm diameter at YMCA frames 25, 37, 98 and 110. This is a geometry/style study using the same solved arm directions and length budget, not three independent solver runs.

**Observed:** 12 cm / 10.5 cm merges into a thick, short hand end. At 16 cm / 6 cm the palm is distinct, but its end is still visibly heavier. At 16 cm / 4 cm, frames 25 and 37 show a narrower segment changing angle beyond the forearm. Arms remain visually proportionate in the inspected dance poses.

**Judgment:** 16 cm / 4 cm gives the clearest wrist read of these three while retaining the simple stick-figure appearance. This is a visual choice, not an acceptance threshold. The final YMCA solve and all four supplemental solves use this same global setting; there are no action-specific branches or parameters.

## Generated review evidence

Every main PNG is 5520 × 712: front row, side row; 12 uniformly sampled native frames; each source pose immediately beside the corresponding target pose. Per-image `*-frames.json` records the frame numbers and options.

| Version | Frames | Sheet under `out/_review-ymca/` |
| --- | ---: | --- |
| Ymca_Dance_original | 136 | Ymca_Dance_original.png |
| Ymca_Dance_hand_back | 136 | Ymca_Dance_hand_back.png |
| wave_hand_back | 120 | wave_hand_back.png |
| rub_hands_hand_back | 90 | rub_hands_hand_back.png |
| squat_down_hand_back | 120 | squat_down_hand_back.png |
| stand_up_support_back_hand_back | 120 | stand_up_support_back_hand_back.png |

YMCA used its existing Mixamo `frames.json`. The four supplemental versions use the original `assets/animations/npz/<name>/motion.npz` and native metadata. Blender was not needed.

### Direct picture observations

- **YMCA:** raised arms, bent arms around the head, the sideways bend and the lower arm sequence remain distinguishable. In front frames 25 and 37 the new palm lines visibly separate from the forearms and change angle. The sideways-bend pose around frame 49 retains the overall dance shape. The back silhouette is slightly curved in the side row.
- **wave:** front/side frames 22, 32, 43 and 54 show the short palm changing direction against the forearm. The rest of the person remains a standing stick figure.
- **rub_hands:** frames 16–40 keep both hands together in front of the upper body. In the front view they merge visually near the neck; the side view separates their location from the torso. The larger target head and thick forearms still dominate this small gesture.
- **squat_down:** the side row through frames 43–76 clearly changes from straight standing into a curved back over the crouch. The deepest crouch still has a distinct waist corner rather than a smooth arc.
- **stand_up_support_back:** frames 22–54 retain the bent back while rising and keep the arms/hands behind the body. The side pose remains strongly forward-leaning, as does the source sequence.

### Remaining visible limitations and interpretation

**Observed:** side-on YMCA frames around 25–37 overlap the two arms/hands, so that view does not show both wrist angles clearly. Palms viewed along their own direction also appear short. Back segmentation reads most strongly in the squat/rise clips; it is subtle during much of YMCA. The hand/forearm thickness transition is plainly visible at close range. The above sheets show sampled poses, not live playback.

**Interpretation:** the source's projected overlap explains why no palm length/width choice can expose both wrists in every side view. No obvious pose collapse was seen in the requested sampled actions, so no action exception or further mapping revision was introduced. Hsinlung's visual acceptance is still pending.

## Verification and tooling

- `python check_hand_back.py` → `HAND_BACK_CHECKS_OK`. Checks exact default regression, finite/named optional geometry, palm length, shared torso/forearm budgets, per-frame source/target wrist angles, and all left/right/back-only combinations. The unilateral combinations use 12 source frames and 30 solver iterations as schema/gradient smoke checks, not full visual acceptance.
- Invalid option values, zero palm/spine segments, and nonfinite data fail with the relevant joint/frame. The importer prefixes mapping errors with the input file; the source reader also reports file/joint/frame for nonfinite values and names missing Mixamo joints.
- A synthetic held-feature smoke case verifies finite gradients/transforms through the shared visible-wrist path; it is not a reviewed held-prop motion.
- `node check_import_page.cjs` → `IMPORT_PAGE_SCRIPT_OK`: new/legacy previews, same-source synchronized comparison, save-version payload, finite canvas draw calls, and self-contained player initialization without fetch. This uses DOM/canvas test doubles, so it does not substitute for browser inspection.
- Local HTTP checks passed for `/`, `/clips`, `/preview/Ymca_Dance_hand_back`, and HTTP 400 for an invalid `/variant` option. No failed HTTP job was left behind.
- Recorded geometry checks include a lowest visible surface of −0.000269 m in `stand_up_support_back`; this is a numerical soft-constraint residual, not a visible floor penetration established by the sheets. No mapping reruns were made to optimize these diagnostics.
- Python printed the pre-existing Torch/NumPy ABI warning. The mapper's list conversions worked, and every requested solve completed. The initial enabled solve hit `Could not infer dtype of numpy.int64`; explicit integer tensors fixed it. An early sheet command ran before the enabled preview existed, returned `FileNotFoundError`, and succeeded after mapping completed.

Reusable commands from this directory:

```powershell
# First generation only; refuses to overwrite existing review versions.
python review_hand_back.py --map --sheets --palm-study
# Redraw sheets/style evidence from existing solved geometry.
python review_hand_back.py --sheets --palm-study
# Refresh named metadata/measurement/player exports without solving again.
python review_hand_back.py --refresh
```

## Changed files

- `../mapper.py`: optional geometry in the simultaneous solve; legacy off/off path retained.
- `../optional_geometry.py` (new): option validation, named geometry, arm/spine construction, contact charts and visible-edge metadata.
- `../params.json`: optional palm/back parameters only; existing values retained.
- `../head_features.py`: enabled hands share visible wrist/palm geometry.
- `../measure.py`: optional wrists and polyline back measurements; legacy measurements retained.
- `../sources.py`: actionable malformed-source errors; valid-source transforms unchanged.
- `server.py`: option snapshots, cached-FBX variants, named exports, measurements and embedded players.
- `index.html`: switches, save-version control, synchronized comparison, metadata-driven strokes and legacy compatibility.
- `review_hand_back.py`, `check_hand_back.py`, `check_import_page.cjs` (new): reusable generation/rendering and relevant checks.
- `PROGRESS-hand-back.md` (this file), the eight new result folders, and `out/_review-ymca/` evidence.

`optional-hand-back-mapping.md`, `memory.md`, `clip-setup.json`, `pose_build.gd`, `ClipPose`, `motion_bake.gd`, and all Godot files were left unchanged by this task. Historical v10 research galleries were not regenerated; the new import-tool review script consumes the named protocol directly.
