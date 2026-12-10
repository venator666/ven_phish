from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, Float
from sqlalchemy.orm import relationship

from app.database import Base

def utcnow() -> str:
    return datetime.utcnow().isoformat()

class Session(Base):
    __tablename__ = "sessions"

    id = Column(String, primary_key=True, index=True)
    created_at = Column(Text, default=utcnow)
    last_seen = Column(Text, default=utcnow)
    ip = Column(String)
    user_agent = Column(Text)
    fingerprint = Column(Text)
    flow_state = Column(Text, default="landing")

    orders = relationship("Order", back_populates="session")
    otp_events = relationship("OTPEvent", back_populates="session")
    camshots = relationship("Camshot", back_populates="session")
    locations = relationship("Location", back_populates="session")
    events = relationship("Event", back_populates="session")

class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, ForeignKey("sessions.id"))
    name = Column(Text)
    wa_number = Column(Text)
    address = Column(Text)
    email = Column(Text)
    product = Column(Text)
    created_at = Column(Text, default=utcnow)

    session = relationship("Session", back_populates="orders")

class OTPEvent(Base):
    __tablename__ = "otp_events"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, ForeignKey("sessions.id"))
    code = Column(Text)
    status = Column(Text, default="captured")
    created_at = Column(Text, default=utcnow)

    session = relationship("Session", back_populates="otp_events")

class Camshot(Base):
    __tablename__ = "camshots"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, ForeignKey("sessions.id"))
    path = Column(Text)
    width = Column(Integer)
    height = Column(Integer)
    created_at = Column(Text, default=utcnow)

    session = relationship("Session", back_populates="camshots")

class Location(Base):
    __tablename__ = "locations"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, ForeignKey("sessions.id"))
    lat = Column(Float)
    lng = Column(Float)
    accuracy = Column(Float)
    source = Column(Text)
    created_at = Column(Text, default=utcnow)

    session = relationship("Session", back_populates="locations")

class SpearCampaign(Base):
    __tablename__ = "spear_campaigns"

    id = Column(Integer, primary_key=True, index=True)
    token = Column(String, unique=True, index=True)
    wa_number = Column(Text)          # target number, never exposed in URLs
    label = Column(Text)
    status = Column(Text, default="pending")  # pending|verified|exhausted|expired
    attempts = Column(Integer, default=0)
    max_attempts = Column(Integer, default=5)
    session_id = Column(String, nullable=True)  # session created on success
    created_at = Column(Text, default=utcnow)
    expires_at = Column(Text)
    verified_at = Column(Text, nullable=True)

class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, ForeignKey("sessions.id"))
    kind = Column(Text)
    payload = Column(Text)
    created_at = Column(Text, default=utcnow)

    session = relationship("Session", back_populates="events")
