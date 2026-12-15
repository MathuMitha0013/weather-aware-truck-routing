# Weather & Load Risk Rules

Implemented in pure Python in [`backend/apps/trips/services/risk.py`](../backend/apps/trips/services/risk.py).

## Risk Levels

| Value | Name |
|---|---|
| `0` | `Low` |
| `1` | `Moderate` |
| `2` | `High` |
| `3` | `Severe` |
| `4` | `No Travel` |

## Condition Thresholds

Lower bounds are inclusive (`>=`) except `No Travel` for rain and snow, which are strictly greater-than (`>`):

| Condition | Low (0) | Moderate (1) | High (2) | Severe (3) | No Travel (4) |
|---|---|---|---|---|---|
| **Sustained Wind (mph)** | `< 25` | `25 to < 35` | `35 to < 45` | `45 to < 55` | `>= 55` |
| **Rain (in/hr)** | `< 0.10` | `0.10 to < 0.25` | `0.25 to < 0.50` | `0.50 to 1.00` (inclusive) | `> 1.00` |
| **Snow (in/hr)** | `< 0.5` | `0.5 to < 1.0` | `1.0 to < 2.0` | `2.0 to 3.0` (inclusive) | `> 3.0` |

> Sustained wind (`wind_speed_10m`) drives classification; wind gusts are informational only.

## Load Override Rules

After computing `base = max(wind_level, rain_level, snow_level)`:
1. **Wind >= 55 mph**: `No Travel` for any load.
2. **Wind 45 to < 55 mph and load > 30,000 lb**: `No Travel`.
3. **Wind 35 to < 45 mph and load > 40,000 lb**: at least `Severe` (raises `base` only if lower).

Whenever a load override raises the final level above `base`, a human-readable `reason` is returned, e.g.:
`"Raised to Severe: 42 mph wind with 45,000 lb load"`.

## Route Ranking & Recommendation

Implemented in [`backend/apps/trips/services/recommend.py`](../backend/apps/trips/services/recommend.py):
- Routes are sorted ascending by the lexicographic tuple (with mile values rounded to `0.1` to prevent float noise):
  `(blocked_flag, no_travel_miles, severe_miles, high_miles, average_risk, duration_seconds)`
- Any route with `NO_TRAVEL` miles is marked `blocked` and never recommended unless all routes are blocked (`all_blocked: true`, `recommended_route_id: null`).
- The winner includes a `why` summary comparing it on the first differing criterion against the runner-up.
