"""Who is asking (ADR 0006).

The profile decides which passages exist for the caller, so it may only come from something the
caller cannot make up: a secret key in the request's header. What the question or the body says
about it is never read. Phase 4 replaces the key with a login; this function is the place.
"""

from __future__ import annotations

import hmac


class NotAllowed(Exception):
    pass


def audience_of(authorization: str | None, staff_key: str | None) -> str:
    """``client`` without a header, ``staff`` with the right key.

    A wrong key is refused, not treated as a client: staff with a typing error would otherwise get
    fewer passages and never know why.
    """
    if authorization is None:
        return "client"
    scheme, _, key = authorization.partition(" ")
    # compare_digest takes the same time wherever the first difference is, so the time of an answer
    # does not help to guess the key letter by letter.
    if (
        staff_key is None
        or scheme.lower() != "bearer"
        or not hmac.compare_digest(key.encode("utf-8"), staff_key.encode("utf-8"))
    ):
        raise NotAllowed
    return "staff"
