# P0.4.5 | Dataset integration and reproducibility

[Selection and licensing](p04_5-independent-data.md) · [Component and event results](p04_5-ground-truth-results.md) · [Acceptance](p04_5-acceptance.md)

## US DOT trajectory adapter

The [NGSIM adapter](../backend/scripts/ngsim_p045.py) operates on the two SHA-256 pinned responses below. It has no standard replay, review, model-training or simulator interface. Dataset credit, transformation notice and [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) terms are in the [source record](p04_5-independent-data.md#additional-public-source).

| Split | Site and file under backend/data/external/ngsim | Rows | Local track keys | SHA-256 |
|---|---|---:|---:|---|
| Development | I-80, i80.json | 17,181 | 370 | `f396516fc8303da7a70407fcc94f8c63a746af17502a1b796c1e4d95e7d2c736` |
| Validation | US-101, us101_full.json | 20,489 | 445 | `251c8dfb0b0fec76fd36618527b30c1ce2e62332989e2172bacf05c8b545f105` |

From `backend` run the following commands. The first two require network access only if the pinned files are absent. Omit `--fetch` for strict offline operation. Fetching is never implicit in tests.

```powershell
python scripts/ngsim_p045.py --split development --fetch
python scripts/ngsim_p045.py --split validation --fetch
python scripts/score_p045.py --schemas
```

The adapter prints the exact URL, split, license, input digest, counts and errors. Query [release 8ect-6jqj](https://data.transportation.gov/d/8ect-6jqj) for vehicle_id, frame_id, global_time, local_x, local_y and location, ordered by time, actor and coordinates. Select frames 1000 through 1049 inclusive per site. Limits are 20,000 and 50,000 respectively. The initial US-101 response reached 20,000 and was excluded. Never replace a stored file or accept a changed response under the same pin. An upstream reformat may require separate archival review.

Each site has three intervals. Group by site, global_time in ms minus 100 times frame_id, and vehicle_id. The [dictionary](https://data.transportation.gov/d/8ect-6jqj) warns about repeated IDs. Never link across these intervals. Require the full 50-tick clock per interval, unique actor/tick, finite positions, matching site and nontruncated response. A track can enter or leave the view. No interpolation. The six intervals give very little temporal diversity. Local IDs do not prove that no physical vehicle ever appeared at two locations.

At ticks 1008, 1019, 1030 and 1041 take nine consecutive observed front centers. Compare holding the latest point against extending the median of all pairwise slopes two ticks (200 ms). Both use the same observed-history set. Use the same [trend function](../backend/app/vision/p045_motion.py) as the image-edge experiment. For the relative comparison, choose the closest point with strictly greater local Y among current qualifying tracks, breaking ties by actor key. Subtract the origin's position at each endpoint, including its forecast. This tests translation of a moving reference frame. It cannot remove ego rotation or image perspective. Freeze predictions before reading outcomes. Censor pairs missing either future tick and report counts. Compare the prediction to the transcribed front center, converting feet to meters by 0.3048. No collision threshold or outcome classification enters this calculation.

The two sites use separate recording and actor namespaces. There is no newly acquired final test sample. Other sites were left unqueried and have no assigned release or test status. Both Nexar partitions were already inspected historically. Neither contributes to the independent diagnostic.

## Independent event ledger interface

The [schema and scorer](../backend/app/vision/p045_truth.py) implement the [prospective protocol](p04_4-ground-truth-design.md) for one camera, one reviewed interval per drive and one endpoint per manifest. The [CLI](../backend/scripts/score_p045.py) outputs the actual JSON schemas. The [tests](../backend/tests/test_p045_truth.py) show executable synthetic examples. This event interface is separate from the coordinate-only NGSIM adapter.

1. A custodian records source and release, terms and authorization records, annotation protocol, epoch, model, processing pipeline and versioned engineering policy by digest. Obtain the signed engineering windows and tolerances before opening labels. A digest binds bytes, it cannot verify a signature, a human decision or the validity of a license.
2. Deduplicate re-encodes, linked drives and incidents externally. Supply global privacy-safe identity keys across the release. Consolidate into one ledger per recording and drive. Declare the development, validation and test split in each entry. Each video, truth ledger and prediction ledger must have a distinct digest across the entire manifest. The scorer rejects reuse across roles or splits before opening any ledger. It also rejects repeated clip, recording or drive IDs and cross-split incident or actor keys. The CLI checks all declared video hashes against the frozen Nexar index. Perceptual duplicate discovery and resolution of unknown real-world identities remain stewardship tasks.
3. Use the same common nanosecond epoch for frame stamps and episode bounds. Preserve the native-to-common conversion, latency budget and calibration outside the ledger in the hashed protocol. Supply normalized visible x, y, width and height in the same camera space. A truth event is one independently adjudicated, actor-specific response obligation. Split distinct obligations before scoring. Use explicitly reviewed negatives and mark incompletely annotated drives as incomplete. Consolidate held outputs using the policy's reset interval. Do not treat missing predictions as evidence of an uneventful drive.
4. Run causal inference blind to truth. Freeze the prediction stream, including empty frames and interrupted coverage. Supply truth and predictions as separate UTF-8 JSON files named by the SHA-256 of their exact bytes followed by `.json`. Bind their hashes to the entry. Save the plan the same way and distribute its hash through an independent channel. Keep the store outside version control. A missing or changed payload stops the run. A sealed empty output stream counts as no detections and no responses.
5. Run `python scripts/score_p045.py --store STORE --manifest-sha256 DIGEST --split development` or choose validation. Only selected payloads are opened. A final test also requires explicit `--release-test DIGEST` for that plan. This is an accidental-use guard. Enforce actual access control, approval verification and single-use release outside the CLI. No real final release occurred.
6. Archive the JSON output, command, dependency versions, manifest hash and unmodified source evidence under a fresh evaluation ID. The CLI writes only to stdout. Inspect uncredited episodes, actor mappings and timing bounds before making any claim. Do not revise the policy against a revealed test.

A complete and credible release still requires two independent annotators, separate adjudication, linked source evidence, policy review, calibrated instrumentation where applicable and custody controls. Neither real event ledgers nor a physics acceptance policy were supplied.
