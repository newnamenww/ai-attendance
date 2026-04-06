from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.dialects.postgresql import ARRAY
from pgvector.sqlalchemy import Vector
from app.db.base import Base
from datetime import datetime, timezone

Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String)

class FaceEmbedding(Base):
    __tablename__ = "face_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True)

    # 🔥 pgvector column (512-d)
    vector = Column(Vector(512))

class RecognitionLog(Base):
    __tablename__ = "recognition_logs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=True)
    confidence = Column(Float)
    camera_id = Column(String)
    camera_time = Column(Float)
    system_time = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Attendance(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer)
    check_in = Column(DateTime)
    check_out = Column(DateTime)


class SystemLog(Base):
    __tablename__ = "system_logs"
    id = Column(Integer, primary_key=True)
    level = Column(String)
    event = Column(String)
    message = Column(String)
    camera_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# Indexes
Index("idx_user_id", FaceEmbedding.user_id)
Index("idx_log_user_id", RecognitionLog.user_id)
Index("idx_attendance_user", Attendance.user_id)