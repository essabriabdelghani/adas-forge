# P0.4.5 | Independent component results and event evaluation

[Provenance and commands](p04_5-dataset-integration.md) · [Nexar experiments](p04_5-optimization-report.md) · [Decision](p04_5-acceptance.md)

## What independent observations show

External component evaluation used 37,670 front-center records across three five-second samples at each of two US sites. Results are for a two-tick forecast (200 ms) of video-derived road coordinates. Holding the latest point is the fixed comparator. No parameter was fitted on US-101. Each row uses the same eligible observations for both methods. Censored forecasts are counted separately. Values are mean absolute errors in meters. A lower error indicates better agreement with the transcription.

| Site and role | Coordinates | Scored | Censored | Lateral hold | Lateral trend | Longitudinal hold | Longitudinal trend |
|---|---|---:|---:|---:|---:|---:|---:|
| I-80 development | Road | 1,347 | 1 | 0.02449 | 0.01836 | 1.42099 | 0.07189 |
| I-80 development | Relative to moving point | 1,335 | 1 | 0.03630 | 0.02983 | 0.48576 | 0.11637 |
| US-101 validation | Road | 1,612 | 5 | 0.02879 | 0.02440 | 2.19997 | 0.08177 |
| US-101 validation | Relative to moving point | 1,600 | 5 | 0.03556 | **0.03619** | 0.50935 | 0.12016 |

The extrapolator improved road-coordinate error on both sites. Relative lateral mean absolute error worsened slightly on US-101 even though median absolute error fell from 0.01783 to 0.01628 m. Subtracting two extrapolated positions can compound error. The result does not support a general claim that this method improves lateral compensation. Do not interpret the displayed precision as sensor resolution.

The transcriptions and timing come from [FHWA NGSIM](https://doi.org/10.21949/1504477), 2016, accessed 2026-12-28 via US DOT ITS DataHub. Filtered samples, coordinate differences and derived error summaries are described in the [integration record](p04_5-dataset-integration.md), with attribution and [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). No raw data is distributed here.

The overlapping actors, common recording intervals and repeated pair membership invalidate independent-row inference. Three short intervals per site do not justify confidence intervals for generalization to new drives. Human labeling uncertainty, smoothing, camera errors and temporal dependence remain unquantified. These comparisons use the same mathematical trend estimator as the optical experiment, applied to different quantities. They cannot validate YOLOX detection, true camera motion, target identification or the optical decision.

## Independent AEB metrics

| Endpoint | Result and denominator |
|---|---|
| Actor-specific box and track performance | Unavailable. No aligned independent visible boxes and predicted tracks for the same video. |
| Event anticipation and lead | Undefined. Zero independently adjudicated event ledgers supplied. |
| False-positive rate | Undefined. No independently reviewed negative hours. NGSIM tracks have no inferred normal label. |
| Event precision, recall, F1 and per-drive scores | Undefined. No independent response obligations or matched predictions. |
| Scenario correctness, braking and avoidance | Untested. Zero independently evaluable trials or synchronized command and actuator records. |

The [per-video CSV](p04_5-per-video-results.csv) contains historical Nexar scores only. Each clip has one binary label, no independently labeled responsible actor and no verified negative exposure interval. A per-clip confusion outcome can be given on that benchmark. Reporting its whole-clip F1 as independently validated event F1 would be misleading.

## Executable event scoring contract

The [scorer](../backend/app/vision/p045_truth.py) accepts one endpoint at a time. Use versioned engineering requirements and independent verification to fix the operating domain, trigger, endpoint, admissible windows, sensor synchronization error, IoU and persistence criteria before inference. Establish tolerances from spatial repeatability, calibration, clock budgets and the permitted response envelope. Do not derive a window from observed alarms. No numerical safety policy has been approved here.

- Alignment admits one reference frame within the absolute time residual plus both timing uncertainties. Ambiguous clock joins fail. In each frame, match compatible classes above or at the minimum IoU by maximum cardinality then maximum quantized total IoU. Stable ID order makes ties reproducible. Equal-optimal identity alternatives cannot supply definite support.
- Count a matched sample toward `min_samples` only when the full time intervals of both frames fall inside `[max(truth.start, decision − history_ns), decision]`. Each interval runs from `t − uncertainty` to `t + uncertainty`, inclusive. The frame audit records both uncertainties in nanoseconds alongside candidate overlaps and detector scores.
- Check every observation of the track whose timestamp falls in that window for a consistent actor. A sample spanning a boundary can still reveal an identity conflict. A missing, ambiguous or post-decision reference leaves the identity unresolved, even if earlier matches met the sample count.
- A definite hit requires the right actor and event type. The earliest possible response must be at or after the latest window start and the latest response at or before the earliest window end. Completely disjoint intervals are early or late. Boundary overlap is uncertain. Report the reference interval minus the response interval as lead bounds.
- Match events and episodes one-to-one by maximum cardinality, then minimum sum of absolute midpoint residuals with deterministic sorted ties. Each additional episode, wrong actor or mistimed episode costs an FP on reviewed exposure. A missing required response costs an FN. Missing sealed files fail admission. Explicit empty streams keep the drive and its misses.
- On complete drives report strict counts with no credit for unresolved edges and a separate optimistic one-to-one sensitivity bound including possible edges. These are assignment bounds, not statistical intervals. On incomplete exposure withhold precision, recall and F1 and count unresolved episodes separately. Count affected negative drives, negative episodes and rate per reviewed negative hour separately from positive-window errors.
- Compute precision = TP/(TP+FP), recall = TP/(TP+FN) and F1 = 2TP/(2TP+FP+FN) per drive and pooled over complete drives. Return null for zero denominators. Detector confidence remains distinct from actor evidence and event probability. No calibrated collision probability exists.

[Software tests](../backend/tests/test_p045_truth.py) cover synthetic clock skew, uncertain boundaries, overlapping assignment choices, ties, wrong actors, duplicate and missing episodes, leakage, hashes and a sealed holdout. They provide no empirical event accuracy. For a future study, predeclare independent drive or incident clusters, sample-size and precision requirements, weighting, confidence level, paired resampling method and seed before releasing final labels.
