"""Schema for Vietnamese Citizen ID Card (CCCD - Căn Cước Công Dân)"""

from typing import Optional
from pydantic import BaseModel, field_serializer
from datetime import date


class CitizenID(BaseModel):
    """Vietnamese Citizen ID Card (front and back sides)."""

    # Front side
    idNumber: Optional[str] = None  # 12 digits
    fullName: Optional[str] = None
    dateOfBirth: Optional[date] = None
    gender: Optional[str] = None  # Nam/Nữ
    nationality: Optional[str] = None
    placeOfOrigin: Optional[str] = None
    placeOfResidence: Optional[str] = None

    # Back side
    dateOfExpiry: Optional[date] = None
    personalIdFeatures: Optional[str] = None
    dateOfIssue: Optional[date] = None

    cardType: Optional[str] = None  # e.g. "cccd_chip", "cmnd"
    issuingAuthority: Optional[str] = None

    @field_serializer('dateOfBirth', 'dateOfExpiry', 'dateOfIssue')
    def serialize_date(self, dt: date | str | None, _info):
        if not dt:
            return None
        if isinstance(dt, date):
            return dt.strftime('%d/%m/%Y')
        if isinstance(dt, str):
            try:
                from datetime import datetime
                parsed = datetime.strptime(dt, "%Y-%m-%d")
                return parsed.strftime('%d/%m/%Y')
            except ValueError:
                return dt
        return str(dt)
