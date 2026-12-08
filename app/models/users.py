from enum import StrEnum

from tortoise import fields, models


class Gender(StrEnum):
    MALE = "M"
    FEMALE = "F"
    OTHER = "OTHER"


class User(models.Model):
    """infra/db/schema.sql 의 users 테이블과 같은 열 이름을 쓴다(source_field로 연결)."""

    id = fields.BigIntField(primary_key=True, source_field="user_id")
    email = fields.CharField(max_length=40)
    hashed_password = fields.CharField(max_length=128, null=True, source_field="password_hash")
    birth_year = fields.SmallIntField()
    name = fields.CharField(max_length=20, null=True)
    gender = fields.CharEnumField(enum_type=Gender, null=True, max_length=5)
    status = fields.CharField(max_length=10, default="ACTIVE")
    is_demo = fields.BooleanField(default=False)
    last_login = fields.DatetimeField(null=True, source_field="last_login_at")
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    @property
    def is_active(self) -> bool:
        return self.status == "ACTIVE"

    class Meta:
        table = "users"
