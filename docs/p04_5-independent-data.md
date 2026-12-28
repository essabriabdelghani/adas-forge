# P0.4.5 | Independent data selection

28 December 2026 · [Integration and provenance](p04_5-dataset-integration.md) · [Results](p04_5-ground-truth-results.md) · [Decision](p04_5-acceptance.md)

The only new external source admitted was a bounded extract of the US Federal Highway Administration's Next Generation Simulation (NGSIM) vehicle trajectories. Its public license supports a reproducible component check without project-specific registration. **No independent AEB encounter corpus was obtained.** No source below was joined to a Nexar clip, used to train YOLOX or supplied to the vehicle solver.

## Decisions on the five candidates

These decisions supplement the [P0.4.4 source assessment](p04_4-dataset-assessment.md). Access and permissible purpose are separate questions from annotation completeness.

| Source | Best supported question | Access and disposition for this run |
|---|---|---|
| SHRP 2 NDS | Highest priority for crash, near-crash and baseline exposure. [Event reduction](https://vtechworks.lib.vt.edu/bitstream/handle/10919/70850/SHRP_2_CrashNearCrashBaselineReport_4-25-16.pdf), video, vehicle channels and forward radar could relate events to driver behavior. Check target IDs, synchronization, calibration, signal availability and command attribution per trip. | [InSight](https://insight.shrp2nds.us/userAccess) and [TRB](https://www.trb.org/StrategicHighwayResearchProgram2SHRP2/SHRP2DataSafetyAccess.aspx) describe controlled research access. No qualified-researcher clearance, institutional data-use agreement or approved processing environment was available. No restricted data acquired. |
| Waymo Open Dataset | [Perception](https://waymo.com/open/about/) has timed detections, visible boxes, tracks, poses and calibration for projection and association tests. It lacks a verified AEB intervention obligation for these tests. | Sign-in and [noncommercial agreement](https://waymo.com/open/terms/) required, including downstream restrictions. No authorized acceptance. No operational use or real-vehicle performance inference. |
| Argoverse 2 Sensor | [Cuboids, maps, pose and camera timing](https://www.argoverse.org/av2.html) support lane-relative and pass-versus-entry studies. Require visibility checks for projected cuboids. No independently verified braking endpoint identified. | [Argo terms](https://www.argoverse.org/about.html) apply on download or use. CC BY-NC-SA 4.0, attribution and re-identification restrictions apply to data. Code has separate terms. Project eligibility for this noncommercial license was unconfirmed, so no download. |
| nuScenes | [Instance-linked cuboids, calibration, poses and radar](https://github.com/nutonomy/nuscenes-devkit/blob/master/docs/schema_nuscenes.md) support geometry checks. The 2 Hz labeled keyframes do not resolve the observed sub-frame margins. | [Registration and login](https://www.nuscenes.org/nuscenes?frame=0&sceneId=scene-0001) and [noncommercial conditions or commercial licensing](https://www.nuscenes.org/data-format) apply. No authorized account or license established. |
| DoTA | [Anomaly intervals, categories and actor tracks](https://github.com/MoonBlvd/Detection-of-Traffic-Anomaly) offer candidate labeling material. An event may involve only bystanders. Selected anomaly clips do not establish negative exposure or ego braking. | Authors describe obtaining permission to share extracted clips. A downstream license for this project's use and publication of results from the relevant videos and labels was not established. No video reconstruction, downloads or credential use. |

## Additional public source

[US DOT's data dictionary](https://data.transportation.gov/d/8ect-6jqj) documents synchronized roadside video transcription, timestamps and front-center coordinates. The [federal catalog entry](https://catalog.data.gov/dataset/next-generation-simulation-ngsim-vehicle-trajectories-and-supporting-data) identifies **CC BY-SA 3.0**, which permits use with attribution and requires share-alike for distributed adaptations. See the [license](https://creativecommons.org/licenses/by-sa/3.0/). This is the observational release, distinct from synthetic NGSIM variants.

U.S. Department of Transportation, Federal Highway Administration (2016). [Next Generation Simulation (NGSIM) Vehicle Trajectories and Supporting Data](https://doi.org/10.21949/1504477). Provided by ITS DataHub through Data.transportation.gov. Accessed 2026-12-28. Changes include field and interval selection, grouping, relative-coordinate differences, prediction and aggregate error statistics. Any adapted NGSIM data in these reports is available under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). No endorsement implied. Raw records remain local.

The traffic camera reference is external to the project. Its positions are video-derived estimates. The extracts contain no dashcam images, calibrated camera-to-vehicle transformation, vehicle yaw, controller telemetry, verified hazard times, brake receipt or measured deceleration. The nearest forward point in road coordinates may be in another lane. These limitations rule out event scoring, safety acceptance and a vehicle-specific simulator comparison on this source.

## Acquisition priority

Obtain a rights-cleared, blinded event and exposure sample with independent actor trajectories and documented missingness. Request synchronized instrumented trials for controlled response measurement, including turn, cut-in, obscured entrant and nonconflict pass cases. Resolve eligibility and rights before opening any restricted source. Freeze drive, incident and actor groups before releasing predictions or labels. A repository push conveys no external data rights.
