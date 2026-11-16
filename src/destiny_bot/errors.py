"""Errors whose messages can safely be shown in Discord."""


class QueryError(Exception):
    """A query or rendering failure with a user-facing message."""
