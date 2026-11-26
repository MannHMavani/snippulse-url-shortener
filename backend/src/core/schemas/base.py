"""Shared Pydantic base schemas."""

from pydantic import BaseModel, ConfigDict


class ORMBaseSchema(BaseModel):
    """Base schema configured for SQLAlchemy ORM validation."""

    model_config = ConfigDict(from_attributes=True)
