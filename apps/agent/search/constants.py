"""Search defaults and domain priors for agentic ranking."""

from __future__ import annotations

AGGREGATOR_DOMAINS: set[str] = {
    "allevents.in",
    "bandsintown.com",
    "eventbrite.com",
    "eventful.com",
    "facebook.com",
    "meetup.com",
    "ra.co",
    "songkick.com",
}

TICKETING_DOMAINS: set[str] = {
    "eventbrite.com",
    "eventim.com",
    "eventim.nl",
    "paylogic.com",
    "ra.co",
    "seetickets.com",
    "seetickets.nl",
    "ticketmaster.com",
    "ticketmaster.nl",
    "ticketswap.com",
    "tickettailor.com",
    "universe.com",
}

SOCIAL_DOMAINS: set[str] = {
    "facebook.com",
    "instagram.com",
    "tiktok.com",
    "twitter.com",
    "x.com",
}

DEFAULT_MAX_CANDIDATES = 5
LOW_CONFIDENCE_THRESHOLD = 0.45
