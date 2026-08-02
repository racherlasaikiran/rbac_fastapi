from typing import List
from settings.database import get_db
from settings.responses import StandardDataResponse, success_response, error_response
from sqlalchemy.orm import Session, joinedload
from fastapi import APIRouter, Request, Depends
from api_auth.utils.pagination import paginate
from ..models import LkpDatasetIndex, TblDatasetPermission
from ..schemas import DatasetIndexOut, DatasetPermissionIn
from api_auth.utils.security import decode_jwt, AUTH_SCHEME
from api_auth.models import TblUser
from jose.exceptions import JWTError, ExpiredSignatureError
from datetime import datetime


class DatasetController:
    def __init__(self):
        self.router = APIRouter(tags=["Datasets and permissions"])
        self.router.add_api_route(
            "/lkp/dataset_index", self.get_dataset_index, methods=["GET"],
            response_model=StandardDataResponse[List[DatasetIndexOut]]
        )
        self.router.add_api_route("/dataset_permissions/{user_id}", self.update_permissions, methods=["PATCH"])

    
    def _validate_logged_in_user(self, authorization: str, db: Session):
        # Review/update operations are allowed only for superadmin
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
                return None, error_response(401, "Your account has been deactivated, please contact admin for reactivation")
            return logged_in_user_obj, None
        except ExpiredSignatureError:
            return None, error_response(401, "Access token is expired, please hit refresh_token", token_expired=True)
        except JWTError:
            return None, error_response(401, "Access token is invalid, please try logging in")


    def _validate_target_user(self, user_id: str, db: Session):
        try:
            user_id = int(user_id)
        except ValueError:
            return None, error_response(400, "Please ensure the user_id is an integer")
        if user_id < 1:
            return None, error_response(400, "Please ensure the user_id is a positive integer")
        target_user_obj = db.query(TblUser).filter(TblUser.id == user_id).first()
        if not target_user_obj:
            return error_response(404, "The target user no longer exists in the database, please check the correct user id")
        if not target_user_obj.status:
            return error_response(
                403, "The user has been deactivated. Please contact admin or consider for reactivation",
                desc="If you are a superadmin, please reactivate from the user management page"
            )
        return target_user_obj, None
    

    def get_dataset_index(self, request: Request, db: Session=Depends(get_db)):
        try:
            # Permit only super admin or office staff to view
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            if logged_in_user_obj.role_id not in [1, 2]:
                return error_response(
                    401, "You do not have permission to view the dataset list", 
                    desc="Your role should be one of these - Superadmin, Office staff"
                )
            data = db.query(LkpDatasetIndex).filter(LkpDatasetIndex.status)
            return {"success": 1, "data": data}
        except Exception as e:
            return error_response(500, "Server side error - POST /data/lkp/dataset_index", desc=str(e))


    def update_permissions(self, user_id: str, payload: DatasetPermissionIn, request: Request, db: Session=Depends(get_db)):
        try:
            # Permit only super admin or office staff to view
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            if logged_in_user_obj.role_id not in [1, 2]:
                return error_response(
                    401, "You do not have permission to handle permissions for users", 
                    desc="Your role should be one of these - Superadmin, Office staff"
                )
             # Target user validation
            target_user_obj, tu_error = self._validate_target_user(user_id, db=db)
            if tu_error:
                return tu_error
            user_permission_obj = (
                db.query(TblDatasetPermission)
                .filter(
                    TblDatasetPermission.user_id == target_user_obj.id,
                    TblDatasetPermission.dataset_id == payload.dataset_id,
                )
                .first()
            )
            # Valid dataset for the user?
            allowed_permission = (
                db.query(LkpDatasetIndex)
                .filter(
                    LkpDatasetIndex.id == payload.dataset_id,
                    LkpDatasetIndex.allowed_user_ids.any(target_user_obj.role_id),
                )
                .first()
            )
            print(bool(allowed_permission))
            if not allowed_permission:
                return error_response(401, f"For this user you cannot update permissions for this particular dataset")
            if not user_permission_obj:
                new_permission_obj = TblDatasetPermission(
                    user_id=target_user_obj.id,
                    dataset_id=payload.dataset_id,
                    px_create=payload.px_create,
                    px_read=payload.px_read,
                    px_update=payload.px_update,
                    px_delete=payload.px_delete,
                    px_remarks="Initialized object/row",
                    created_at=datetime.now(),
                    created_by_user_id=logged_in_user_obj.id
                )
                db.add(new_permission_obj)
            else:
                user_permission_obj.px_create = payload.px_create
                user_permission_obj.px_read = payload.px_read
                user_permission_obj.px_update = payload.px_update
                user_permission_obj.px_delete = payload.px_delete
                user_permission_obj.px_remarks = "Updated object/row"
                user_permission_obj.updated_at = datetime.now()
                user_permission_obj.updated_by_user_id = logged_in_user_obj.id
            db.commit()
            return success_response(f"Permissions for user {target_user_obj.email} has been updated successfully")
        except Exception as e:
            return error_response(500, "Server side error - POST /data/dataset_permissions", desc=str(e))



dataset_router = DatasetController().router
