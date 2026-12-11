import os


# Keep unit tests independent of a developer's local provider credentials.
os.environ.setdefault("SKIP_DOTENV", "1")
