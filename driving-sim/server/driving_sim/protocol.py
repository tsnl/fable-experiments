"""Client -> server messages, validated with pydantic.

Server -> client messages (welcome, snapshot) are plain dicts built in
sim/world.py; they are trusted output, so schema classes would only add
overhead on the hot broadcast path.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, TypeAdapter


class InputMsg(BaseModel):
    """Full input state; sent by the client whenever a key changes."""

    type: Literal["input"]
    forward: bool = False
    back: bool = False
    left: bool = False
    right: bool = False
    handbrake: bool = False


class ResetMsg(BaseModel):
    """Respawn the player's car at its spawn point."""

    type: Literal["reset"]


ClientMsg = Annotated[Union[InputMsg, ResetMsg], Field(discriminator="type")]
client_msg_adapter: TypeAdapter[ClientMsg] = TypeAdapter(ClientMsg)
