from typing import List
from settings.database import get_db
from settings.responses import StandardDataResponse, success_response, error_response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from fastapi import APIRouter, Request, Depends
from api_auth.utils.pagination import paginate
from api_auth.utils.field_validations import is_date_valid, datestr_to_date
from api_data.models import LkpDatasetIndex, TblDatasetPermission, LkpCourse
from api_data.schemas import CourseIn, CourseListOut, CourseDetailOut
from api_auth.utils.security import decode_jwt, AUTH_SCHEME
from api_auth.models import TblUser
from jose.exceptions import JWTError, ExpiredSignatureError
from datetime import datetime
from pprint import pprint


MODULE_PX = "COURSES_SESSIONS"


class CourseController:
    def __init__(self):
        self.router = APIRouter(tags=["Courses"])
        self.router.add_api_route("/courses", self.create_course, methods=["POST"])
        self.router.add_api_route(
            "/courses", self.get_all_courses, methods=["GET"],
            response_model=StandardDataResponse[List[CourseListOut]],
        )
        self.router.add_api_route(
            "/courses/{course_id}", self.get_course, methods=["GET"],
            response_model=StandardDataResponse[CourseDetailOut],
        )
        self.router.add_api_route("/courses/{course_id}", self.update_course, methods=["PATCH"])


    def _validate_logged_in_user(self, authorization: str, db: Session=Depends(get_db)):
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
        
    
    def _validate_dataset_permission(self, logged_in_user_obj: TblUser, db: Session=Depends(get_db)):
        dataset_index_obj =  db.query(LkpDatasetIndex) .filter(
            LkpDatasetIndex.dataset_code == "COURSES_SESSIONS",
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


    def create_course(self, payload: CourseIn, request: Request, db: Session=Depends(get_db)):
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
                return error_response(401, "You do not have the permission to create a session record")
            # Mandatory fields
            unfilled_fields = []
            if not payload.course or not str(payload.course).strip(" "): unfilled_fields.append("Course name")
            if not payload.course_code or not not str(payload.course_code).strip(" "): unfilled_fields.append("Course code")
            # already existing field values
            name_already_exists = db.query(LkpCourse).filter(LkpCourse.course == payload.course, LkpCourse.status ).first()
            if name_already_exists:
                return error_response(409, "Course name already exists, please choose another")
            code_already_exists = db.query(LkpCourse).filter(LkpCourse.course_code == payload.course_code, LkpCourse.status).first()
            if code_already_exists:
                return error_response(409, "Course code already exists, please choose another")
            # Validating prerequisites if provided
            if payload.prerequisite_course_ids:
                if not isinstance(payload.prerequisite_course_ids, list):
                    return error_response(400, "Please choose a list of valid prerequisite course ids")
                else:
                    _valid_int_course_ids = all(x for x in payload.prerequisite_course_ids if isinstance(x, int))
                    if not _valid_int_course_ids:
                        return error_response(400, "Please ensure you are passing the integers")
                    _existing_course_ids = db.scalars(select(LkpCourse.id).where(LkpCourse.status)).all()
                    _present_int_course_ids = all(x in _existing_course_ids for x in payload.prerequisite_course_ids)
                    if not _present_int_course_ids:
                        return error_response(400, "Please ensure you are passing the valid prerequisite course ids")        
            # new row/object
            course_obj = LkpCourse(
                course=payload.course,
                course_code=payload.course_code,
                prerequisite_course_ids=payload.prerequisite_course_ids,
                created_by_user_id=logged_in_user_obj.id,
                created_at=datetime.now(),
            )
            db.add(course_obj)
            db.commit()
            return success_response("Course has been added to the index")
        except Exception as e:
            return error_response(500, "Server side error - POST /data/courses", desc=str(e))


    def get_all_courses(self, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = self._validate_dataset_permission(logged_in_user_obj=logged_in_user_obj, db=db)
            if px_error:
                return px_error
            data = db.query(LkpCourse).filter(LkpCourse.status).all()
            return {"success": 1, "data": data}
        except Exception as e:
            return error_response(500, "Server side error - GET /data/courses")


    def get_course(self, course_id: int, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Validate permission
            user_dataset_px_obj, px_error = self._validate_dataset_permission(logged_in_user_obj=logged_in_user_obj, db=db)
            if px_error:
                return px_error
            if not user_dataset_px_obj.px_read:
                return error_response(401, "You do not have the permission to view the course details")
            course_obj = db.query(LkpCourse).filter(LkpCourse.status, LkpCourse.id == course_id).first()
            prereq_courses = ((
                db.query(LkpCourse)
                .filter(LkpCourse.id.in_(course_obj.prerequisite_course_ids), LkpCourse.status)
                .all()
            ) if course_obj.prerequisite_course_ids else None)
            data = CourseDetailOut(
                course_id=course_obj.id,
                course_code=course_obj.course_code,
                course=course_obj.course,
                prerequisite_courses=(
                    [CourseListOut.model_validate(c) for c in prereq_courses]
                    if prereq_courses else None
                )
            )
            return {"success": 1, "data": data}
        except Exception as e:
            return error_response(500, f"Server side error - GET /data/courses/{course_id}")


    def update_course(self, course_id: int, payload: CourseIn, request: Request, db: Session=Depends(get_db)):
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
                return error_response(401, "You do not have the permission to update the course details")
            # Mandatory fields
            unfilled_fields = []
            if not payload.course or not str(payload.course).strip(" "): unfilled_fields.append("Course name")
            if not payload.course_code or not not str(payload.course_code).strip(" "): unfilled_fields.append("Course code")
            # already existing field values
            name_already_exists = db.query(LkpCourse).filter(LkpCourse.course == payload.course, LkpCourse.id != course_id, LkpCourse.status).first()
            if name_already_exists:
                return error_response(409, "Course name already exists with an exiting active course, please choose another")
            code_already_exists = db.query(LkpCourse).filter(LkpCourse.course_code == payload.course_code, LkpCourse.id != course_id, LkpCourse.status).first()
            if code_already_exists:
                return error_response(409, "Course code already exists with an exiting active course, please choose another")
            # Validating prerequisites if provided
            if payload.prerequisite_course_ids:
                if not isinstance(payload.prerequisite_course_ids, list):
                    return error_response(400, "Please choose a list of valid prerequisite course ids")
                else:
                    _valid_int_course_ids = all(x for x in payload.prerequisite_course_ids if isinstance(x, int))
                    if not _valid_int_course_ids:
                        return error_response(400, "Please ensure you are passing the integers")
                    _existing_course_ids = db.scalars(select(LkpCourse.id).where(LkpCourse.status)).all()
                    _present_int_course_ids = all(x in _existing_course_ids for x in payload.prerequisite_course_ids)
                    if not _present_int_course_ids:
                        return error_response(400, "Please ensure you are passing the valid prerequisite course ids")   
            course_obj = db.query(LkpCourse).filter(LkpCourse.status, LkpCourse.id == course_id).first()
            _payload = payload.model_dump(exclude_unset=True)
            if _payload:
                for field, value in _payload.items():
                    setattr(course_obj, field, value)
                course_obj.updated_by_user_id = logged_in_user_obj.id
                course_obj.updated_at = datetime.now()
                db.commit()
                return success_response("Course details have been updated")
            else:
                return error_response(400, "The payload is empty, no changes made")
        except Exception as e:
            return error_response(500, f"Server side error - PATCH /data/courses/{course_id}", desc=str(e))


course_router = CourseController().router
