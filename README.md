# Spotify Sorter

Classifies Spotify songs as EDM/Party, Country or Indie/Dream Pop using the Claude API. Songs that don't fit are excluded, and uncertain ones are marked for review instead of being guessed.

> **Status: in progress.** The classifier works on single songs and on a 12-song test set. It doesn't run over a whole library or create playlists yet.

## How it works

1. **Collect genres.** `build_genre_cache.py` reads your liked songs and looks up each artist's genre tags on Spotify. When Spotify returns none, Claude infers them, and the entry is marked `model_inferred`.
2. **Classify.** `classifier.py` sends the song and its tags to Claude with a [written rulebook](docs/decision_contract.md). Claude must answer through a fixed schema: category, confidence, reason and route.
3. **Route.** Each song is marked `auto-file` or `review-queue`. When its genres were inferred, the code sends anything under 70 to review. When they are confirmed, it follows the route Claude returns.
4. **Check.** `run_calibration.py` runs the classifier on 12 songs I labeled by hand, including deliberately ambiguous ones, and reports each pass or fail. These songs use confirmed genre tags.

## Design choices

- **Inferred data is trusted less.** Spotify returned no genre tags for any of the 743 artists in my library, so all of them were inferred. Songs with inferred genres lose 20 points of confidence. The code applies the penalty, not the model.
- **The rules live in a document, not in the code.** I revised the rulebook to version 6 as test songs exposed problems. For example, the generic `pop` tag was skewing the count for Pitbull.
- **Long runs can resume.** The cache is saved after every artist, so an interrupted run loses at most one lookup.

## Run it

You need Python 3.10 or newer, a [Spotify developer app](https://developer.spotify.com/dashboard) and an Anthropic API key.

```sh
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config/.env.example config/.env    # then add your keys

python src/check_auth.py              # test the Spotify login
python src/build_genre_cache.py       # build the genre cache
python src/run_calibration.py         # run the 12 labeled songs
```

The unit tests need no keys or network:

```sh
python -m unittest discover -s tests -v
```

## Limits

- Because of the 20-point penalty, a song with inferred genres needs a raw score of 90 or more to be marked `auto-file`.
- Twelve labeled songs catch rule mistakes, but they are too few to measure accuracy, and they don't test the inferred genres.

## AI use

I built this with Claude Code as a coding assistant. The genre rules, the labeled test songs and the choice to trust inferred data less are mine.
