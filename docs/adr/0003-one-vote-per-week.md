# 3. Give each week one vote in the hidden exam

**Decision.** The exam's t-test uses weekly averages.

**Why.** Good and bad days come in runs. Our first version corrected daily values for
correlation and still raised false alarms 10.8% of the time at a promised 5%. With one vote
per week, the rate is within the bounds our tests set.

**Cost.** Fewer observations, so small real effects are missed more often. For a project about
not fooling yourself, that is the right way round.
