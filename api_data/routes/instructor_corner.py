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
from api_data.schemas import ClassroomListOut, ClassroomDetailOut, InstructorCornerClassroomIn, InstructorCornerStudentIn
from api_auth.utils.security import decode_jwt, AUTH_SCHEME
from api_auth.models import TblUser
from jose.exceptions import JWTError, ExpiredSignatureError
from datetime import datetime


# A teacher/instructor can view what classrooms he/she been assigned to
# Also should be able to view the course info (timings, session details)
# No other user roles are allowed to view this info


class InstructorCornerController:
    def __init__(self):
        self.router = APIRouter(tags=["Instructor corner"])
        self.router.add_api_route("/classrooms", self.get_all_classrooms, methods=["GET"])
        self.router.add_api_route("/classrooms/{classroom_id}", self.get_classroom, methods=["GET"])
        self.router.add_api_route("/classrooms/{classroom_id}", self.update_classroom, methods=["PATCH"])
        self.router.add_api_route("/grade/classrooms/{classroom_id}", self.grade_students, methods=["PATCH"])


    def get_all_classrooms(self, request: Request, db:Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = _validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = _validate_dataset_permission(
                MODULE_PX="INSTRUCTOR_INFO",
                notfound_msg="You do not have permissions to view assigned classrooms",
                logged_in_user_obj=logged_in_user_obj, db=db,
            )
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_read:
                return error_response(401, "You do not have the permission to view your allotted classrooms' information")
            classroom_queryset = db.query(TblClassroom).filter(
                TblClassroom.status,
                TblClassroom.instructor_id == logged_in_user_obj.id,
            )
            # Optional pagination
            page = request.query_params.get("page")
            size = request.query_params.get("size")
            transformer = lambda items: [
                ClassroomListOut(
                    classroom_id=item.id,
                    classroom_code=item.classroom_code,
                    academic_session_id=item.session_id,
                    academic_session=item.session.session,
                    course_id=item.course_id,
                    course_code=item.course.course_code,
                    instructor_id=item.instructor_id,
                    instructor=item.instructor.name,
                    course=item.course.course
                ) for item in items
            ]
            if page is not None and size is not None:
                paginated_data = paginate(
                    classroom_queryset, 
                    int(page), int(size), 
                    route="data/instructor-corner/classrooms", 
                    transformer=transformer
                )
                return {"success": 1, **paginated_data}
            return {"success": 1, "data": transformer(classroom_queryset.order_by("id").all())}
        except Exception as e:
            return error_response(500, f"Server side error - GET /instructor-corner/classrooms", desc=str(e))


    def get_classroom(self, classroom_id: int, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = _validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = _validate_dataset_permission(
                MODULE_PX="INSTRUCTOR_INFO",
                notfound_msg="You do not have permissions to view assigned classrooms",
                logged_in_user_obj=logged_in_user_obj, db=db,
            )
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_read:
                return error_response(401, "You do not have the permission to view your allotted classrooms' information")
            classroom_obj = db.query(TblClassroom).filter(
                TblClassroom.status, 
                TblClassroom.id == classroom_id,
            ).first()
            if not classroom_obj:
                return error_response(404, "Classroom not found")
            if not classroom_obj.status:
                return error_response(404, "Classroom is not active, please reach out to an office staff member to activate")
            if classroom_obj.instructor_id != logged_in_user_obj.id:
                return error_response(403, "You are not allowed to view classrooms' that you are not an instructor for")
            data = ClassroomDetailOut(
                classroom_id=classroom_obj.id,
                classroom_code=classroom_obj.classroom_code,
                academic_session_id=classroom_obj.session_id,
                academic_session=classroom_obj.session.session,
                course_id=classroom_obj.course_id,
                course_code=classroom_obj.course.course_code,
                instructor_id=classroom_obj.instructor_id,
                instructor=classroom_obj.instructor.name,
                course=classroom_obj.course.course,
                class_capacity=classroom_obj.class_capacity,
                students_enrolled=classroom_obj.students_enrolled,
                course_start_date=datetime.strftime(classroom_obj.session.start_date, "%B %d, %Y"),
                course_end_date=datetime.strftime(classroom_obj.session.tentative_end_date, "%B %d, %Y"),
                class_start_time = classroom_obj.start_time.strftime("%I:%M %p"),
                class_end_time = classroom_obj.end_time.strftime("%I:%M %p"),
            )
            return {"success": 1, "data": data}
        except Exception as e:
            return error_response(500, f"Server side error - GET /instructor-corner/classrooms/{classroom_id}", desc=str(e))


    def update_classroom(self, classroom_id: int, payload: InstructorCornerClassroomIn, request: Request, db: Session=Depends(get_db)):
        # Instructor can edit only weightage, pass_score and remarks
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = _validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = _validate_dataset_permission(
                MODULE_PX="INSTRUCTOR_CLASSROOM",
                notfound_msg="You do not have permissions to update assigned classrooms, you strictly need to be an instructor",
                logged_in_user_obj=logged_in_user_obj, db=db,
            )
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_update:
                return error_response(401, "You do not have the permission to view your allotted classrooms' information")
            classroom_obj = db.query(TblClassroom).filter(
                TblClassroom.status, 
                TblClassroom.id == classroom_id,
            ).first()
            if not classroom_obj:
                return error_response(404, "Classroom not found")
            if not classroom_obj.status:
                return error_response(404, "Classroom is not active, please reach out to an office staff member to activate")
            if classroom_obj.instructor_id != logged_in_user_obj.id:
                return error_response(403, "You are not allowed to modify classrooms that you are not an instructor for")
            # supplied vs existing consideration for the weightage
            incoming_changes = []
            # homework_weight
            if payload.homework_weight is not None:
                if payload.homework_weight != (classroom_obj.homework_weight or 0):
                    incoming_changes.append("homework_weight")
                homework_weight_ = payload.homework_weight
            else:
                homework_weight_ = (classroom_obj.homework_weight or 0)
            # quiz_weight
            if payload.quiz_weight is not None:
                if payload.quiz_weight != (classroom_obj.quiz_weight or 0):
                    incoming_changes.append("quiz_weight")
                quiz_weight_ = payload.quiz_weight
            else:
                quiz_weight_ = (classroom_obj.quiz_weight or 0)
            # exam_weight
            if payload.exam_weight is not None:
                if payload.exam_weight != (classroom_obj.exam_weight or 0):
                    incoming_changes.append("exam_weight")
                exam_weight_ = payload.exam_weight
            else:
                exam_weight_ = (classroom_obj.exam_weight or 0)
            # check the proportions adding up to 100   
            if homework_weight_ + quiz_weight_ + exam_weight_ != 100:
                return error_response(400, "Weightage fields should add up to 100")
            if payload.remarks is not None:
                if payload.remarks != (classroom_obj.remarks or ""):
                    incoming_changes.append("remarks")
                classroom_obj.remarks = payload.remarks
            # check pass score, not exceeding the limits - 40 and 70
            if payload.pass_score is not None:
                if payload.pass_score != (classroom_obj.pass_score or 0):
                    incoming_changes.append("pass_score")
                pass_score_ = payload.pass_score
            else:
                pass_score_ = (classroom_obj.pass_score or 0)
            if not 40 <= pass_score_ <= 70:
                return error_response(400, "Please ensure the passing score is between 40 and 70, limits included")
            if not incoming_changes:
                return success_response("No changes were made to the classroom weightages/remarks")
            classroom_obj.homework_weight = homework_weight_
            classroom_obj.quiz_weight = quiz_weight_
            classroom_obj.exam_weight = exam_weight_
            classroom_obj.pass_score = pass_score_
            classroom_obj.updated_by_user_id = logged_in_user_obj.id
            classroom_obj.updated_at = datetime.now()
            db.commit()
            return success_response(f"Updated the classroom details as an instructor")
        except Exception as e:
            db.rollback()
            return error_response(500, f"Server side error - PATCH /instructor-corner/classrooms/{classroom_id}", desc=str(e))


    def grade_students(
            self, classroom_id: int, payload: List[InstructorCornerStudentIn], 
            request: Request, db:Session=Depends(get_db)
        ):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = _validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = _validate_dataset_permission(
                MODULE_PX="TESTS",
                notfound_msg="You do not have permissions to grade students, you strictly need to be an instructor",
                logged_in_user_obj=logged_in_user_obj, db=db,
            )
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_update:
                return error_response(401, "You do not have the permission to view your allotted classrooms' information")
            classroom_obj = db.query(TblClassroom).filter(
                TblClassroom.status, 
                TblClassroom.id == classroom_id,
            ).first()
            if not classroom_obj:
                return error_response(404, "Classroom not found")
            if not classroom_obj.status:
                return error_response(404, "Classroom is not active, please reach out to an office staff member to activate")
            if classroom_obj.instructor_id != logged_in_user_obj.id:
                return error_response(403, "You are not allowed to grade students of a classroom that you are not an instructor for")
            # Update in the enrolments table
            student_ids = [student.student_id for student in payload]
            enrolment_objects =  db.query(TblEnrolment).filter(
                TblEnrolment.classroom_id == classroom_id,
                TblEnrolment.student_id.in_(student_ids),
                TblEnrolment.status
            ).all()
            if not enrolment_objects:
                return error_response(404, "Selected student(s) no longer exist in this classroom")
            enrolment_map = {obj.student_id: obj for obj in enrolment_objects}
            incoming_changes_master = []
            for student in payload:
                enrolment_obj = enrolment_map.get(student.student_id)
                if not enrolment_obj:
                    continue
                incoming_changes = []
                # supplied and existing values handling
                # homework score
                homework_score = (
                    student.homework_score 
                    if student.homework_score is not None
                    else (enrolment_obj.homework_score or 0)
                )
                if student.homework_score is not None:
                    if student.homework_score != (enrolment_obj.homework_score or 0):
                        incoming_changes.append([student.student_id, "homework_score"])
                    enrolment_obj.homework_score = student.homework_score
                # quiz score 
                quiz_score = (
                    student.quiz_score
                    if student.quiz_score is not None
                    else (enrolment_obj.quiz_score or 0)
                )
                if student.quiz_score is not None:
                    if student.quiz_score != (enrolment_obj.quiz_score or 0):
                        incoming_changes.append([student.student_id, "quiz_score"])
                    enrolment_obj.quiz_score = student.quiz_score
                # exam score
                exam_score = (
                    student.exam_score
                    if student.exam_score is not None
                    else (enrolment_obj.exam_score or 0)
                )
                if student.exam_score is not None:
                    if student.exam_score != (enrolment_obj.exam_score or 0):
                        incoming_changes.append([student.student_id, "exam_score"])
                    enrolment_obj.exam_score = student.exam_score
                # total weighted score
                total_score = (
                    homework_score * (classroom_obj.homework_weight or 0) / 100
                    + quiz_score * (classroom_obj.quiz_weight or 0) / 100
                    + exam_score * (classroom_obj.exam_weight or 0) / 100
                )
                enrolment_obj.passed = total_score >= classroom_obj.pass_score
                if total_score != (enrolment_obj.total_score or 0):
                    incoming_changes.append([student.student_id, "total_score"])
                    enrolment_obj.total_score = total_score
                # Remarks
                if student.remarks is not None:
                    if student.remarks != enrolment_obj.remarks:
                        incoming_changes.append("remarks")
                    enrolment_obj.remarks = student.remarks
                # verify if at least one value has changed
                if incoming_changes:
                    enrolment_obj.updated_at = datetime.now()
                    enrolment_obj.updated_by_user_id = logged_in_user_obj.id
                    incoming_changes_master.append(enrolment_obj.student_id)
            if incoming_changes_master:
                db.commit()
                return success_response("Grading/remarks updated")
            else:
                return success_response("No changes were made to the enrolments")
        except Exception as e:
            db.rollback()
            return error_response(500, f"Server side error - PATCH /instructor-corner/grade/{classroom_id}", desc=str(e))


instructor_corner_router = InstructorCornerController().router
