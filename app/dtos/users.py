from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field

from app.dtos.base import BaseSerializerModel
from app.models.users import Gender


class UserUpdateRequest(BaseModel):
    name: Annotated[str | None, Field(None, min_length=2, max_length=20)]
    email: Annotated[
        EmailStr | None,
        Field(None, max_length=40),
    ]
    birth_year: Annotated[int | None, Field(None, ge=1900, le=2100, description="출생 연도(예: 1960)")]
    gender: Annotated[
        Gender | None,
        Field(None, description="'M', 'F' 또는 'OTHER'"),
    ]


class UserInfoResponse(BaseSerializerModel):
    id: int
    name: str
    email: str
    birth_year: int
    gender: Gender | None = None
    created_at: datetime
