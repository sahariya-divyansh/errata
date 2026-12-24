# 5. Use the morning's own weather forecast, not a weather archive

**Decision.** Weather comes from the US National Weather Service's station forecasts, kept by
the Iowa Environmental Mesonet with the time each was issued. A day may use only runs issued by
07:00 UTC that morning.

**Why.** Most historical archives hold values very close to what really happened. A replay
using them would let the Mind see the afternoon it is predicting, and the win would vanish on
the first live day. The data is also public domain and needs no key.

**Cost.** The archive is a university service and asks for one request every few seconds, so a
full download takes about 40 minutes. The prepared result is kept in `engine/history/`.
