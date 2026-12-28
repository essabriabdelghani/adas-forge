# P0.4.4 | Independent dataset assessment

28 December 2026 · [Readiness decision](p04_4-acceptance.md) · [Required measurements](p04_4-physical-validation.md) · [Admission and scoring](p04_4-ground-truth-design.md)

**Recommendation.** Investigate SHRP 2 for independently coded events and exposure. Use a separately licensed perception corpus to measure actor association and geometry. Obtain synchronized instrumented trials for the physical AEB claim. No reviewed source establishes all three forms of evidence for this vehicle and controller.

This is a documentation and terms review. No external video, annotations, model weights or dataset packages were retrieved, no terms were accepted and no access request was submitted. Availability below describes the publisher's route. The files, export permissions and annotation completeness have not been verified locally. Every candidate remains outside the evaluation.

## Which question can each source answer?

| Candidate | Boxes, identity and trajectories | Time, ego motion and calibration | Conflict or control labels | Proposed use |
|---|---|---|---|---|
| SHRP 2 Naturalistic Driving Study | Event coding and forward radar data. Dense actor boxes and persistent IDs need verification or new labeling | Video, vehicle signals, accelerometry and radar. Verify timestamps, channels and calibration per trip | Coded crashes, near-crashes and sampled baselines | First choice for event definitions and comparison exposure, conditional on access |
| Waymo Open Dataset, Perception | Visible 2D boxes, 3D lidar boxes and IDs, some cross-modal associations | 10 Hz segments, pose, velocity, camera timing and calibration | No AEB event or representative normal labels established | Actor association, projection, occlusion and lateral-motion diagnostics |
| Argoverse 2, Sensor | Tracked 3D cuboids and lane maps. Projected 2D boxes need visibility checks | Timed imagery, lidar, localized pose and per-scenario calibration | No verified impact or brake labels | Lane-relative motion and distinguishing cut-ins from passes |
| nuScenes | 3D boxes, instance links and visibility fields | 2 Hz annotated keyframes, per-sensor times, poses, calibration and radar | No verified AEB events | Cross-sensor geometry checks and coarse trajectory validation |
| DoTA | Anomalous-object boxes and track IDs in image space | Sampled frames at 10 fps. No independently verified metric ego or camera reference | Anomaly intervals and categories, selected event videos | Candidate actor and boundary annotations, pending rights clearance |

A corpus without conflict labels cannot be treated as negative driving. An anomaly start cannot be substituted for a required warning instant. A different dataset's camera or motion cannot supply missing physics to a Nexar clip.

## Provenance, quality and access

### 1. SHRP 2 NDS — naturalistic event evidence

The [Virginia Tech event preparation report](https://vtechworks.lib.vt.edu/bitstream/handle/10919/70850/SHRP_2_CrashNearCrashBaselineReport_4-25-16.pdf) describes reduced crash, near-crash and baseline events, including different baseline sampling designs. [FHWA's inventory](https://www.fhwa.dot.gov/goshrp2/Solutions/All/NDS/Concept_to_Countermeasure__Research_to_Deployment_Using_the_SHRP2_Safety_Data) describes roadway video, vehicle-network signals, acceleration and forward radar. These are promising for relating observed motion to independently coded events. Driver braking and a radar return alone cannot identify an automatic intervention.

The [InSight access levels](https://insight.shrp2nds.us/userAccess) and [TRB access rules](https://trb.org/StrategicHighwayResearchProgram2SHRP2/SHRP2DataSafetyAccess.aspx) describe controlled access. Prepare a scoped data-use license request, institutional signatures, security plan and required human-subjects review. Identifiable material may require a secure enclave. Confirm current fees, export restrictions and whether running a frozen inference package within the permitted environment is allowed.

**Before use**, establish whether forward video, event boundaries, target identity, clock offsets, calibration, vehicle bus coverage and baseline selection weights are available together. Verify event-code reliability on a blinded sample. Group by driver and trip. Sampled baselines need a documented exposure design before making rates per driving hour. Missing event actor IDs require an independent annotation pass.

### 2. Waymo Open Dataset — direct image tracking benchmark

The [publisher overview](https://waymo.com/open/about/) describes 2,030 perception segments of about 20 seconds at 10 Hz. The [label specification](https://waymo.com/intl/en-ca/open/data/perception/) distinguishes tight visible-part image boxes from 3D labels. Human-verified cross-modal links are incomplete under occlusion and field-of-view differences. Camera identities lack guaranteed cross-camera correspondence. The [frame schema](https://github.com/waymo-research/waymo-open-dataset/blob/master/src/waymo_open_dataset/dataset.proto) distinguishes frame time from vehicle pose time and describes image timing and calibration.

Access requires sign-in and acceptance of the [Waymo non-commercial agreement](https://waymo.com/open/terms/). Review attribution, registered-recipient restrictions and downstream model terms. The agreement bars operational vehicle and production uses covered by its restrictions. The publisher also limits the intended use to research and cautions against evaluating real vehicle performance. Restrict consideration to separately authorized offline algorithm research.

**Before use**, pin the Perception release and camera stream. Validate frame versus camera timestamps and rolling-shutter conventions. Report direct 2D identity metrics separately from projected 3D metrics. Keep the Motion product separate. Its curated trajectories cannot simply be joined to Perception clips or counted as collisions.

### 3. Argoverse 2 Sensor — paths and lateral clearance

The [Sensor dataset description](https://www.argoverse.org/av2.html) and [dataset paper](https://arxiv.org/abs/2301.00493) describe 1,000 multimodal sequences, nine cameras, lidar, 6-DOF localization, cuboids and lane-level maps. The publisher specifies 20 Hz imagery, 10 Hz lidar and intrinsic and extrinsic calibration. Training and validation annotation coverage is defined relative to the drivable area. This matters for curbside traffic like 01486. Camera visibility and lidar cuboids can disagree. Preserve unannotated regions as unknown and distinguish cuboid interpolation from observations.

The [Argoverse terms](https://www.argoverse.org/about.html) identify CC BY-NC-SA 4.0 for data and associated documentation, separate MIT terms for code, specified attribution and a prohibition on re-identification. Check that the intended organization, purpose and exported derivatives qualify. Use only the official release route after review.

**Before use**, verify log IDs, cuboid timestamps, calibration and map alignment at the edge of the camera view. The front centre image is portrait. The old Tiny cache validator expects landscape input and a particular stride. A new adapter must preserve sensor geometry, timestamps and an inverse pixel transform. It cannot reuse the old cache identity. The Lidar and Motion Forecasting products have different fields and purposes.

### 4. nuScenes — cross-checking geometry

The [annotation description](https://www.nuscenes.org/data-format) and [relational schema](https://github.com/nutonomy/nuscenes-devkit/blob/master/docs/schema_nuscenes.md) document synchronized keyframes, instance links, visibility, sensor timestamps, calibrated sensors and localization-derived ego poses. Keyframes are annotated at 2 Hz. A .5 s interval is longer than several observed timing margins in this project. Interpolation cannot establish sub-frame brake onset. Use the visibility flags and manually inspect projected boxes, especially at image boundaries.

The [publisher download portal](https://www.nuscenes.org/nuscenes?frame=0&sceneId=scene-0001) requires registration and login. The [use description](https://www.nuscenes.org/data-format) identifies free non-commercial use and a separate commercial licensing route. Review the exact terms of the intended release and any additional vehicle-signal package independently. No access or telemetry coverage is assumed.

### 5. DoTA — temporal annotations with unresolved media rights

The [authors' paper](https://vision.soic.indiana.edu/papers/dota2022pami.pdf#page=7) describes 4,677 selected videos, one anomaly per clip, multiple annotators, event boundaries and participant tracks. The [authors' repository](https://github.com/MoonBlvd/Detection-of-Traffic-Anomaly) documents metadata, source-video reconstruction and unavailable original links. Annotation frames are sampled at 10 fps. Confirm the mapping from annotations to decoded video. The selected visible-anomaly population underrepresents late or invisible entrants, and a bystander event need not threaten the camera vehicle.

**Rights hold.** No single clearance for both annotations and all original third-party videos was established from the reviewed material. Public instructions or mirrors do not establish permission to acquire, process or redistribute the footage. Require documented annotation and source-media rights, stable identifiers and integrity checks. No use for normal-exposure estimation.

## Admission record for any future source

1. Record owner, upstream release and URL, terms version and archived text hash, permitted research purpose, authorized users, retention, processing environment, export restrictions, derivative obligations and accountable reviewer. For [existing Nexar material](https://www.kaggle.com/competitions/nexar-collision-prediction/data), keep historical local use separate from any future acquisition or redistribution review.
2. Obtain a field dictionary and a rights-cleared sample before any bulk acquisition. Confirm sensor IDs, visible versus full extents, handedness, time units, timestamp origin, pose convention, actor continuity, conflict categories, normal exposure, missing channels and independent annotation process. Reject undocumented joins.
3. Check source and scene overlap with all historical data, including re-encoded videos, adjacent clips and repeated trips. Record unresolved upstream model-training overlap. Quarantine suspected duplicates before splitting.
4. Reserve a new source-grouped evaluation set under an independent custodian. Exclude the adapter-development sample and every previously inspected clip. Keep test labels inaccessible until model, requirements and evaluation code are frozen.
5. Report admissibility by claim. A dataset may support tracking and fail eligibility for collision timing or physical braking. Withhold a claim whenever required channels, usage rights, split independence or uncertainty bounds remain unresolved.

**No external sources have been admitted.** Independent validation and physically instrumented validation both remain open.
