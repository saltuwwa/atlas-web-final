from datetime import date
from pydantic import BaseModel, Field, model_validator

class Input(BaseModel, extra="forbid"):
    pass

class Credentials(Input):
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{3,40}$")
    password: str = Field(min_length=8,max_length=128)

class Listing(Input, str_strip_whitespace=True):
    title: str = Field(min_length=1,max_length=120)
    deadline: date
    description: str = Field(max_length=1500)
    required: list[str] = Field(min_length=1,max_length=30)
    optional: list[str] = Field(max_length=30)

    @model_validator(mode="after")
    def validate_labels(self):
        labels = self.required + self.optional
        if any(not x or len(x)>100 or '\n' in x for x in labels) or len(set(x.casefold() for x in labels)) != len(labels):
            raise ValueError("Use unique document names of 1–100 characters")
        return self

class Change(Input):
    done: bool

class PasswordChange(Input):
    current: str = Field(min_length=1,max_length=128)
    new: str = Field(min_length=8,max_length=128)

    @model_validator(mode="after")
    def differs(self):
        if self.new == self.current:
            raise ValueError("New password must differ from the current one")
        return self

from typing import Literal

class BoardMove(Input):
    target: Literal["todo", "started", "ready"]
    checked: set[int]
    required: set[int]
    reopen: int | None = None
