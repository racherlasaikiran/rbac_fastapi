from fastapi import FastAPI
from settings.database import Base, engine
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from api_auth.routes import (
    general_auth_router, profile_auth_router, user_mgmt_auth_router
)
from api_data.routes import (
    dataset_router, academic_session_router, course_router,
    classroom_router, enrolment_router, instructor_corner_router,
    student_corner_router,
)

app = FastAPI()

Base.metadata.create_all(bind=engine)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

app.include_router(general_auth_router, prefix="/auth")
app.include_router(profile_auth_router, prefix="/auth/profile")
app.include_router(user_mgmt_auth_router, prefix="/auth/user_mgmt")
app.include_router(dataset_router, prefix="/data")
app.include_router(academic_session_router, prefix="/data/academic-sessions")
app.include_router(course_router, prefix="/data/courses")
app.include_router(classroom_router, prefix="/data/classrooms")
app.include_router(enrolment_router, prefix="/data/enrolment")
app.include_router(instructor_corner_router, prefix="/data/instructor-corner")
app.include_router(student_corner_router, prefix="/data/student-corner")

