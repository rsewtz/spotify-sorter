import os
from pathlib import Path
from dotenv import load_dotenv
import spotipy
from spotipy.oauth2 import SpotifyOAuth

# Load env from config/.env relative to the project root
_project_root = Path(__file__).resolve().parent.parent
load_dotenv(_project_root / "config" / ".env")

SCOPES = [
    "user-library-read",       # read liked songs
    "playlist-read-private",   # read private playlists
    "playlist-modify-public",  # create/edit public playlists
    "playlist-modify-private", # create/edit private playlists
]


def get_spotify_client() -> spotipy.Spotify:
    """Return an authenticated Spotipy client using the Authorization Code flow."""
    auth_manager = SpotifyOAuth(
        client_id=os.environ["SPOTIPY_CLIENT_ID"],
        client_secret=os.environ["SPOTIPY_CLIENT_SECRET"],
        redirect_uri=os.environ["SPOTIPY_REDIRECT_URI"],
        scope=" ".join(SCOPES),
        cache_path=str(_project_root / ".cache"),
        open_browser=True,
    )
    return spotipy.Spotify(auth_manager=auth_manager)
