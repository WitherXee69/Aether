"""Reserved for future Aether core integration.

The preview build ships :class:`AetherBackend`, an honest no-op bridge that
shows where a conversation engine, memory and tool runner will plug in.
"""

from .backend import AetherBackend

__all__ = ["AetherBackend"]
