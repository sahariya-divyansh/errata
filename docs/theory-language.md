# The theory language

A theory predicts today's miss: actual demand minus the operator's forecast, as a share of a
normal hour. It has one to six terms, each a single expression. A weekly regression decides
how much each term counts on each grid, so theories contain no coefficients.

```python
err(1) * weekday(0)             # yesterday's miss counts differently on Mondays
where(holiday, fc_peak, 0)      # high peaks are misjudged on holidays
neg(fc_shape)                   # quiet hours are misjudged (Season 1's one lesson)
```

## Facts

| Name | Meaning |
|---|---|
| `err(n)` | The miss at this hour `n` days ago |
| `err_day(n)`, `err_eve(n)` | Average miss of that whole day, or of its last six hours |
| `err_avg(n)` | Average miss at this hour over the last `n` days |
| `others(n)` | How wrong the other grids were `n` days ago |
| `load(n)` | Demand at this hour `n` days ago |
| `fc`, `fc_peak` | Today's official forecast for this hour, and its highest hour |
| `fc_shape` | This hour's forecast minus the day's average |
| `fc_change(n)` | Today's forecast minus the forecast `n` days ago |
| `hour_sin(n)`, `hour_cos(n)` | `n` waves per day |
| `season_sin`, `season_cos` | One wave per year |
| `weekday(n)` | 1 on that weekday, Monday is 0 |
| `weekend`, `holiday`, `before_holiday`, `after_holiday` | 1 or 0 |

With weather switched on, five more facts exist. All are what was forecast 24 hours before
each hour, never what happened:

| Name | Meaning |
|---|---|
| `heat`, `chill` | Tens of degrees Celsius above or below 18 |
| `warming(n)` | Tens of degrees warmer than `n` days ago |
| `sun`, `humid` | Sunshine, and dew point relative to 18 degrees |

`n` is a plain whole number. Lags run from 1 to 28.

## Operations

`+ - *`, `> >= < <=`, `abs`, `pos`, `neg`, `tanh`, `min(a, b)`, `max(a, b)`,
`where(test, a, b)`.

Everything else is refused, including attributes, indexing, text, division, powers, loops and
unknown names. A term may have at most 240 characters and 60 nodes.
