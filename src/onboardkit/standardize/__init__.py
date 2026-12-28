"""Turn text from the sources into clean values (E12).

Every converter is a pure function returning a :class:`~onboardkit.standardize.result.Result`:
the clean value, or ``None`` when the text cannot be read, and flags for a person to look at.
The rules are described in ``docs/standardization.md``.
"""
