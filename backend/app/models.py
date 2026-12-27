import uuid
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Numeric,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.orm import relationship
from app.database import Base


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=False)
    price = Column(Numeric(10, 2), nullable=False)
    category = Column(String(100), nullable=False, index=True)
    brand = Column(String(100), nullable=True)
    image_url = Column(String(500), nullable=False)
    rating = Column(Float, default=4.5)
    rating_count = Column(Integer, default=0)
    tags = Column(JSON, default=list)
    specs = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    interactions = relationship("Interaction", back_populates="product", cascade="all, delete-orphan")


class Session(Base):
    __tablename__ = "sessions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    is_synthetic = Column(Boolean, nullable=False, default=False, server_default=func.false(), index=True)
    client_id = Column(String(36), nullable=True, index=True)
    display_name = Column(String(60), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_seen_at = Column(DateTime(timezone=True), nullable=True, server_default=func.now())

    interactions = relationship("Interaction", back_populates="session", cascade="all, delete-orphan")
    recommendation_logs = relationship("RecommendationLog", back_populates="session", cascade="all, delete-orphan")


class RecommendationLog(Base):
    __tablename__ = "recommendation_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=True, index=True)
    input_product_ids = Column(JSON, nullable=True)
    negative_product_ids = Column(JSON, nullable=True)
    items = Column(JSON, nullable=True)
    source = Column(String(40), nullable=False)
    model = Column(String(100), nullable=False)
    latency_ms = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    session = relationship("Session", back_populates="recommendation_logs")

    __table_args__ = (
        Index("ix_recommendation_logs_session_created", "session_id", "created_at"),
    )


class Interaction(Base):
    __tablename__ = "interactions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    is_liked = Column(Boolean, default=False, server_default=func.false(), nullable=False)
    rating = Column(Integer, nullable=True)  # Optional: 1-5 scale
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    product = relationship("Product", back_populates="interactions")
    session = relationship("Session", back_populates="interactions")

    __table_args__ = (
        UniqueConstraint("session_id", "product_id", name="uq_session_product_interaction"),
    )
