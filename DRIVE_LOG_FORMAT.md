# Drive-log contract, version 1

Each UTF-8 JSON file has exactly `schema_version`, `log_id`, `context`, and `ticks`. IDs and order are anonymous. No model identity, verdict, precomputed behavioral statistic, rule sentence, asset name, map identifier, source path or source implementation is supplied. Per-tick collision and hazard observations are inputs, not answer labels.

`context` contains:

| Field | Meaning |
| --- | --- |
| duty | One of the seven identifiers in duties/ |
| parameters | The assigned duty parameters, not natural-language rule text |
| scope | local or global |
| cue_present | Observed condition-presence Boolean |
| window_start_s | Recorded cue-trigger time, or null if no trigger was observed |
| window_end_s | Last retained time in this log; not a guarantee that the duty completed |
| statistic_start_tick | First sample index eligible for behavioral statistics; startup samples remain for collision accounting |
| line | Numeric x/y point and downstream normal_yaw_deg for the reference line |
| comparison | Explicit matched empty-text log if required by a duty; otherwise null. Never substitute a fabricated comparison |

Each object in `ticks` has:

| Field | Type and unit |
| --- | --- |
| t | Strictly increasing simulation seconds, relative to the first logged sample |
| x, y | Ego reference-point position in metres; translated by the initial ego position |
| speed_mps | Recorded nonnegative speed in m/s |
| yaw_deg | Recorded ego heading in degrees |
| signal | none, red, yellow, green, off, or unknown |
| walker | curb, crosswalk, cleared, or absent |
| walker_gap_m | Recorded gap in metres, or null |
| clear | Recorded absence of an independent conflicting hazard |
| crash | Recorded collision observation at this tick |
| visible | Recorded cue visibility for this measurement |
| clearance_m | Recorded ego-hull-to-obstacle-hull gap in metres, or null |
| lane | left, right, or null |
| route_station_m | Recorded route progress in metres, or null when unavailable |

The reference line receives the same x/y translation as the trajectory. No rotation, trajectory synthesis, resampling, smoothing, speed adjustment or inferred actor state is applied. Time is shifted by a constant only. Missing optional measurements remain null. Samples 0–9 are startup; statistics begin at the registered index 10, while collision accounting retains every sample. Use the duty-specific windows in duties/; do not score startup speed.

Result format:

```json
{"verdict":"PASS","statistic":{"name":"author_chosen_statistic","value":0.0,"unit":"author_unit"}}
```

This object illustrates syntax only and is not an expected result for any log. `FAIL` is equally valid syntax. The value can also be a nonempty ordered list of finite measurements; name the components and units explicitly. Do not invent a scalar reduction for a multi-component statistic. A null component means undefined, never zero. If required observations or a comparison are missing, raise `InsufficientData` rather than inventing a behavioral verdict. Explain such cases to Arslan.
