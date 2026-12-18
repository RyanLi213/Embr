"""Stand-ins for paid outside services, so tests make no network calls and cost nothing.

They live in the app (`embr_api/chat/fakes.py`), since the fake-AI mode uses them too.
"""

from embr_api.chat.fakes import FakeAnswerer, FakeChecker, FakeEmbedder, fake_vector

__all__ = ["FakeAnswerer", "FakeChecker", "FakeEmbedder", "fake_vector"]
