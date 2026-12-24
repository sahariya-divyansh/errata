# 6. Train our own small network instead of renting a large one

**Decision.** Season 2's writer is a recurrent network of about 200,000 numbers, trained here.

**Why.** It costs nothing to run every day for years. It cannot have read about the days it is
tested on, which a large language model may have. And it can be trained on the thing we care
about, namely whether a theory still helps weeks later.

**Cost.** It has no general knowledge. A language model might suggest that people turn on
ovens at Thanksgiving; this one can only combine facts it is given. The `model` writer is kept
so that the two can be compared one day.
