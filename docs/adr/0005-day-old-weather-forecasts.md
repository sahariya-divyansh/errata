# 5. Use day-old weather forecasts, not a weather archive

**Decision.** Weather comes from Open-Meteo's Previous Runs API, using the value forecast 24
hours ahead of each hour.

**Why.** The better-known historical archives join up the first hours of each model run, which
sit very close to what really happened. A replay using them would let the Mind see the
afternoon it is predicting, and the win would vanish on the first live day.

**Cost.** The forecasts are less accurate than the archive, and the free service is
non-commercial with a daily limit. Selling anything built on this needs a paid plan or another
source.
