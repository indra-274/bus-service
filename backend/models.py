from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean, ForeignKey, Enum
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
import enum

Base = declarative_base()

class BusStatus(enum.Enum):
    ACTIVE = "active"
    MAINTENANCE = "maintenance"
    INACTIVE = "inactive"

class BookingStatus(enum.Enum):
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    PENDING = "pending"

class Bus(Base):
    __tablename__ = 'buses'
    
    id = Column(Integer, primary_key=True)
    bus_number = Column(String(20), unique=True, nullable=False)
    capacity = Column(Integer, nullable=False)
    model = Column(String(100))
    status = Column(Enum(BusStatus), default=BusStatus.ACTIVE)
    current_location = Column(String(200))
    last_updated = Column(DateTime, default=datetime.utcnow)
    
    routes = relationship("Route", back_populates="bus")
    schedules = relationship("Schedule", back_populates="bus")

class Route(Base):
    __tablename__ = 'routes'
    
    id = Column(Integer, primary_key=True)
    route_number = Column(String(20), unique=True, nullable=False)
    origin = Column(String(100), nullable=False)
    destination = Column(String(100), nullable=False)
    distance_km = Column(Float)
    estimated_duration_minutes = Column(Integer)
    base_fare = Column(Float, nullable=False)
    bus_id = Column(Integer, ForeignKey('buses.id'))
    
    bus = relationship("Bus", back_populates="routes")
    schedules = relationship("Schedule", back_populates="route")

class Schedule(Base):
    __tablename__ = 'schedules'
    
    id = Column(Integer, primary_key=True)
    route_id = Column(Integer, ForeignKey('routes.id'))
    bus_id = Column(Integer, ForeignKey('buses.id'))
    departure_time = Column(DateTime, nullable=False)
    arrival_time = Column(DateTime, nullable=False)
    available_seats = Column(Integer, nullable=False)
    fare = Column(Float, nullable=False)
    
    route = relationship("Route", back_populates="schedules")
    bus = relationship("Bus", back_populates="schedules")
    bookings = relationship("Booking", back_populates="schedule")

class User(Base):
    __tablename__ = 'users'
    
    id = Column(Integer, primary_key=True)
    email = Column(String(100), unique=True, nullable=False)
    password_hash = Column(String(200), nullable=False)
    full_name = Column(String(100))
    phone = Column(String(20))
    created_at = Column(DateTime, default=datetime.utcnow)
    
    bookings = relationship("Booking", back_populates="user")

class Booking(Base):
    __tablename__ = 'bookings'
    
    id = Column(Integer, primary_key=True)
    booking_reference = Column(String(20), unique=True, nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'))
    schedule_id = Column(Integer, ForeignKey('schedules.id'))
    seat_numbers = Column(String(200))  # Comma-separated seat numbers
    total_fare = Column(Float, nullable=False)
    status = Column(Enum(BookingStatus), default=BookingStatus.PENDING)
    booked_at = Column(DateTime, default=datetime.utcnow)
    
    user = relationship("User", back_populates="bookings")
    schedule = relationship("Schedule", back_populates="bookings")
