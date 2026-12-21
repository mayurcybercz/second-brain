"""The maintenance engine for a self-maintaining second brain.

Deterministic, model-agnostic, and dependent only on PyYAML. AI agents never
need to import this: they read and write markdown files and proposals, and the
engine validates, applies, indexes and repairs.
"""

__version__ = "0.1.0"
