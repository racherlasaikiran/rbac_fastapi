from typing import List
from settings.database import get_db
from settings.responses import StandardDataResponse, success_response, error_response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from fastapi import APIRouter, Request, Depends
from api_auth.utils.pagination import paginate
from api_auth.utils.field_validations import is_date_valid, datestr_to_date
from api_data.models import LkpDatasetIndex, LkpAcademicSession, TblDatasetPermission
from api_data.schemas import AcademicSessionIn, AcademicSessionListOut, AcademicSessionDetailOut
from api_auth.utils.security import decode_jwt, AUTH_SCHEME
from api_auth.models import TblUser
from jose.exceptions import JWTError, ExpiredSignatureError
from datetime import datetime


MODULE_PX = "COURSES_SESSIONS"

class AcademicSessionController:
    def __init__(self):
        self.router = APIRouter(tags=["Academic sessions"])
        self.router.add_api_route("/academic-sessions", self.create_session, methods=["POST"])
        self.router.add_api_route(
            "/academic-sessions", self.get_all_sessions, methods=["GET"],
            response_model=StandardDataResponse[List[AcademicSessionListOut]],
        )
        self.router.add_api_route("/academic-sessions/{academic_session_id}", self.get_session, methods=["GET"])
        self.router.add_api_route("/academic-sessions/{academic_session_id}", self.update_session, methods=["PATCH"])
    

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


    def create_session(self, payload: AcademicSessionIn, request: Request, db: Session=Depends(get_db)):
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
            if not payload.session or not str(payload.session).strip(" "): unfilled_fields.append("Session name")
            if not payload.start_date or not str(payload.start_date).strip(" "): unfilled_fields.append("Start date")
            if not payload.tentative_end_date or not str(payload.tentative_end_date).strip(" "): unfilled_fields.append("Tentative end date")
            if unfilled_fields:
                return error_response(400, f"Please enter the mandatory fields - {','.join(unfilled_fields)}")
            # Validate entered fields
            # 1 - By name
            name_already_exists = db.query(LkpAcademicSession).filter(
                LkpAcademicSession.session == payload.session,
                LkpAcademicSession.status,
            ).first()
            if name_already_exists:
                return error_response(409, "A record with this session name already exists")
            existing_start_dates = db.scalars(
                select(LkpAcademicSession.start_date)
                .where(LkpAcademicSession.status)
            ).all()
            if datestr_to_date(payload.start_date) in existing_start_dates:
                return error_response(409, "A session is already confirmed with this start date, please choose another")
            # 2 - By date formats
            if (
                not is_date_valid(payload.start_date)
                or not is_date_valid(payload.tentative_end_date)
            ):
                return error_response(400, "Please ensure the date sent in the payload is of the strict format YYYY-MM-DD")
            if datestr_to_date(payload.tentative_end_date) <= datestr_to_date(payload.start_date):
                return error_response(400, "Please ensure the tentative end date is past the start date")
            # Validate dates
            new_session = LkpAcademicSession(
                session=payload.session,
                start_date=payload.start_date,
                tentative_end_date=payload.tentative_end_date,
                remarks=payload.remarks,
                created_by_user_id=logged_in_user_obj.id,
                created_at=datetime.now(),
            )
            db.add(new_session)
            db.commit()
            return success_response(f"New academic session {payload.session} has been added")
        except Exception as e:
            return error_response(500, "Server side error - POST /data/academic-sessions", desc=str(e))
    

    def get_all_sessions(self, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            data = db.query(LkpAcademicSession).filter(LkpAcademicSession.status).all()
            return {"success": 1, "data": data}
        except Exception as e:
            return error_response(500, "Server side error - GET /data/academic-sessions", desc=str(e))


    def get_session(self, academic_session_id: int, request: Request, db: Session=Depends(get_db)):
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
                return error_response(401, "You do not have the permission to view the details of an academic session")
            # single object in detail
            academic_session_obj = db.query(LkpAcademicSession).filter(
                LkpAcademicSession.id == academic_session_id,
                LkpAcademicSession.status
            ).first()
            data = AcademicSessionDetailOut(
                academic_session_id=academic_session_obj.id,
                session=academic_session_obj.session,
                start_date=academic_session_obj.start_date,
                tentative_end_date=academic_session_obj.tentative_end_date,
                actual_end_date=academic_session_obj.actual_end_date,
                remarks=academic_session_obj.remarks,
                created_by_user_id=(
                    academic_session_obj.created_by_user.id 
                    if academic_session_obj.created_by_user else None
                ),
                created_by_user=(
                    academic_session_obj.created_by_user.name
                    if academic_session_obj.created_by_user else None
                ),
                created_at=(
                    academic_session_obj.created_at
                    if academic_session_obj.created_at else None
                ),
            )
            return {"success": 1, "data": data}
        except Exception as e:
            return error_response(500, f"Server side error - GET /data/academic-sessions/{academic_session_id}", desc=str(e))
        

    def update_session(self, payload: AcademicSessionIn, academic_session_id: int, request: Request, db: Session=Depends(get_db)):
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
                return error_response(401, "You do not have the permission to create a session record")
            if not user_dataset_px_obj.created_by_user_id == logged_in_user_obj.id:
                return error_response(401, "You are not allowed to edit the session records created by others")


            # Mandatory fields
            unfilled_fields = []
            if not payload.session or not str(payload.session).strip(" "): unfilled_fields.append("Session name")
            if not payload.start_date or not str(payload.start_date).strip(" "): unfilled_fields.append("Start date")
            if not payload.tentative_end_date or not str(payload.tentative_end_date).strip(" "): unfilled_fields.append("Tentative end date")
            # Validate entered fields
            # 1 - By name
            name_already_exists = db.query(LkpAcademicSession).filter(
                LkpAcademicSession.session == payload.session,
                LkpAcademicSession.status,
            ).first()
            if name_already_exists:
                return error_response(409, "A record with this session name already exists")
            existing_start_dates = db.scalars(
                select(LkpAcademicSession.start_date)
                .where(LkpAcademicSession.status)
            ).all()
            if datestr_to_date(payload.start_date) in existing_start_dates:
                return error_response(409, "A session is already confirmed with this start date, please choose another")
            # 2 - By date formats
            if (
                not (payload.start_date and is_date_valid(payload.start_date))
                or not is_date_valid(payload.tentative_end_date)
                or not is_date_valid(payload.actual_end_date)
            ):
                return error_response(400, "Please ensure the date sent in the payload is of the strict format YYYY-MM-DD")
            if datestr_to_date(payload.tentative_end_date) <= datestr_to_date(payload.start_date):
                return error_response(400, "Please ensure the tentative end date is past the start date")
            # Update all possible fields
            existing_session_obj = db.query(LkpAcademicSession).filter(LkpAcademicSession.id == academic_session_id).first()
            existing_session_obj.session = payload.session
            existing_session_obj.start_date = payload.start_date
            existing_session_obj.tentative_end_date = payload.tentative_end_date
            existing_session_obj.actual_end_date = payload.actual_end_date
            existing_session_obj.remarks = payload.remarks
            existing_session_obj.updated_by_user_id = logged_in_user_obj.id
            existing_session_obj.updated_at = datetime.now()
            db.commit()
            return success_response(f"Updated the academic session details for {existing_session_obj.session}")
        except Exception as e:
            return error_response(500, "Server side error - PATCH /data/academic-sessions", desc=str(e))



academic_session_router = AcademicSessionController().router
