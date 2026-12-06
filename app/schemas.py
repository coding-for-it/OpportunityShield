"""Pydantic schemas: validate incoming JSON and shape outgoing JSON."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator

from app.services.analyzer import score_label


# ---------- Auth ----------
class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Name must have at least 2 characters")
        return value

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        # bcrypt only supports up to 72 BYTES (non-English characters use more than 1 byte).
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password is too long (maximum 72 bytes)")
        return value


class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr
    created_at: datetime

    # Lets Pydantic read data from SQLAlchemy objects (user.id) instead of only dicts.
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- Analysis ----------
class AnalysisCreate(BaseModel):
    content: str = Field(
        min_length=20,
        max_length=10_000,
        description="The full text of the email / job offer you received.",
        examples=[
            "Congratulations! You have been selected for a work-from-home job with a salary "
            "of ₹50,000 per month. Pay ₹2,000 as a registration fee to confirm your position "
            "immediately."
        ],
    )

    @field_validator("content")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 20:
            raise ValueError("Content must have at least 20 non-space characters")
        return value


class AnalysisOut(BaseModel):
    id: int
    content: str
    risk_score: int
    risk_level: str
    warning_signs: list[str]
    recommendation: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def risk_score_label(self) -> str:
        """Low / Medium / High, derived from the number."""
        return score_label(self.risk_score)


class AnalysisSummary(BaseModel):
    """Short version used in the history list (no full email text)."""

    id: int
    risk_score: int
    risk_level: str
    content_preview: str
    created_at: datetime
