from pydantic import (
    BaseModel, Field, ConfigDict,
    field_serializer, model_serializer
)
from typing import Optional, List, Any
from datetime import datetime, date


# OUTPUT/Responses -- class name ends with Out
# INPUT/Requests -- class name ends with In


# _dataset:
class DatasetIndexOut(BaseModel):
    id: int = Field(alias="dataset_id")
    dataset_code: str | None
    dataset: str
    allowed_user_ids: list | None
    
    class Config:
        from_attributes = True
        validate_by_name = True

class DatasetPermissionIn(BaseModel):
    dataset_id: Optional[int] = None
    px_create: Optional[bool] = None
    px_read: Optional[bool] = None
    px_update: Optional[bool] = None
    px_delete: Optional[bool] = None


class DatasetPermissionOut:
    # Preferably for individual user's profiling
    pass


# academic_session:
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

class AcademicSessionIn(BaseModel):
    session: Optional[str] = None
    start_date: Optional[str] = None
    tentative_end_date: Optional[str] = None # Typically + 10 weeks if not substituted
    actual_end_date: Optional[str] = None
    remarks: Optional[str] = None


# courses:
class CourseListOut(BaseModel):
    id: int = Field(alias="course_id")
    course_code: str
    course: str

    class Config:
        from_attributes = True
        validate_by_name = True

class CourseDetailOut(CourseListOut):
    prerequisite_courses: Optional[list[CourseListOut]] = None

class CourseIn(BaseModel):
    course: Optional[str] = None
    course_code: Optional[str] = None
    prerequisite_course_ids: Any = None

# classrooms:
class ClassroomListOut(BaseModel):
    id: int = Field(alias="classroom_id")
    classroom_code: Optional[str] = None
    academic_session_id: int
    academic_session: str
    course_id: int
    course_code: str
    instructor_id: int
    instructor: str
    course: str


class ClassroomDetailOut(ClassroomListOut):
    students_enrolled: int
    class_capacity: int
    course_start_date: str
    course_end_date: str
    class_start_time: str
    class_end_time: str


class ClassroomAddIn(BaseModel):
    session_id: Optional[int] = None
    course_id: Optional[int] = None
    fee: Optional[int] = None
    instructor_id: Optional[int] = None
    class_capacity: Optional[int] = None
    homework_weight: Optional[int] = None
    quiz_weight: Optional[int] = None
    exam_weight: Optional[int] = None
    remarks: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None


class ClassroomEditIn(BaseModel):
    instructor_id: Optional[int] = None
    class_capacity: Optional[int] = None
    remarks: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None


# Enrolments
class EnrolmentIn(BaseModel):
    student_ids: Any = None


# Instructor corner
class InstructorCornerClassroomIn(BaseModel):
    homework_weight: Optional[int] = None
    quiz_weight: Optional[int] = None
    exam_weight: Optional[int] = None
    pass_score: Optional[int] = None
    remarks: Optional[str] = None


class InstructorCornerStudentIn(BaseModel):
    student_id: int
    homework_score: Optional[float] = None
    quiz_score: Optional[float] = None
    exam_score: Optional[float] = None
    remarks: Optional[str] = None


# Student corner
class EnrolmentListOut(BaseModel):
    id: int = Field(alias="enrolment_id")
    classroom_id: int
    classroom_code: str
    classroom_timings: Optional[str] = None
    academic_session_id: int
    acacademic_session: str    
    course_id: int
    course_code: str
    course: str
    course_duration: Optional[str] = None

class EnrolmentDetailOut(EnrolmentListOut):
    homework_score: Optional[float] = None
    quiz_score: Optional[float] = None
    exam_score: Optional[float] = None
    total_score: Optional[float] = None
    result: Optional[str] = None
    