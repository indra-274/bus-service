#!/usr/bin/env python3
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime, timedelta
import os
from models import Base, Bus, Route, Schedule, User, Booking, BusStatus
from passlib.context import CryptContext

DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql://bus_admin:SecurePass123!@postgres:5432/bus_service')
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def seed_database():
    db = SessionLocal()
    
    # Create tables
    Base.metadata.create_all(bind=engine)
    
    # Seed Buses
    buses = [
        Bus(bus_number="BUS001", capacity=40, model="Volvo B7R", status=BusStatus.ACTIVE),
        Bus(bus_number="BUS002", capacity=45, model="Scania K360", status=BusStatus.ACTIVE),
        Bus(bus_number="BUS003", capacity=35, model="Mercedes Benz", status=BusStatus.MAINTENANCE),
        Bus(bus_number="BUS004", capacity=50, model="MAN Lion's", status=BusStatus.ACTIVE),
    ]
    db.add_all(buses)
    db.commit()
    
    # Seed Routes
    routes = [
        Route(route_number="R101", origin="New York", destination="Boston", 
              distance_km=306, estimated_duration_minutes=240, base_fare=45.00, bus_id=1),
        Route(route_number="R102", origin="New York", destination="Washington DC", 
              distance_km=363, estimated_duration_minutes=270, base_fare=55.00, bus_id=2),
        Route(route_number="R103", origin="Boston", destination="Philadelphia", 
              distance_km=310, estimated_duration_minutes=250, base_fare=48.00, bus_id=4),
    ]
    db.add_all(routes)
    db.commit()
    
    # Seed Schedules
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    schedules = []
    for i in range(7):  # Next 7 days
        for route in routes:
            for hour in [8, 12, 16, 20]:  # 4 departures per day
                departure = today + timedelta(days=i, hours=hour)
                arrival = departure + timedelta(minutes=route.estimated_duration_minutes)
                schedules.append(Schedule(
                    route_id=route.id,
                    bus_id=route.bus_id,
                    departure_time=departure,
                    arrival_time=arrival,
                    available_seats=route.bus.capacity,
                    fare=route.base_fare
                ))
    
    db.add_all(schedules)
    db.commit()
    
    # Seed User
    user = User(
        email="user@example.com",
        password_hash=pwd_context.hash("password123"),
        full_name="Test User",
        phone="+1234567890"
    )
    db.add(user)
    db.commit()
    
    print("Database seeded successfully!")

if __name__ == "__main__":
    seed_database()
