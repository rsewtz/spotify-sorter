# Spotify Sorter

Sorts the songs in a Spotify "Liked Songs" library into EDM/Party, Country and Indie/Dream Pop using the Claude API. Songs that don't fit are excluded, and uncertain ones go to a review queue instead of being guessed.

## How it works

1. **Collect genres.** `build_genre_cache.py` reads your liked songs and looks up each artist's genre tags on Spotify. When Spotify returns none, Claude infers them, and the entry is marked `model_inferred`.
2. **Classify.** `classifier.py` sends the song and its tags to Claude with a [written rulebook](docs/decision_contract.md). Claude must answer through a fixed schema: category, confidence, reason and route.
3. **Route.** Confidence of 70 or more is filed automatically. Anything lower goes to review.
4. **Check.** `run_calibration.py` runs the classifier on 12 songs I labeled by hand, including deliberately ambiguous ones, and reports each pass or fail.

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

- It classifies songs but does not create or fill playlists yet.
- Because of the 20-point penalty, a song with inferred genres needs a raw score of 90 or more to be filed automatically, so many songs go to review.
- Twelve labeled songs catch rule mistakes, but they are too few to measure accuracy.
