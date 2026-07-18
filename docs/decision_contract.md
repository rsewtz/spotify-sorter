# Spotify Sorter — Decision Contract v6

## Input schema (per song)

| Field | Source |
|---|---|
| `track_title` | Spotify track name |
| `artist_name` | Primary artist |
| `album_name` | Album name |
| `artist_genre_tags` | Spotify genre tags on the artist |

> No audio-feature values — Spotify doesn't expose those for this app.

---

## Categories and boundaries

### EDM/Party
Genre signal includes: `edm`, `house`, `dance pop`, `electro`, `dubstep`, `trance`, `festival`, `big-room`, or dance-oriented `electropop`.

**Core test:** Is the production electronic and built around a dance/club energy — not just "upbeat."

### Country
Genre signal includes: `country`, `country pop`, `country rock`, `bro-country`, or country-leaning `americana`.

A dance-beat country crossover still counts as Country unless the genre tag itself is dominated by EDM/dance terms. **Genre tag wins over vibe.**

### Indie/Dream Pop
Genre signal includes: `indie pop`, `indie rock`, `dream pop`, `psychedelic pop`, or synth-driven melodic pop with a mellower (non-club) energy.

**Core test:** Melodic, atmospheric production without a dance/club drop structure — distinct from EDM/Party by energy and structure, not just tempo.

---

## Exclusion rule (strict, non-negotiable)

Exclude if the primary genre is `rap`/`hip-hop`, even if a secondary vibe plausibly fits Indie/Dream Pop.

Exclude by default whenever a song doesn't clearly signal into one of the three genre definitions above — rock, metal, classical, pop-punk, straight pop with no crossover signal, etc.

**Never force a fit just to place a song somewhere.**

---

## Confidence scale

`0–100`

---

## Routing threshold

| Confidence | Action |
|---|---|
| ≥ 70 | Auto-file into matched bucket |
| < 70 | Route to review queue |

---

## Tie-break rule

If two buckets are roughly equally plausible (genuine crossover — e.g. upbeat country with a dance beat where genre tags are mixed), route to the **review queue** tagged `ambiguous-crossover`, regardless of whether the confidence score alone would have cleared 70.

---

## Dance/hip-hop tag dominance rule

### Generic tag exclusion

The tag `pop` alone is too generic to indicate genre family and must be **excluded from the dance/hip-hop tally entirely** — it counts toward neither side.

### Dominance rule

Among a song's remaining tags, count **dance-family tags** (`dance pop`, `house`, `edm`, `miami bass`, `dubstep`, `trance`, `electro`, and `electropop` when qualified as dance-oriented per the bare electropop disambiguation rule) against **hip-hop-family tags** (`hip hop`, `rap`, `pop rap`, `trap`, `melodic rap`).

This rule applies only when at least one tag from either family is present.

- If the counts are **unequal**, classify into the majority family's bucket (EDM/Party or Exclude) at standard confidence — no minimum margin required.
- If the counts are **exactly equal**, treat as `ambiguous-crossover` and route to the **review queue**, regardless of the raw confidence score.

This rule takes precedence over the plain exclusion rule whenever both families are meaningfully represented in the tag set.

---

## Hybrid indie/electronic term rule

Genre tags that inherently blend electronic production with indie sensibility — such as `indietronica` — act as a standalone `ambiguous-crossover` signal between **EDM/Party** and **Indie/Dream Pop**, even when no separate explicit dance/EDM tag is present. The hybrid term itself is sufficient to trigger review-queue routing.

---

## Bare electropop disambiguation rule

The tag `electropop` alone is **not** a reliable EDM/Party signal — Spotify applies it broadly to both club-forward production and lightly synth-textured indie music.

- Only treat `electropop` as qualifying for **EDM/Party** when it appears alongside at least one other clear dance-family tag: `dance pop`, `house`, `edm`, `miami bass`, `dubstep`, `trance`, or `electro`.
- If `electropop` appears **without** another dance-family tag, and instead alongside indie/folk-family tags (`indie pop`, `indie rock`, `indie folk`, `folk pop`, `german indie`, `dream pop`, `psychedelic pop`), classify according to the **Indie/Dream Pop** definition at standard confidence. This is not a crossover case — do not route to review queue on that basis alone.

---

## Data source and confidence adjustment rule

Every song's genre data has one of three sources:

| Source | Meaning |
|---|---|
| `live` | Confirmed Spotify artist tags fetched at runtime |
| `model_inferred` | Spotify returned no tags; classification based on the model's own knowledge of the artist, title, and album |
| `verified` | Manually confirmed — e.g. calibration set entries with embedded genre tags |

For **`model_inferred`** sources, apply a flat **−20 point penalty** to the classifier's raw confidence score before checking it against the 70-point auto-file threshold. A song with a raw confidence of 85 would be evaluated as 65 and routed to review queue.

This penalty does **not** apply to `live` or `verified` sources.

---

## Fallback behavior for missing/weird data

| Situation | Behavior |
|---|---|
| No genre tag at all | Treat as low confidence by default → review |
| Instrumental track | Classify using title/artist/album context; if insufficient → review |
| Live version of already-classified song | Inherit studio classification unless artist/genre metadata clearly differs |

---

## Output schema (per song)

```json
{
  "track_id": "...",
  "bucket": "EDM/Party | Country | Indie/Dream Pop | Exclude",
  "confidence": 0,
  "reasoning": "one line, plain language",
  "route": "auto-file | review-queue",
  "review_reason": "low-confidence | ambiguous-crossover | missing-data | null"
}
```
