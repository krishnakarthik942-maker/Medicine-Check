import enum
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, Enum, Index
from app.database import Base


class VerificationStatus(str, enum.Enum):
    VERIFIED = "VERIFIED"
    PROVISIONAL = "PROVISIONAL"
    UNVERIFIED = "UNVERIFIED"


class Medicine(Base):
    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True, index=True)
    brand_name = Column(String(255), nullable=False, index=True)
    generic_name = Column(String(255), nullable=False, index=True)
    active_ingredients = Column(Text, nullable=False)
    strength = Column(String(120), nullable=False)
    dosage_form = Column(String(120), nullable=False)
    manufacturer = Column(String(255), nullable=False, index=True)
    manufacturer_address = Column(Text, nullable=True)
    product_identifier = Column(String(120), nullable=True, index=True)

    approved_uses = Column(Text, nullable=True)
    common_side_effects = Column(Text, nullable=True)
    warnings = Column(Text, nullable=True)
    interactions = Column(Text, nullable=True)
    storage_information = Column(Text, nullable=True)
    prescription_category = Column(String(120), nullable=True)

    source_name = Column(String(255), nullable=False)
    source_url = Column(String(512), nullable=True)
    verification_status = Column(
        Enum(VerificationStatus),
        default=VerificationStatus.UNVERIFIED,
        nullable=False,
        index=True,
    )
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        Index(
            "ix_medicine_unique_identity",
            "brand_name",
            "generic_name",
            "strength",
            "manufacturer",
        ),
    )
