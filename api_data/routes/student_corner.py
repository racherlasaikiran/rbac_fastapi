from typing import List
from settings.database import get_db
from settings.responses import StandardDataResponse, success_response, error_response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from fastapi import APIRouter, Request, Depends
from api_auth.utils.pagination import paginate
from ..utils.user_px_checks import _validate_logged_in_user, _validate_dataset_permission
from api_auth.utils.field_validations import is_date_valid, datestr_to_date
from api_data.models import TblEnrolment, TblClassroom
from api_data.schemas import EnrolmentListOut, EnrolmentDetailOut
from api_auth.utils.security import decode_jwt, AUTH_SCHEME
from api_auth.models import TblUser
from jose.exceptions import JWTError, ExpiredSignatureError
from datetime import datetime


# A student can view only his/her classroom enrolments
# They can just view stats
# Editing data is currently not enabled, as they can just see their enrolments, scores


class StudentCornerController:
    def __init__(self):
        self.router = APIRouter(tags=["Student corner"])
        self.router.add_api_route("/enrolments", self.get_all_enrolments, methods=["GET"])
        self.router.add_api_route("/enrolments/{enrolment_id}", self.get_enrolment, methods=["GET"])


    def get_all_enrolments(self, request: Request, db: Session=Depends(get_db)):
        # Filter by session/course
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = _validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = _validate_dataset_permission(
                MODULE_PX="STUDENT_INFO",
                notfound_msg="You do not have permissions to access your enrolments' data yet",
                logged_in_user_obj=logged_in_user_obj, db=db,
            )
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_read:
                return error_response(401, "You do not have the permission to view your enrolments' data yet")
            # enrolments list for the logged in user
            enrolment_queryset = (
                db.query(TblEnrolment)
                    .join(TblClassroom)
                    .filter(
                    TblEnrolment.status,
                    TblEnrolment.student_id == logged_in_user_obj.id,
                )
            )
            # optional filters - session_id and course_id
            session_id = request.query_params.get("session_id")
            course_id = request.query_params.get("course_id")
            session_id = int(session_id) if str(session_id).isdigit() and session_id is not None else None
            course_id = int(course_id) if str(course_id).isdigit() and course_id is not None else None
            if session_id: 
                enrolment_queryset = enrolment_queryset.filter(TblClassroom.session_id == session_id)
            if course_id: 
                enrolment_queryset = enrolment_queryset.filter(TblClassroom.course_id == course_id)
            # optional pagination
            page = request.query_params.get("page")
            size = request.query_params.get("size")
            transformer = lambda items: [
                EnrolmentListOut(
                    enrolment_id=item.id,
                    classroom_id=item.classroom.id,
                    classroom_code=item.classroom.classroom_code,
                    classroom_timings=(f"{item.classroom.start_time.strftime('%I:%M %p')} to {item.classroom.end_time.strftime('%I:%M %p')}"),
                    academic_session_id=item.classroom.session.id,
                    acacademic_session=item.classroom.session.session,
                    course_duration=(f"{datetime.strftime(item.classroom.session.start_date, '%B %d, %Y')} to {datetime.strftime(item.classroom.session.tentative_end_date, '%B %d, %Y')}"),
                    course_id=item.classroom.course.id,
                    course_code=item.classroom.course.course_code,
                    course=item.classroom.course.course,
                ) for item in items
            ]
            if page is not None and size is not None:
                paginated_data = paginate(
                    enrolment_queryset, 
                    int(page), int(size), 
                    route="data/student-corner/enrolments", 
                    transformer=transformer
                )
                return {"success": 1, **paginated_data}
            return {"success": 1, "data": transformer(enrolment_queryset.order_by("id").all())}
        except Exception as e:
            return error_response(500, "Server side error - /data/student-corner", desc=str(e))


    def get_enrolment(self, enrolment_id: int, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = _validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = _validate_dataset_permission(
                MODULE_PX="STUDENT_INFO",
                notfound_msg="You do not have permissions to access your enrolments' data yet",
                logged_in_user_obj=logged_in_user_obj, db=db,
            )
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_read:
                return error_response(401, "You do not have the permission to view your enrolments' data yet")
            enrolment_obj = db.query(TblEnrolment).filter(
                TblEnrolment.status,
                TblEnrolment.id == enrolment_id
            ).first()
            if not enrolment_obj:
                return error_response(404, "Please ensure you choose a valid enrolment class from your list")
            if enrolment_obj.student_id != logged_in_user_obj.id:
                return error_response(403, "You are not allowed to view an enrolment item of another student")
            data = EnrolmentDetailOut(
                enrolment_id=enrolment_obj.id,
                classroom_id=enrolment_obj.classroom.id,
                classroom_code=enrolment_obj.classroom.classroom_code,
                classroom_timings=(f"{enrolment_obj.classroom.start_time.strftime('%I:%M %p')} to {enrolment_obj.classroom.end_time.strftime('%I:%M %p')}"),
                academic_session_id=enrolment_obj.classroom.session.id,
                acacademic_session=enrolment_obj.classroom.session.session,
                course_id=enrolment_obj.classroom.course.id,
                course_code=enrolment_obj.classroom.course.course_code,
                course=enrolment_obj.classroom.course.course,
                course_duration=(f"{datetime.strftime(enrolment_obj.classroom.session.start_date, '%B %d, %Y')} to {datetime.strftime(enrolment_obj.classroom.session.tentative_end_date, '%B %d, %Y')}"),
                homework_score=enrolment_obj.homework_score,
                quiz_score=enrolment_obj.quiz_score,
                exam_score=enrolment_obj.exam_score,
                total_score=enrolment_obj.total_score,
                result=(
                    "Passed" if enrolment_obj.passed is True
                    else "Failed" if enrolment_obj.passed is False
                    else "TBD"
                )
            )
            return {"success": 1, "data": data}
        except Exception as e:
            return error_response(500, f"Server side error - /data/student-corner/{enrolment_id}", desc=str(e))


student_corner_router = StudentCornerController().router
