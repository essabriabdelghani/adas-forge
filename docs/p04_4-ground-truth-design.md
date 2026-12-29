# P0.4.4 | Independent ground truth and evaluation design

28 December 2026 · [Data audit](p04_4-data-readiness.md) · [Measurement contract](p04_4-physical-validation.md) · [Dataset review](p04_4-dataset-assessment.md) · [Decision](p04_4-acceptance.md)

**Design status.** This is a proposed protocol for a future rights-cleared corpus. No independent scoring run, approved tolerance, production adapter or acceptance threshold exists. The executable [P0.4.4 audit](../backend/scripts/audit_p044.py) only checks the historical replay. Keep the [legacy scorer](../backend/app/vision/validation.py) and CSVs immutable.

## 1. Separate the claims

| Question | Reference | Unit and endpoint |
|---|---|---|
| Did perception find the responsible actor? | Independently drawn visible boxes and linked IDs | Detection and trajectory associations per annotated frame, including first usable sighting |
| Was the correct encounter anticipated? | Independent conflict actor, event type, visibility and timing bounds | One response of a specified type per encounter. Record onset lead and wrong-actor errors. |
| How often did an inappropriate response occur? | Exhaustively reviewed negative exposure and a defined response policy | Unmatched episodes, affected drives and rate per valid hour, separated by response type |
| Did a requirement hold? | Approved applicability and physical trigger or response measurements | One evaluable trial per requirement and defined operating condition |
| Which engineering scenarios were exercised? | Independently adjudicated scenario attributes and uncertainty | Eligible, confirmed, partial, incompatible and unsupported encounters per case |
| Does a physics model predict the response? | Instrumented trajectory and observed command, acceleration and outcome | Paired residuals on independent, in-domain cases, conditional on model validity |

Do not assign a benign label from absence of annotation. A collision, an avoided conflict and a required AEB request are distinct facts. One maneuver may be a tagged near-crash and still have no established request obligation. Evaluate each claim on its own declared population.

## 2. Freeze data, policy and software

1. **Register provenance.** Admit only a reviewed release and permitted derivatives. Assign immutable source, vehicle, driver where allowed, journey, sequence, sensor and clip IDs. Record a privacy-safe grouping key when raw identity is restricted. Hash raw assets, transformations, annotations and applicable terms. Keep protected data in the approved environment.
2. **Establish independence before fitting.** Group source recordings, adjacent windows, shared incidents, repeated actors where identifiable and re-encodes. Check exact and perceptual duplicates against historical, training and calibration material. Split by connected groups at the coarsest available unit that prevents leakage. Reserve an external source or site where feasible. Log unresolved dependencies. Exclude all current 30 clips from independent claims.
3. **Partition once.** A custodian commits a deterministic group list, stratification plan and seed before model access. Separate adapter development, calibration and final evaluation. Keep final annotations sealed. No per-case inspection, hyperparameter selection, alarm suppression, confidence calibration or model selection on final data. A viewed holdout becomes historical for subsequent development.
4. **Freeze the run.** Record hashes of split, inclusion rules, annotation release, requirements, operating domain, matching policy, model, preprocessing, code and dependencies. Include timestamp conversion, device/runtime, seeds, determinism settings, clock uncertainties and all metric definitions. A missing required approval or field stops that claim before scoring. Store each run under a fresh evaluation ID outside all historical roots with no standard replay or review writer.
5. **Run blind inference.** Expose only permitted current and past inputs. Preserve native timestamps and observed frames, including empty detections and interruptions. Cache original inputs and outputs separately by digest. No future smoothing, identities, label times or test-case parameters enter the decision. Seal predictions before joining truth.

## 3. Proposed records

Use a versioned manifest plus typed tables. Keep ordered frame sequences and time in integer nanoseconds from a declared common epoch, preserving original ticks, timebase and conversion residual. Nanosecond representation does not imply nanosecond accuracy. Missing values carry an explicit reason such as unobserved, out of view, unsynchronized or inapplicable. No implicit zero or simulator default.

| Record and primary key | Minimum fields |
|---|---|
| Source, release ID | Upstream release, terms decision, allowed environment, content hashes, collection dates, annotation instructions and availability by split |
| Drive, drive ID | Source group, domain, route/conditions, vehicle pseudonym, split and known sampling weights |
| Clip, clip ID | Drive, native interval and frame mapping, camera, dimensions, transforms, valid and excluded intervals, censoring reason |
| Sensor sample, sensor ID + native sequence | Hardware timestamp, common time, time uncertainty, calibration ID, frame/units, quality and original value |
| Calibration, ID + validity interval | Intrinsics, distortion, extrinsics, lever arms, transform chain, residuals and covariance |
| Truth actor, drive + actor ID + frame | Source and time, class, visible box, full extent if known, occlusion, truncation, identity confidence, lane, pose, trajectory, evidence source and uncertainty |
| Truth encounter, event ID | Drive, participants and roles, ego involvement, type, hazard evidence, first visible interval, trigger interval, conflict/contact or closest approach, severity, valid scoring interval, eligibility, adjudication status |
| Exposure, interval ID | Drive, domain, endpoints, review completeness by class and response type, verified negative or hazard interval, clock gaps and exclusion reason |
| Prediction, model run + episode ID | Drive/time, predicted actor ID, class, confidence and its meaning, supporting frame/index pairs, detection, warning, command, optical onset or measured response type and timestamp. Keep these clocks distinct. |
| Match, run + endpoint + event or episode ID | Policy ID, aligned actors, overlap, time residual, uncertainty, match disposition, reason, source references and deterministic tie key |
| Scenario and requirement, event + case + requirement UID/version | Applicability, expected and observed attributes, provenance, bounds, missing facts, adjudicator, uncertainty and verdict |
| Solver comparison, trial ID | Scenario binding, measured initial conditions, provenance class for each input, model/version, domain check, simulated trajectory, reference trajectory, residuals and withholding reason |

Validate uniqueness, foreign keys, frame order, one timebase per channel, clock residuals, finite values, coordinate bounds, nonnegative extent, calibration validity and annotation intervals. Reconcile split membership and overlapping clips against the original drive timeline. Detect duplicated episodes spanning clip boundaries. A missing or corrupt prediction stream cannot silently remove a difficult drive. Report system dropouts and missed required events, and mark any invalid exposure explicitly.

## 4. Annotation and timing policy

Use two independent annotators blinded to predictions and earlier scores, with a separate adjudicator for disagreement. Preserve each reading, disagreement, adjudication rationale and a versioned audit trail. Record both the first possibly visible and first reliably attributable frames. Include edge entrants, temporary exits, occlusions, distractors, ambiguous targets and driver action. Measure inter-annotator spatial overlap, identity conflicts, categorical agreement and onset differences before adjudication. Audit agreement on a stratified sample with raw counts and uncertainty. A label revision creates a new version and cannot overwrite results.

Label the actual event actor over the approach and conflict. Identify whether multiple participants form one encounter or distinct obligations before inference. Specify required roles and any acceptable alternatives. Never combine detections across incompatible identities to satisfy persistence. Mark unavailable actor truth explicitly. An encounter invisible to the forward camera remains in the overall eligible population when the requirement covers it. Publish an observable-only diagnostic separately.

### Engineering ownership of windows and tolerances

For each endpoint, the policy record must name the approved requirement and version, operating domain, trigger condition, reference clock, earliest permitted response L, latest permitted response U, boundary inclusion, priority, episode reset, spatial association rule, clock and annotation uncertainty budget, missing-data rule, reporting denominator and pass criteria. Keep these fields unset where engineering has not supplied them. Engineering and independent verification owners sign the policy hash before scoring.

- The trigger is a separately measured reference condition. Derive its interval from sampling bounds and the uncertainty of the required physical quantities. If entry into the trigger is unknowable, withhold the physical verdict.
- Derive a prediction deadline from the required response envelope and the correct time origin. Specify any safety margin in the engineering definition before reviewing predictions. Lead before impact and response after a trigger address different questions.
- Derive actor overlap and persistence tolerances from annotation repeatability, object size, projection error, timestamp skew and the hazard analysis on separate calibration material. Record the values, units and justification. An association criterion is never relaxed to improve test recall.
- Treat clock and labeling uncertainty as bounds on evidence. For an inclusive approved window with uncertain boundaries [Lmin,Lmax] and [Umin,Umax] and response interval [Pmin,Pmax], a definite hit requires Pmin ≥ Lmax and Pmax ≤ Umin. A definite miss occurs when Pmax < Lmin or Pmin > Umax. Other overlaps are indeterminate. Also enforce ordering, actor and type. A negative or empty window requires adjudication.
- Current draft REQ-004 supplies a trigger inequality but no complete request deadline. REQ-005 relates warning to request, and REQ-006 relates achieved deceleration to receipt. None authorizes the historical [alert − 2 s, event] clip interval as a safety tolerance. That interval stays unchanged for the old benchmark.

## 5. Deterministic event matching

For each drive, deduplicate repeated coverage by source timestamps. Assemble response episodes from observed state transitions using the frozen reset definition. A held state is one episode. Evaluate warnings, requests, experimental onsets and physical responses in distinct ledgers.

1. Within each synchronized frame, align predicted and independently labeled actors by class compatibility and approved image or 3D overlap in the same coordinates. Solve a one-to-one assignment with the approved minimum quality and deterministic ID tie break. Record all rejected or ambiguous edges and identity switches.
2. For each response use only support through its decision time to map the predicted track to a stable truth actor. Apply the frozen minimum support, consistency and occlusion rule. A future reappearance cannot backfill a detection. Never infer identity from the event timestamp.
3. Construct a bipartite graph of required events and response episodes. An edge requires the same drive, required roles, endpoint, valid domain, actor match and a definite temporal hit. Save rejected pairs with reasons. Flag genuinely uncertain actor or boundary cases separately.
4. Compute a maximum-cardinality one-to-one assignment of eligible pairs. Among tied assignments minimize the predeclared timing residual to the approved reference, then order by stable event and episode IDs. Fix the tie policy before opening the split. Each response and each required event gets at most one credit. Store candidate and selected pairs so the result can be independently recomputed.
5. Count each matched pair as one TP. An unmatched required event is an FN. An unmatched episode in fully adjudicated exposure is an FP, including wrong-actor, early, late and duplicate episodes. Retain a single reason code plus any secondary flags. A wrong-actor episode can leave both an FP and an FN. In incompletely labeled exposure record unresolved episodes separately. Report reviewed benign exposure independently from positive off-window errors.

Reserve an indeterminate ledger for unresolved truth, ambiguous timing and conflicts between assignments. Publish the full population, eligible counts, exclusions and reasons. Show confirmed-only counts and sensitivity bounds using feasible assignments of uncertain pairs under the same one-to-one constraints. Unresolved pairs cannot grant a pass. Missing predictions on valid, fully annotated events count as misses. Do not discard inferred hard cases after scoring.

## 6. Metrics and uncertainty

- **Event metrics.** Precision = TP/(TP+FP), recall = TP/(TP+FN), F1 = 2TP/(2TP+FP+FN). Report raw counts for each endpoint, class, maneuver and domain. Use undefined for zero denominators. Maintain a separately labeled whole-clip series for historical comparability. In particular 11/20 timely and .743 whole-clip F1 are not independent event metrics.
- **Timing.** On matched events report reference time minus response time, with a positive sign for anticipation. Report request latency and achieved deceleration latency from their own origin. Include quantiles, lead distribution, missed and censored events, and boundary uncertainty. If reporting a lead-time curve, predeclare its horizons.
- **False positives.** Report affected normal clips and drives, episodes on verified negatives, and negative episodes divided by unique reviewed negative hours. Add per-distance rates only with valid distance and coverage. Avoid double counting overlapping excerpts, and distinguish a selected case-control sample from continuous exposure.
- **Perception and scenario coverage.** Include actor detection coverage, first-detection delay, ID switches, fragmentation, visible-track coverage and failure by occlusion. For each scenario count eligible opportunities from truth, observed requests, confirmed cases, partial analogies, incompatible cases, unknowns, measured verdicts and withheld simulations. Include cases with no output. A zero denominator is untested.
- **Confidence.** Separate detector scores, event probability, human annotation confidence and measurement uncertainty. Only a defined probabilistic endpoint supports a reliability diagram and Brier score. Fit any calibration on a separate calibration partition and freeze bins. The present optical rules have no calibrated collision probability.
- **Statistical uncertainty.** Prespecify confidence, resampling unit, seed, replicates, strata and sampling weights. Resample independent drives or higher-level groups, preserving paired models, all episodes and exposure within each group. Publish intervals for rates, F1 and paired differences where support allows. If there are too few independent groups, report the limitation and raw counts. Determine required exposure and positive counts from engineering limits and desired interval width before acquisition.

As a scale illustration only, treating the existing selected clips as independent Bernoulli trials gives 95% Wilson intervals of **34.2–74.2%** for 11/20 timely and **5.7–51.0%** for 2/10 affected normals. The assumption of representative independent trials is unverified. Historical tuning, source clustering and selection bias are unaccounted for. These are not safety bounds. See the [NIST proportion interval reference](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/propconf.htm).

## 7. Reproduction and release checks

Retain a signed manifest, exclusions, per-clip frame and actor timeline, raw episode ledger, all match candidates, selected matches, unmatched reasons, uncertainty ledger, scenario coverage, requirement trace, solver admission decisions and aggregate report. Use deterministic ordering and units, unrounded clocks for classification, stable serialization and output hashes. Recompute metrics from the sealed ledger in an independent process. Record all versions and never recreate a missing reference from the predictions.

| Required fixture before implementing the new evaluator | Expected behavior |
|---|---|
| Correct time, wrong visible actor | No credit, one unmatched response and one unanswered obligation under complete labels |
| Two eligible responses, one encounter | One TP and one duplicate FP |
| One eligible response, two separate obligations | At most one TP, one FN |
| Exact boundary and zero timing uncertainty | Apply the frozen inclusion policy |
| Timing uncertainty straddles a deadline | Indeterminate, report sensitivity |
| Occlusion with a predicted box only | No invented observation or identity |
| Same drive in overlapping clips or two splits | Deduplicate within a split and reject cross-split leakage |
| Complete negative exposure with no alarms | Zero episodes and zero rate for positive exposure duration |
| No reviewed negative duration | Undefined rate |
| Missing required calibration, reference state or response time | Withhold the corresponding physical verdict and solver input |

This design is ready for requirements review. It does not authorize a new final evaluation, automatic Human Review action or phase transition.
