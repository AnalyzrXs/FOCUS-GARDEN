"""Typed input contracts: the only shapes services accept."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, BeforeValidator
from . import cleaning

Text = Annotated[str, BeforeValidator(cleaning.text)]
class Model(BaseModel): model_config = ConfigDict(extra="ignore")
class Audit(Model):
    name: Text = Field(min_length=1, max_length=40)
    answers: list[Annotated[int, Field(ge=0, le=4)]] = Field(min_length=5, max_length=5)
    screen_minutes: int = Field(ge=0, le=1440)
class Profile(Model):
    name: Text = Field(min_length=1, max_length=40)
    target: int = Field(ge=0, le=1440)
class NewHabit(Model):
    title: Text = Field(min_length=2, max_length=80)
    proof: Literal["timer", "note", "photo"]
    minutes: int = Field(25, ge=1, le=180)
    start_date: str | None = None
class Beat(Model): visible: bool
class Feel(Model):
    mood: int = Field(ge=1, le=5)
    energy: int = Field(ge=1, le=5)
class CheckIn(Feel):
    note: Text = Field("", max_length=1000)
