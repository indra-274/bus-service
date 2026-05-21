from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, desc
from sqlalchemy.orm import sessionmaker, Session
from datetime import datetime, timedelta
import redis
import json
import os
from typing import List, Optional
from pydantic import BaseModel
import secrets
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from fastapi.responses import Response

# Import models
from models import Base, Bus, Route, Schedule, User, Booking, BusStatus, BookingStatus

# Database setup
DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql://bus_admin:SecurePass123!@postgres:5432/bus_service')
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Redis setup
redis_client = redis.Redis(
    host=os.getenv('REDIS_URL', 'redis'),
    port=6379,
    decode_responses=True
)

# Create tables
Base.metadata.create_all(bind=engine)

# Prometheus metrics
REQUEST_COUNT = Counter('http_requests_total', 'Total HTTP requests', ['method', 'endpoint'])
REQUEST_LATENCY = Histogram('http_request_latency_seconds', 'HTTP request latency')

# FastAPI app
app = FastAPI(title="Bus Service API", version="1.0.0")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models
class BusCreate(BaseModel):
    bus_number: str
    capacity: int
    model: str

class RouteCreate(BaseModel):
    route_number: str
    origin: str
    destination: str
    distance_km: float
    estimated_duration_minutes: int
    base_fare: float
    bus_id: int

class BookingRequest(BaseModel):
    user_id: int
    schedule_id: int
    seat_numbers: List[str]

class LocationUpdate(BaseModel):
    bus_id: int
    latitude: float
    longitude: float

# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# API Endpoints

@app.get("/")
async def root():
    REQUEST_COUNT.labels(method="GET", endpoint="/").inc()
    return {
        "service": "Bus Service API",
        "version": "1.0.0",
        "endpoints": {
            "buses": "/api/buses",
            "routes": "/api/routes",
            "schedules": "/api/schedules",
            "booking": "/api/bookings",
            "tracking": "/api/tracking"
        }
    }

@app.get("/api/buses")
async def get_buses(db: Session = Depends(get_db)):
    """Get all buses"""
    REQUEST_COUNT.labels(method="GET", endpoint="/api/buses").inc()
    buses = db.query(Bus).all()
    return {"buses": [{"id": b.id, "bus_number": b.bus_number, "capacity": b.capacity, 
                       "model": b.model, "status": b.status.value} for b in buses]}

@app.post("/api/buses")
async def create_bus(bus: BusCreate, db: Session = Depends(get_db)):
    """Create a new bus"""
    REQUEST_COUNT.labels(method="POST", endpoint="/api/buses").inc()
    new_bus = Bus(
        bus_number=bus.bus_number,
        capacity=bus.capacity,
        model=bus.model
    )
    db.add(new_bus)
    db.commit()
    db.refresh(new_bus)
    return {"message": "Bus created", "bus_id": new_bus.id}

@app.get("/api/routes")
async def get_routes(origin: Optional[str] = None, destination: Optional[str] = None, 
                     db: Session = Depends(get_db)):
    """Search routes by origin and destination"""
    REQUEST_COUNT.labels(method="GET", endpoint="/api/routes").inc()
    
    # Check cache first
    cache_key = f"routes:{origin}:{destination}"
    cached_result = redis_client.get(cache_key)
    if cached_result:
        return json.loads(cached_result)
    
    query = db.query(Route)
    if origin:
        query = query.filter(Route.origin.ilike(f"%{origin}%"))
    if destination:
        query = query.filter(Route.destination.ilike(f"%{destination}%"))
    
    routes = query.all()
    result = {"routes": [{"id": r.id, "route_number": r.route_number, "origin": r.origin,
                          "destination": r.destination, "distance_km": r.distance_km,
                          "base_fare": r.base_fare} for r in routes]}
    
    # Cache for 5 minutes
    redis_client.setex(cache_key, 300, json.dumps(result))
    return result

@app.get("/api/schedules/{route_id}")
async def get_schedules(route_id: int, date: Optional[str] = None, 
                        db: Session = Depends(get_db)):
    """Get schedules for a specific route"""
    REQUEST_COUNT.labels(method="GET", endpoint="/api/schedules/{route_id}").inc()
    
    query = db.query(Schedule).filter(Schedule.route_id == route_id)
    
    if date:
        target_date = datetime.strptime(date, "%Y-%m-%d")
        start_date = target_date.replace(hour=0, minute=0, second=0)
        end_date = target_date.replace(hour=23, minute=59, second=59)
        query = query.filter(Schedule.departure_time.between(start_date, end_date))
    
    schedules = query.order_by(Schedule.departure_time).all()
    return {"schedules": [{"id": s.id, "departure_time": s.departure_time.isoformat(),
                           "arrival_time": s.arrival_time.isoformat(),
                           "available_seats": s.available_seats, "fare": s.fare} 
                          for s in schedules]}

@app.post("/api/bookings")
async def create_booking(booking: BookingRequest, db: Session = Depends(get_db)):
    """Book seats for a schedule"""
    REQUEST_COUNT.labels(method="POST", endpoint="/api/bookings").inc()
    
    # Get schedule
    schedule = db.query(Schedule).filter(Schedule.id == booking.schedule_id).first()
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    
    # Check seat availability
    if schedule.available_seats < len(booking.seat_numbers):
        raise HTTPException(status_code=400, detail="Not enough seats available")
    
    # Generate booking reference
    booking_ref = secrets.token_hex(4).upper()
    
    # Create booking
    new_booking = Booking(
        booking_reference=booking_ref,
        user_id=booking.user_id,
        schedule_id=booking.schedule_id,
        seat_numbers=",".join(booking.seat_numbers),
        total_fare=schedule.fare * len(booking.seat_numbers),
        status=BookingStatus.CONFIRMED
    )
    
    # Update available seats
    schedule.available_seats -= len(booking.seat_numbers)
    
    db.add(new_booking)
    db.commit()
    db.refresh(new_booking)
    
    # Clear cache
    redis_client.delete(f"schedule:{schedule.id}")
    
    return {
        "message": "Booking confirmed",
        "booking_reference": booking_ref,
        "total_fare": new_booking.total_fare,
        "seats": booking.seat_numbers
    }

@app.get("/api/bookings/{booking_reference}")
async def get_booking(booking_reference: str, db: Session = Depends(get_db)):
    """Get booking details"""
    REQUEST_COUNT.labels(method="GET", endpoint="/api/bookings/{booking_reference}").inc()
    
    booking = db.query(Booking).filter(
        Booking.booking_reference == booking_reference.upper()
    ).first()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    
    return {
        "booking_reference": booking.booking_reference,
        "status": booking.status.value,
        "total_fare": booking.total_fare,
        "seat_numbers": booking.seat_numbers.split(","),
        "booked_at": booking.booked_at.isoformat()
    }

@app.post("/api/tracking/location")
async def update_location(location: LocationUpdate):
    """Update bus real-time location"""
    REQUEST_COUNT.labels(method="POST", endpoint="/api/tracking/location").inc()
    
    # Store in Redis with expiry (1 hour)
    redis_client.setex(
        f"bus_location:{location.bus_id}",
        3600,
        json.dumps({"lat": location.latitude, "lng": location.longitude, "timestamp": datetime.now().isoformat()})
    )
    
    # Also store in a real-time stream
    redis_client.xadd("bus_locations", {
        "bus_id": location.bus_id,
        "lat": location.latitude,
        "lng": location.longitude,
        "timestamp": datetime.now().isoformat()
    })
    
    return {"message": "Location updated"}

@app.get("/api/tracking/location/{bus_id}")
async def get_bus_location(bus_id: int):
    """Get current bus location"""
    location = redis_client.get(f"bus_location:{bus_id}")
    if location:
        return json.loads(location)
    return {"message": "No location data available"}

@app.get("/api/tracking/realtime")
async def get_realtime_updates():
    """Get recent bus location updates"""
    # Get last 10 updates from stream
    updates = redis_client.xrevrange("bus_locations", count=10)
    locations = []
    for update_id, data in updates:
        locations.append({
            "bus_id": int(data[b'bus_id']),
            "latitude": float(data[b'lat']),
            "longitude": float(data[b'lng']),
            "timestamp": data[b'timestamp'].decode()
        })
    return {"updates": locations}

@app.get("/metrics")
async def get_metrics():
    """Prometheus metrics endpoint"""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

@app.get("/api/dashboard/stats")
async def get_dashboard_stats(db: Session = Depends(get_db)):
    """Get dashboard statistics"""
    REQUEST_COUNT.labels(method="GET", endpoint="/api/dashboard/stats").inc()
    
    total_buses = db.query(Bus).count()
    active_buses = db.query(Bus).filter(Bus.status == BusStatus.ACTIVE).count()
    total_routes = db.query(Route).count()
    today_bookings = db.query(Booking).filter(
        Booking.booked_at >= datetime.now().replace(hour=0, minute=0, second=0)
    ).count()
    
    return {
        "total_buses": total_buses,
        "active_buses": active_buses,
        "total_routes": total_routes,
        "today_bookings": today_bookings,
        "timestamp": datetime.now().isoformat()
    }
