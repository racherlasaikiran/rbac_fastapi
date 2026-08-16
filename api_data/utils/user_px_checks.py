from sqlalchemy.orm import Session
from settings.responses import success_response, error_response
from api_auth.utils.security import decode_jwt, AUTH_SCHEME
from api_auth.models import TblUser
from ..models import LkpDatasetIndex, TblDatasetPermission
from jose.exceptions import JWTError, ExpiredSignatureError


def _validate_logged_in_user(authorization: str, db: Session):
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
        return None, error_response(401, "Access token is expired, please refresh your token using /auth/refresh")
    except JWTError:
        return None, error_response(401, "Access token is invalid, please try logging in")


def _validate_dataset_permission(MODULE_PX: str, notfound_msg: str, logged_in_user_obj: TblUser,  db: Session):
    dataset_index_obj =  db.query(LkpDatasetIndex) .filter(
        LkpDatasetIndex.dataset_code == MODULE_PX,
        LkpDatasetIndex.allowed_user_ids.any(logged_in_user_obj.role.id),
    ).first()
    if not dataset_index_obj:
        return None, error_response(401, notfound_msg)
    user_dataset_px_obj = db.query(TblDatasetPermission).filter(
        TblDatasetPermission.user_id == logged_in_user_obj.id
    ).first()
    if not user_dataset_px_obj:
        return None, error_response(401, "Your permission matrix doesn't exist, please contact superadmin")
    if not user_dataset_px_obj.status:
        return None, error_response(401, "Your permission matrix has been disabled, please contact superadmin")
    return user_dataset_px_obj, None

