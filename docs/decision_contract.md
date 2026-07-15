# Spotify Sorter — Decision Contract v2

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
