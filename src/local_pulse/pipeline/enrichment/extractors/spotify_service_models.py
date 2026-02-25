"""Spotify response payload models used by service classes."""

from __future__ import annotations

from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict, Field

TModel = TypeVar("TModel", bound=BaseModel)


class SpotifyFollowersPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    total: int = 0


class SpotifyArtistPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str | None = None
    name: str | None = None
    popularity: int = 0
    followers: SpotifyFollowersPayload | None = None
    genres: list[str] = Field(default_factory=list)
    images: list[dict[str, Any]] = Field(default_factory=list)
    uri: str | None = None
    href: str | None = None
    external_urls: dict[str, str] | None = None


class SpotifyArtistsPagePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    items: list[SpotifyArtistPayload] = Field(default_factory=list)


class SpotifySearchResponsePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    artists: SpotifyArtistsPagePayload


class SpotifyArtistsResponsePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    artists: list[SpotifyArtistPayload | None] = Field(default_factory=list)


class SpotifyAlbumsResponsePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    items: list[dict[str, Any]] = Field(default_factory=list)
    total: int = 0
    limit: int = 0
    offset: int = 0


class SpotifyTracksResponsePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    tracks: list[dict[str, Any]] = Field(default_factory=list)
