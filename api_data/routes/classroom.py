from typing import List
from settings.database import get_db
from settings.responses import success_response, error_response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from fastapi import APIRouter, Request, Depends
from api_auth.utils.pagination import paginate
from api_auth.utils.field_validations import is_date_valid, datestr_to_date, is_time_valid, timestr_to_time
from api_data.models import LkpDatasetIndex, TblDatasetPermission, TblClassroom, LkpCourse
from api_data.schemas import ClassroomAddIn, ClassroomListOut, ClassroomDetailOut, ClassroomEditIn
from api_auth.utils.security import decode_jwt, AUTH_SCHEME
from api_auth.models import TblUser
from jose.exceptions import JWTError, ExpiredSignatureError
from datetime import datetime, date


MODULE_PX = "COURSES_SESSIONS"

# Restrictions
# A single course is repeated at most once a day, to accomodate flexibility for students -- check possibility
# An instructor is mandatory -- reg who teaches the course for the scheduled classroom
# Multiple instructors are possible for a course but for different classrooms


class ClassroomController:
    def __init__(self):
        self.router = APIRouter(tags=["Academic sessions"])
        self.router.add_api_route("/classrooms", self.create_classroom, methods=["POST"])
        self.router.add_api_route("/classrooms", self.get_all_classrooms, methods=["GET"])
        self.router.add_api_route("/classrooms/{classroom_id}", self.get_classroom, methods=["GET"])
        self.router.add_api_route("/classrooms/{classroom_id}", self.update_classroom, methods=["PATCH"])
        self.router.add_api_route("/classrooms/{classroom_id}", self.deactivate_classroom, methods=["DELETE"])
        self.router.add_api_route("/classrooms/{classroom_id}/reactivate", self.reactivate_classroom, methods=["PATCH"])


    def _validate_logged_in_user(self, authorization: str, db: Session):
        try:
            # Check access_token's validity
            if not authorization:
                return None, error_response(401, "Please ensure you are logged in and the Authorization (Bearer token) is passed")
            if not authorization.startswith(AUTH_SCHEME):
                return None, error_response(
                    401, 
                    "Please ensure you are sending a Bearer prefixed token in Authorization",
                    usage="Bearer <your access_token>"
                )
            _scheme, token = authorization.split(" ", 1)
            decoded_jwt = decode_jwt(token)
            # Check logged_in_user  - existence, status and having Superadmin role
            logged_in_user_obj = db.query(TblUser).filter(TblUser.id == decoded_jwt.get("user_id")).first()
            if not logged_in_user_obj:
                return None, error_response(404, "The requested user is not available, please login with a valid email id")
            if not logged_in_user_obj.status:
                return None, error_response(401, "Your account has been deactivated, please contact offline for reactivation")
            return logged_in_user_obj, None
        except ExpiredSignatureError:
            return None, error_response(401, "Access token is expired, please login again")
        except JWTError:
            return None, error_response(401, "Access token is invalid, please try logging in")
    

    def _validate_dataset_permission(self, logged_in_user_obj: TblUser, db: Session):
        dataset_index_obj =  db.query(LkpDatasetIndex) .filter(
            LkpDatasetIndex.dataset_code == MODULE_PX,
            LkpDatasetIndex.allowed_user_ids.any(logged_in_user_obj.role.id),
        ).first()
        if not dataset_index_obj:
            return None, error_response(401, "You do not have permissions to add an academic session entry")
        user_dataset_px_obj = db.query(TblDatasetPermission).filter(
            TblDatasetPermission.user_id == logged_in_user_obj.id
        ).first()
        if not user_dataset_px_obj:
            return None, error_response(401, "Your permission matrix doesn't exist, please contact superadmin")
        if not user_dataset_px_obj.status:
            return None, error_response(401, "Your permission matrix has been disabled, please contact superadmin")
        return user_dataset_px_obj, None


    def _prep_classroom_code(self, session_id: int, course_id: int, course_code: str, seq: int):
        # Auto genrated combo
        # format: AS001-C001-COURSECODE-SEQUENCE
        # details: AS-ACADEMIC SESSION, C-COURSE
        return f"AS{str(session_id).zfill(3)}-C{str(course_id).zfill(3)}-{course_code}-{seq}"


    async def create_classroom(self, payload: ClassroomAddIn, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = self._validate_dataset_permission(logged_in_user_obj=logged_in_user_obj, db=db)
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_create:
                return error_response(401, "You do not have the permission to create a classrooms")
            # Mandatory fields
            unfilled_fields = []
            if not payload.session_id: unfilled_fields.append("Session")
            if not payload.course_id: unfilled_fields.append("Course")
            if not payload.fee: unfilled_fields.append("Fee amount")
            if not payload.instructor_id: unfilled_fields.append("Instructor")
            if not payload.class_capacity: unfilled_fields.append("Class capacity")
            if not payload.start_time: unfilled_fields.append("Start time")
            if not payload.end_time: unfilled_fields.append("End time")
            if unfilled_fields:
                return error_response(400, f"Please enter the mandatory fields - {','.join(unfilled_fields)}")
            # Confirm instructor user role
            potential_instructor = db.query(TblUser).filter(TblUser.id == payload.instructor_id, TblUser.status).first()
            if not potential_instructor:
                return error_response(403, "You cannot assign this user as an instructor, ensure the user you choose is of instructor role")
            is_instructor = potential_instructor.role_id == 3
            if not is_instructor:
                return error_response(
                    401,
                    f"For choosing the instructor, make sure the role is assigned appropriately before alloting classroom"
                )
            # Check time formats
            if not is_time_valid(payload.start_time) or not is_time_valid(payload.end_time):
                return error_response(400, "Please ensure the start/end time of class sent in the payload is of the strict format HH:MM")
            # Class duration should not exceed 90 mins, and be in proper order
            incoming_start_time = datetime.strptime(payload.start_time, "%H:%M")
            incoming_end_time = datetime.strptime(payload.end_time, "%H:%M")
            if (incoming_start_time > incoming_end_time):
                return error_response(400, "Start time cannot be past end time")
            duration_mins = int((incoming_end_time - incoming_start_time).total_seconds() / 60)
            if duration_mins > 90:
                return error_response(400, "Class duration cannot exceed 90 minutes, please check the start and end times entered")
            # Ensure in a session, the course doesn't repeat more than twice, but at different timings not overlapping
            existing_classrooms = db.query(TblClassroom).filter(
                TblClassroom.status, 
                TblClassroom.course_id == payload.course_id,
                TblClassroom.session_id == payload.session_id
            )
            seq = 1
            if existing_classrooms.count() == 2:
                return error_response(409, "You cannot add this classroom for this course under this academic session, 2 of them are already scheduled")
            if existing_classrooms.count() == 1:
                seq = 2
                existing_ = existing_classrooms.first()
                if (
                    (incoming_start_time.time() == existing_.start_time) or
                    (existing_.start_time <= incoming_start_time.time() <= existing_.end_time)
                ):
                    return error_response(
                        409, f"Course overlaps with another classroom scheduled from {existing_.start_time.strftime('%#I:%M %p')} to {existing_.end_time.strftime('%#I:%M %p')}"
                    )
            # final object
            course_obj = db.query(LkpCourse).filter(LkpCourse.id == payload.course_id).first()
            classroom_obj = TblClassroom(
                classroom_code=self._prep_classroom_code(
                    session_id=payload.session_id,
                    course_id=payload.course_id,
                    course_code=course_obj.course_code,
                    seq=seq,
                ),
                session_id=payload.session_id,
                course_id=payload.course_id,
                fee=payload.fee,
                instructor_id=payload.instructor_id,
                class_capacity=payload.class_capacity,
                students_enrolled=0, # Increment later upon legitimate enrolment
                # Instructor can later decide the weightage for score
                start_time=payload.start_time,
                end_time=payload.end_time,
                remarks=payload.remarks,
                created_by_user_id=logged_in_user_obj.id,
                created_at=datetime.now(),
            )
            db.add(classroom_obj)
            db.commit()
            return success_response("New classroom record has been added")
        except Exception as e:
            return error_response(500, "Server side error - POST /data/classrooms", desc=str(e))


    async def get_all_classrooms(self, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            queryset = db.query(TblClassroom).filter(TblClassroom.status)
            # Optional filters instructor_id, course_id, academic_session_id
            instructor_id = int(v) if (v := request.query_params.get("instructor_id")) else None
            session_id = int(v) if (v := request.query_params.get("session_id")) else None
            course_id = int(v) if (v := request.query_params.get("course_id")) else None
            if instructor_id: queryset = queryset.filter(TblClassroom.instructor_id == instructor_id)
            if session_id: queryset = queryset.filter(TblClassroom.session_id == session_id)
            if course_id: queryset = queryset.filter(TblClassroom.course_id == course_id)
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
                    queryset, 
                    int(page), int(size), 
                    route="data/classrooms", 
                    transformer=transformer
                )
                return {"success": 1, **paginated_data}
            return {"success": 1, "data": transformer(queryset.order_by("created_at").all())}
        except Exception as e:
            return error_response(500, "Server side error - GET /data/classrooms", desc=str(e))


    async def get_classroom(self, classroom_id: int, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            classroom_obj = db.query(TblClassroom).filter(
                TblClassroom.status, TblClassroom.id == classroom_id
            ).first()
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
                course_start_date=datetime.strftime(classroom_obj.session.start_date, "%B %d, %Y"),
                course_end_date=datetime.strftime(classroom_obj.session.tentative_end_date, "%B %d, %Y"),
                class_start_time = classroom_obj.start_time.strftime("%I:%M %p"),
                class_end_time = classroom_obj.end_time.strftime("%I:%M %p"),
            )
            return {"success": 1, "data": data}
        except Exception as e:
            return error_response(500, f"Server side error - GET /data/classrooms/{classroom_id}", desc=str(e))


    async def update_classroom(self, classroom_id: int, payload: ClassroomEditIn, request: Request, db: Session=Depends(get_db)):
        # Office staff can update only timings, fee, class capacity
        # Instructor can update the weightage of homework, quiz, final exam (in another module under instructor)
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = self._validate_dataset_permission(logged_in_user_obj=logged_in_user_obj, db=db)
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_update:
                return error_response(401, "You do not have the permission to update a classroom")
            classroom_obj = db.query(TblClassroom).filter(TblClassroom.status, TblClassroom.id == classroom_id).first()
            changes_applied = []
            # instructor, capacity and remarks
            if payload.instructor_id:
                potential_instructor = db.query(TblUser).filter(TblUser.id == payload.instructor_id, TblUser.status).first()
                if not potential_instructor:
                    return error_response(403, "You cannot assign this user as an instructor, ensure the user you choose is of instructor role")
                is_instructor = potential_instructor.role_id == 3
                if not is_instructor:
                    return error_response(401, f"For choosing the instructor, make sure the role is assigned appropriately before alloting classroom")
                if classroom_obj.instructor_id != payload.instructor_id:
                    classroom_obj.instructor_id = payload.instructor_id
                    changes_applied.append("instructor_id")
            if payload.class_capacity is not None:
                if classroom_obj.class_capacity != payload.class_capacity:
                    classroom_obj.class_capacity = payload.class_capacity
                    changes_applied.append("class_capacity")
            if payload.remarks is not None:
                if classroom_obj.remarks != payload.remarks:
                    classroom_obj.remarks = payload.remarks
                    changes_applied.append("remarks")
            # class timings
            start_time = classroom_obj.start_time
            end_time = classroom_obj.end_time
            incoming_start_time = None
            incoming_end_time = None
            if payload.start_time:
                if not is_time_valid(payload.start_time):
                    return error_response(400, "Start time must be in HH:MM format")
                incoming_start_time = datetime.strptime(payload.start_time, "%H:%M").time()
            if payload.end_time:
                if not is_time_valid(payload.end_time):
                    return error_response(400, "End time must be in HH:MM format")
                incoming_end_time = datetime.strptime(payload.end_time, "%H:%M").time()
            effective_start_time = incoming_start_time if incoming_start_time is not None else start_time
            effective_end_time = incoming_end_time if incoming_end_time is not None else end_time

            if effective_start_time and effective_end_time:
                if effective_start_time >= effective_end_time:
                    return error_response(400, "Start time cannot be past or equal to end time")
                duration_mins = (
                    datetime.combine(date.today(), effective_end_time)
                    - datetime.combine(date.today(), effective_start_time)
                ).total_seconds() / 60
                if duration_mins > 90:
                    return error_response(400, "Class duration cannot exceed 90 minutes")
            if incoming_start_time is not None and incoming_start_time != start_time:
                classroom_obj.start_time = incoming_start_time
                changes_applied.append("start_time")
            if incoming_end_time is not None and incoming_end_time != end_time:
                classroom_obj.end_time = incoming_end_time
                changes_applied.append("end_time")
                        
            if changes_applied:
                classroom_obj.updated_at = datetime.now()
                classroom_obj.updated_by_user_id = logged_in_user_obj.id    
                db.commit()
                return success_response(f"Details for {classroom_obj.classroom_code} have been updated - {','.join(changes_applied)}")
            else:
                return success_response("No changes applied")
        except Exception as e:
            return error_response(500, f"Server side error - PATCH /data/classrooms/{classroom_id}", desc=str(e))


    async def deactivate_classroom(self, classroom_id: int, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = self._validate_dataset_permission(logged_in_user_obj=logged_in_user_obj, db=db)
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_delete:
                return error_response(401, "You do not have the permission to update a classroom")
            classroom_obj = db.query(TblClassroom).filter(TblClassroom.id == classroom_id).first()
            if not classroom_obj.status:
                return error_response(409, "This classroom has already been deactivated")
            classroom_obj.deleted_at = datetime.now()
            classroom_obj.deleted_by_user_id = logged_in_user_obj.id
            classroom_obj.status = False
            db.commit()
            return success_response(f"Classroom {classroom_obj.classroom_code} has been successfully deactivated")
        except Exception as e:
            return error_response(500, f"Server side error - DELETE /data/classrooms/{classroom_id}", desc=str(e))


    async def reactivate_classroom(self, classroom_id: int, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = self._validate_dataset_permission(logged_in_user_obj=logged_in_user_obj, db=db)
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_delete:
                return error_response(401, "You do not have the permission to reactivate a classroom")
            classroom_obj = db.query(TblClassroom).filter(TblClassroom.id == classroom_id).first()
            if classroom_obj.status:
                return error_response(409, "This classroom is already active, no need to reactivate")
            classroom_obj.deleted_at = None
            classroom_obj.deleted_by_user_id = None
            classroom_obj.updated_at = datetime.now()
            classroom_obj.updated_by_user_id = logged_in_user_obj.id
            classroom_obj.status = True
            db.commit()
            return success_response(f"Classroom {classroom_obj.classroom_code} has been successfully reactivated")
        except Exception as e:
            return error_response(500, f"Server side error - PATCH /data/classrooms/{classroom_id}/reactivate", desc=str(e))


classroom_router = ClassroomController().router
