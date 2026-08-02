from pydantic import BaseModel, Field, ConfigDict, field_serializer
from typing import Optional, List, Any
from datetime import datetime, date


# OUTPUT/Responses

class DatasetIndexOut(BaseModel):
    id: int = Field(alias="dataset_id")
    dataset_code: str | None
    dataset: str
    allowed_user_ids: list | None
    
    class Config:
        from_attributes = True
        validate_by_name = True


class DatasetPermissionOut:
    # Preferably for individual user's profiling
    pass


class AcademicSessionListOut(BaseModel):
    id: int = Field(alias="academic_session_id")
    session: str
    start_date: date

    @field_serializer("start_date")
    def serialize_date(self, value: date):
        return value.strftime("%B %d, %Y")
    class Config:
        from_attributes = True
        validate_by_name = True


class AcademicSessionDetailOut(AcademicSessionListOut):
    tentative_end_date: date
    actual_end_date: Optional[date] = None
    remarks: Optional[str] = None
    created_by_user_id: Optional[int] = None
    created_by_user: Optional[str] = None
    created_at: Optional[datetime] = None

    @field_serializer("tentative_end_date", "actual_end_date")
    def serialize_dates(self, value: date | None):
        return value.strftime("%B %d, %Y") if value else None
    
    @field_serializer("created_at")
    def serialize_timestamps(self, value: datetime | None):
        return value.strftime("%B %d, %Y %I:%M %p") if value else None


class CourseListOut(BaseModel):
    id: int = Field(alias="course_id")
    course_code: str
    course: str

    class Config:
        from_attributes = True
        validate_by_name = True

class CourseDetailOut(CourseListOut):
    prerequisite_courses: Optional[list[CourseListOut]] = None


# INPUT/Requests
class DatasetPermissionIn(BaseModel):
    dataset_id: Optional[int] = None
    px_create: Optional[bool] = None
    px_read: Optional[bool] = None
    px_update: Optional[bool] = None
    px_delete: Optional[bool] = None



class AcademicSessionIn(BaseModel):
    session: Optional[str] = None
    start_date: Optional[str] = None
    tentative_end_date: Optional[str] = None # Typically + 10 weeks if not substituted
    actual_end_date: Optional[str] = None
    remarks: Optional[str] = None


class CourseIn(BaseModel):
    course: Optional[str] = None
    course_code: Optional[str] = None
    prerequisite_course_ids: Any = None
