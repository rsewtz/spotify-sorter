"""Quick auth smoke-test: authenticate and print the number of liked songs."""
from auth import get_spotify_client


def main():
    sp = get_spotify_client()

    # Fetch first page just to get the total count
    result = sp.current_user_saved_tracks(limit=1)
    total = result["total"]

    me = sp.current_user()
    print(f"Authenticated as: {me['display_name']} ({me['id']})")
    print(f"Liked songs in library: {total}")


if __name__ == "__main__":
    main()
