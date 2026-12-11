from sqlalchemy import Column, Integer, String, Boolean, Index
from app.database import Base


class IndianMedicineCatalogue(Base):
    """Separate catalogue table preserving original indian_medicine_data.csv fields without inventing clinical data."""

    __tablename__ = "indian_medicine_catalogue"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False, index=True)
    price_inr = Column(String(64), nullable=True)
    is_discontinued = Column(Boolean, default=False, nullable=False)
    manufacturer_name = Column(String(255), nullable=True, index=True)
    product_type = Column(String(120), nullable=True)
    pack_size_label = Column(String(255), nullable=True)
    short_composition1 = Column(String(255), nullable=True, index=True)
    short_composition2 = Column(String(255), nullable=True)

    __table_args__ = (
        Index("ix_catalogue_name_mfg", "name", "manufacturer_name"),
    )
