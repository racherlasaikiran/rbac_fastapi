from typing import List
from settings.database import get_db
from settings.responses import StandardDataResponse, success_response, error_response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from fastapi import APIRouter, Request, Depends
from api_auth.utils.pagination import paginate
from api_auth.utils.field_validations import is_date_valid, datestr_to_date
from api_data.models import (
    LkpDatasetIndex, TblDatasetPermission,
    LkpCourse, LkpAcademicSession, TblClassroom, TblEnrolment
)
from api_data.schemas import EnrolmentIn
from api_auth.utils.security import decode_jwt, AUTH_SCHEME
from api_auth.models import TblUser
from jose.exceptions import JWTError, ExpiredSignatureError
from datetime import datetime
from ..utils.user_px_checks import _validate_logged_in_user, _validate_dataset_permission


# Enrol/unenrol one or more students at a time, for a classroom - student_ids: [] (TblUser.role_id == 4)
# Ignore soft delete, remove entire objects on self.unenrol_students()

class EnrolmentController:
    def __init__(self):
        self.router = APIRouter(tags=["Student enrolments"])
        self.router.add_api_route("/enrol/{classroom_id}", self.enrol_students, methods=["POST"])
        self.router.add_api_route("/unenrol/{classroom_id}", self.unenrol_students, methods=["DELETE"])


    def _run_precheck(self, classroom_id: int, student_id: int, session_obj: LkpAcademicSession, db: Session):
        classroom_obj = db.query(TblClassroom).filter(TblClassroom.id == classroom_id).first()
        course_obj = db.query(LkpCourse).filter(LkpCourse.id == classroom_obj.course_id).first()
        # prerequisite checks
        prerequisites_required = course_obj.prerequisite_course_ids
        if prerequisites_required:
            completed_prerequisites = (
                db.query(TblClassroom.course_id)
                .join(TblEnrolment, TblEnrolment.classroom_id == TblClassroom.id)
                .join(LkpAcademicSession, LkpAcademicSession.id == TblClassroom.session_id)
                .filter(
                    TblEnrolment.status,
                    TblEnrolment.passed.is_(True),
                    TblEnrolment.student_id == student_id,
                    TblClassroom.course_id.in_(prerequisites_required),
                    LkpAcademicSession.start_date < session_obj.start_date
                )
                .distinct().all()
            )
            completed_course_ids = {course_id for (course_id,) in completed_prerequisites}
            if not set(prerequisites_required).issubset(completed_course_ids):
                return False, "INCOMPLETE_PREREQUISITES"
        # duplicate checks
        having_duplicates = db.query(TblEnrolment).filter(
            TblEnrolment.status,
            TblEnrolment.student_id == student_id,
            TblEnrolment.classroom_id == classroom_id,
        ).all()
        if having_duplicates:
            return False, "DUPLICATES_DETECTED"
        return True, None


    async def enrol_students(self, classroom_id: int, payload: EnrolmentIn, request: Request, db:Session=Depends(get_db)):
        """
            Check if:
            1. academic_session is about to start, if the academic_session.start_date has already passed, do not consider it
            2. classroom capacity has reached maximum or vacancy is there (Enrolment is on first-come first-serve basis)
            3. taking student_id as well, check if the prerequisites are met
        """
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = _validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = _validate_dataset_permission(
                MODULE_PX="COURSES_SESSIONS",
                notfound_msg="You do not have permissions to handle enrolments' data",
                logged_in_user_obj=logged_in_user_obj, db=db,
            )
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_update:
                return error_response(401, "You do not have the permission to enrol students to a classroom")
            # Check if the session is still valid
            classroom_obj = db.query(TblClassroom).filter(TblClassroom.id == classroom_id).first()
            session_obj = db.query(LkpAcademicSession).filter(LkpAcademicSession.id == classroom_obj.session_id).first()
            if session_obj.start_date < datetime.today().date():
                return error_response(401)
            # Check student id list and role verification
            if not payload.student_ids or not isinstance(payload.student_ids, (list, tuple, set)):
                return error_response(400, "Please ensure to pass the student_ids (user_ids) in an array/list")
            student_ids = set(payload.student_ids)
            are_valid_students = db.scalars(
                select(TblUser.role_id).where(TblUser.id.in_(payload.student_ids)).distinct()
            ).all() == [4]
            if not are_valid_students:
                return error_response(400, "Please ensure the sent ids are of student role")
            # Check if capacity allows
            incoming_student_count = len(student_ids)
            if classroom_obj.class_capacity < incoming_student_count + classroom_obj.students_enrolled:
                excess_ = incoming_student_count + classroom_obj.students_enrolled - classroom_obj.class_capacity
                return error_response(
                    400, 
                    f"Only few seats are available, the incoming student count exceeds the capacity by {excess_}. Please consider fewer students."
                )
            # check individual student_id validation
            valid_enrolments = 0
            valid_enrolment_objects = []
            invalid_enrolments_pq_fail = 0
            invalid_enrolments_dup_fail = 0
            for student_id in student_ids:
                ok_, error = self._run_precheck(
                    student_id=student_id, classroom_id=classroom_id, 
                    db=db, session_obj=session_obj,
                )
                if not ok_:
                    if error == "INCOMPLETE_PREREQUISITES": invalid_enrolments_pq_fail += 1
                    if error == "DUPLICATES_DETECTED": invalid_enrolments_dup_fail += 1
                else:
                    new_enrolment_obj = TblEnrolment(
                        classroom_id=classroom_id, 
                        student_id=student_id,
                        created_by_user_id=logged_in_user_obj.id,
                        created_at=datetime.now()
                    )
                    valid_enrolment_objects.append(new_enrolment_obj)
                    valid_enrolments += 1
            counts = {
                "valid_enrolments": valid_enrolments,
                "failed_due_to_no_prerequisites": invalid_enrolments_pq_fail, 
                "failed_due_to_duplicates": invalid_enrolments_dup_fail,
            }
            counts = {k: v for k, v in counts.items() if v != 0}
            if valid_enrolments and valid_enrolment_objects:
                db.add_all(valid_enrolment_objects)
                classroom_obj.students_enrolled += valid_enrolments
                classroom_obj.updated_by_user_id = logged_in_user_obj.id
                classroom_obj.updated_at = datetime.now()
                db.commit()
                if valid_enrolments == incoming_student_count:
                    return success_response("Enrolment entirely successful for the chosen students")
                else:
                    return success_response(f"Enrolment partially successful for {valid_enrolments}/{incoming_student_count} students", counts=counts)
            else:
                return error_response(400, "Enrolment entirely failed for the chosen students", counts=counts)
        except Exception as e:
            db.rollback()
            return error_response(500, f"Server side error - POST /enrolment/enrol/{classroom_id}. Atomic transaction active - no db activity taken place", desc=str(e))
        

    async def unenrol_students(self, classroom_id: int, payload: EnrolmentIn, request: Request, db:Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = _validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = _validate_dataset_permission(
                MODULE_PX="COURSES_SESSIONS",
                notfound_msg="You do not have permissions to handle enrolments' data",
                logged_in_user_obj=logged_in_user_obj, db=db,
            )
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_update:
                return error_response(401, "You do not have the permission to unenrol students from a classroom")
            classroom_obj = db.query(TblClassroom).filter(TblClassroom.id == classroom_id).first()
            if not classroom_obj:
                return error_response(404, "Classroom not found")
            if not classroom_obj.status:
                return error_response(404, "The chosen classroom is deactivated")
            student_ids = set(payload.student_ids)
            potential_records = db.query(TblEnrolment).filter(
                TblEnrolment.status,
                TblEnrolment.classroom_id == classroom_id,
                TblEnrolment.student_id.in_(student_ids)
            )
            if not potential_records.count():
                return error_response(404, "No such enrolment records found, ignoring this request")
            deleted_records = potential_records.delete(synchronize_session=False)
            classroom_obj.students_enrolled -= deleted_records
            classroom_obj.updated_by_user_id = logged_in_user_obj.id
            classroom_obj.updated_at = datetime.now()
            db.commit()
            return success_response("Successfully unenroled the selected students")
        except Exception as e:
            db.rollback()
            return error_response(500, f"Server side error - POST /enrolment/unenrol/{classroom_id}", desc=str(e))


enrolment_router = EnrolmentController().router
