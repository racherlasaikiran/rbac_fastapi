from settings import env, PROFILE_PIC_DIR
from settings.database import get_db
from settings.responses import success_response, error_response
from sqlalchemy import select, asc, desc
from sqlalchemy.orm import Session, joinedload
from fastapi import APIRouter, Request, Depends
from ..utils.pagination import paginate
from api_data.models import LkpDatasetIndex, TblDatasetPermission
from ..models import TblUser, LkpUserRole
from ..schemas import (
    UserMgmtRecordCreateIn, UserMgmtRecordUpdateIn,
    UserMgmtSingleUserOut, UserMgmtListUserOut
)
from ..utils.security import decode_jwt, AUTH_SCHEME, hash_password, generate_api_key, generate_random_password
from ..utils.field_validations import is_email_valid, is_password_valid, is_phone_valid, to_timestring
from jose.exceptions import JWTError, ExpiredSignatureError
from datetime import datetime
from pathlib import Path
import psycopg


class UserMgmtAuthController:
    def __init__(self):
        self.router = APIRouter(tags=["User Management"])
        self.router.add_api_route("", self.create_user, methods=["POST"])
        self.router.add_api_route("/users/{user_id}", self.get_user, methods=["GET"])
        self.router.add_api_route("/users", self.get_user_list, methods=["GET"])
        self.router.add_api_route("/users/{user_id}", self.update_user, methods=["PATCH"])
        self.router.add_api_route("/users/{user_id}/reissue-password", self.reissue_password, methods=["PATCH"])
        self.router.add_api_route("/users/{user_id}/deactivate", self.deactivate_user, methods=["PATCH"])
        self.router.add_api_route("/users/{user_id}/reactivate", self.reactivate_user, methods=["PATCH"])
        
    

    def _validate_logged_in_user(self, authorization: str, db: Session):
        # Handling user data operations are allowed only for superadmin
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
            # LkpDatasetIndex
            return logged_in_user_obj, None
        except ExpiredSignatureError:
            return None, error_response(401, "Access token is expired, please login again")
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
            return None, error_response(404, "The target user no longer exists in the database, please check the correct user id")
        return target_user_obj, None


    async def create_user(self, payload: UserMgmtRecordCreateIn, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Mandatory fields
            unfilled_fields = []
            if not payload.name or not payload.name.strip(" "): unfilled_fields.append("Name")
            if not payload.email or not payload.email.strip(" "): unfilled_fields.append("Email")
            if not payload.password or not payload.password.strip(" "): unfilled_fields.append("Password")
            if not payload.role_id: unfilled_fields.append("Role")
            if unfilled_fields:
                return error_response(400, f"Please fill the missing fields - {','.join(unfilled_fields)}")
            # Validations for email, password and phone
            validators = [
                (payload.email, is_email_valid, "Please enter a valid email address"),
                (payload.password, is_password_valid, "Please ensure the password has atleast one of each - uppercase, lowercase and a digit, and is at least 8 characters long"),
                (payload.phone, is_phone_valid, "Please ensure phone number is numeric"),
            ]
            invalid_fields_errors = []
            for value, is_valid, message in validators:
                if value and not is_valid(value):
                    invalid_fields_errors.append(message)
            if invalid_fields_errors:
                invalid_fields_error_message = ('\n').join(invalid_fields_errors)
                return error_response(400, f"Invalid fields - {invalid_fields_error_message}")
            # Already existing email
            email_already_exists = db.query(TblUser).filter(TblUser.email == payload.email).first()
            if email_already_exists:
                _email_already_exists_msg = (
                    "An active account with this email already exists" 
                    if email_already_exists.status
                    else "An inactive account with this email already exists. Please contact admin for reactivating."
                )
                return error_response(409, _email_already_exists_msg) 
            # Add into user table
            api_credentials = generate_api_key()
            user = TblUser(
                name=payload.name,
                email=payload.email,
                password=hash_password(payload.password),
                role_id=payload.role_id,
                phone=payload.phone,
                reason_for_registering=(
                    payload.reason_for_registering 
                    or f"Registered by superadmin - {logged_in_user_obj.name}"
                ),
                access_key=api_credentials["access_key"],
                secret_hash=api_credentials["secret_hash"],
                is_approved=True,
                created_at=datetime.now(),
                created_by_user_id=logged_in_user_obj.id,
                status=True
            )
            db.add(user)
            db.commit()
            # Take the user_id and add permissions for allowed datasets by role_id
            allowed_dataset_ids = db.scalars(
                select(LkpDatasetIndex.id)
                .where(
                    LkpDatasetIndex.allowed_user_ids.any(user.role_id),
                    LkpDatasetIndex.status
                )
            ).all()
            if allowed_dataset_ids:
                user_px_objects = [
                    TblDatasetPermission(
                        user_id=user.id, dataset_id=dataset_id,
                        px_create=True, px_read=True, px_update=True, px_delete=True,
                        created_by_user_id=logged_in_user_obj.id,
                        created_at=datetime.now(),
                    ) for dataset_id in allowed_dataset_ids
                ]
                db.add_all(user_px_objects)
                db.commit()
            # add later: background function to send an email notification with the user key
            return success_response(
                "New user has been created", 
                api_credentials={
                    "access_key": api_credentials["access_key"],
                    "secret": api_credentials["secret"]
                }
            )
        except psycopg.errors.UniqueViolation:
            return error_response(409, "The existing email is already used by a registered user")
        except Exception as e:
            return error_response(500, "Server side error - POST /auth/user_mgmt", desc=str(e))


    async def get_user_list(self, request: Request, db: Session=Depends(get_db)):
        try:
            # all filters to be optional from the request.query_params
            VALID_APPROVAL_VALUES = ["approved", "rejected", "pending"]
            VALID_STATUS_VALUES = ["active", "inactive"]
            VALID_ROLE_IDS = db.scalars(select(LkpUserRole.id).where(LkpUserRole.status == True)).all()
            queryset =  db.query(TblUser).options(joinedload(TblUser.role))
            # Filter based on approval status (is_approved)
            approval = request.query_params.get("approval")
            if approval and str(approval).lower() not in VALID_APPROVAL_VALUES:
                return error_response(400, f"Please choose a valid option for approval - {', '.join(VALID_APPROVAL_VALUES)} or ignore")
            queryset = queryset.filter(
                TblUser.is_approved.is_(True) if approval == "approved"
                else  TblUser.is_approved.is_(False) if approval == "rejected"
                else TblUser.is_approved.is_(None) if approval == "pending"
                else True
            )
            # Filter by active status (status)
            status_ = request.query_params.get("status")
            if status_ and str(status_).lower() not in VALID_STATUS_VALUES:
                return error_response(400, f"Please choose a valid option for active status = {', '.join(VALID_STATUS_VALUES)} or ignore")
            queryset = queryset.filter(
                TblUser.status.is_(True) if status_ == "active"
                else TblUser.status.is_(False) if status_ == "inactive"
                else True
            )
            # Filter by role_id
            role_id_ = request.query_params.get("role_id")
            if role_id_:
                try:
                    role_id_ = int(role_id_)
                except ValueError:
                    return error_response(400, "Please ensure the role_id is an integer")
                if role_id_ not in VALID_ROLE_IDS:
                    return error_response(400, f"Please choose a valid option for role_id")
                queryset = queryset.filter(TblUser.role_id == role_id_)
            # if empty list
            if not queryset.count():
                return success_response("No matching results")
            # Optional pagination
            page = request.query_params.get("page")
            size = request.query_params.get("size")
            # prepare format
            transformer = lambda items: [
                UserMgmtListUserOut(
                    user_id=user.id,
                    name=user.name,
                    email=user.email,
                    role=user.role.role,
                    registered_by=user.created_by_user.name if user.created_by_user else None,
                    registered_on=to_timestring(user.created_at),
                ) for user in items
            ]
            if page is not None and size is not None:
                paginated_data = paginate(
                    queryset, int(page), int(size), 
                    route="auth/user_mgmt", 
                    transformer=transformer
                )
                return {"success": 1, **paginated_data}
            return {"success": 1, "data": transformer(queryset.order_by("created_at").all())}
        except Exception as e:
            return error_response(500, "Server side error - GET /auth/user_mgmt", desc=str(e))


    async def get_user(self, user_id: str, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            if not user_id:
                return error_response(400, "Please enter a vaild user id")
            target_user_obj, tu_error = self._validate_target_user(user_id, db=db)
            if tu_error:
                return tu_error
            # Check for existence of profile image    
            profile_image_file = "default.png"
            if logged_in_user_obj.hashed_profile_image_filename:
                profile_image_file_path = PROFILE_PIC_DIR / logged_in_user_obj.hashed_profile_image_filename
                if profile_image_file_path.exists():
                    profile_image_file = logged_in_user_obj.hashed_profile_image_filename
            profile_image_link = f"{env.get('API_BASE_URL')}/uploads/profile_images/{profile_image_file}"
            data = UserMgmtSingleUserOut(
                user_id=target_user_obj.id,
                name=target_user_obj.name,
                email=target_user_obj.email,
                role=target_user_obj.role.role,
                profile_image=profile_image_link,
                original_filename_profile_image=target_user_obj.original_profile_image_filename,
                registered_by=target_user_obj.created_by_user.name if target_user_obj.created_by_user else "Self registered",
                registered_on=to_timestring(logged_in_user_obj.recent_login)
            )
            return {"success": 1, "data": data.model_dump(by_alias=True)} 
        except Exception as e:
            return error_response(500, "Server side error - GET /auth/user_mgmt/{user_id}", desc=str(e))


    async def update_user(self, user_id: str, payload: UserMgmtRecordUpdateIn, request: Request, db: Session=Depends(get_db)):
        try:
            # do not change email - as it's the primary unique identifier apart from the primary key 
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            try:
                user_id = int(user_id)
            except ValueError:
                return error_response(400, "Please ensure the user id is a valid integer")
            if lu_error:
                return lu_error
            if not user_id:
                return error_response(400, "Please enter a vaild user id")
            # Target user validation
            target_user_obj, tu_error = self._validate_target_user(user_id, db=db)
            if tu_error:
                return tu_error
            # Mandatory fields
            unfilled_fields = []
            if not payload.name or not payload.name.strip(" "): unfilled_fields.append("Name")
            # Validations for phone and other fields as needed
            validators = [
                (payload.phone, is_phone_valid, "Please ensure phone number is numeric"),
            ]
            invalid_fields_errors = []
            for value, is_valid, message in validators:
                if value and not is_valid(value):
                    invalid_fields_errors.append(message)
            if invalid_fields_errors:
                invalid_fields_error_message = ('\n').join(invalid_fields_errors)
                return error_response(400, f"Invalid fields - {invalid_fields_error_message}")
            # target_user_obj.name = payload.name
            # target_user_obj.phone = payload.phone

            
            target_user_obj.updated_by_user_id = logged_in_user_obj.id
            target_user_obj.updated_at = datetime.now()
            
            db.commit()
            return success_response("User details have been updated")
        except Exception as e:
            return error_response(500, "Server side error - PATCH /auth/user_mgmt/{user_id}", desc=str(e))


    async def reissue_password(self, user_id: str, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            try:
                user_id = int(user_id)
            except ValueError:
                return error_response(400, "Please ensure the user id is a valid integer")
            if lu_error:
                return lu_error
            if not user_id:
                return error_response(400, "Please enter a vaild user id")
            # Target user validation
            target_user_obj, tu_error = self._validate_target_user(user_id, db=db)
            if tu_error:
                return tu_error
            new_password = "Abc@12345" or generate_random_password()
            target_user_obj.password = new_password
            target_user_obj.updated_by_user_id = logged_in_user_obj.id
            target_user_obj.updated_at = datetime.now()
            db.commit()
            return success_response(
                f"Password has been reset for user with email {target_user_obj.email}", 
                new_password=new_password
            )
        except Exception as e:
            return error_response(500, "Server side error - PATCH /auth/user_mgmt/{user_id}/reissue_password", desc=str(e))


    async def deactivate_user(self, user_id: str, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            try:
                user_id = int(user_id)
            except ValueError:
                return error_response(400, "Please ensure the user id is a valid integer")
            if lu_error:
                return lu_error
            if not user_id:
                return error_response(400, "Please enter a vaild user id")
            # Target user validation
            target_user_obj, tu_error = self._validate_target_user(user_id, db=db)
            if tu_error:
                return tu_error
            if not target_user_obj.status:
                return error_response(409, f"User has been deactivated already, no need to deactivate again")
            target_user_obj.deleted_by_user_id = logged_in_user_obj.id
            target_user_obj.deleted_at = datetime.now()
            target_user_obj.status = False
            db.commit()
            # Deactivate dataset permissions too if any
            db.query(TblDatasetPermission).filter(
                TblDatasetPermission.user_id == target_user_obj.id
            ).update(
                {
                    TblDatasetPermission.px_create: False,
                    TblDatasetPermission.px_read: False,
                    TblDatasetPermission.px_update: False,
                    TblDatasetPermission.px_delete: False,
                    TblDatasetPermission.px_remarks: "Disabled permissions on deactivation",
                    TblDatasetPermission.deleted_by_user_id: logged_in_user_obj.id,
                    TblDatasetPermission.deleted_at: datetime.now(),
                    TblDatasetPermission.status: False,
                },
                synchronize_session=False,
            )
            db.commit()
            return success_response(f"User with email {target_user_obj.email} has been deactivated, and permissions have been revoked")
        except Exception as e:
            return error_response(500, "Server side error - PATCH /auth/user_mgmt/{user_id}/deactivate", desc=str(e))
        

    async def reactivate_user(self, user_id: str, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            try:
                user_id = int(user_id)
            except ValueError:
                return error_response(400, "Please ensure the user id is a valid integer")
            if lu_error:
                return lu_error
            if not user_id:
                return error_response(400, "Please enter a vaild user id")
            # Target user validation
            target_user_obj, tu_error = self._validate_target_user(user_id, db=db)
            if tu_error:
                return tu_error
            if target_user_obj.status:
                return error_response(409, f"User is currently active, no need to reactivate")
            target_user_obj.updated_by_user_id = logged_in_user_obj.id
            target_user_obj.updated_at = datetime.now()
            target_user_obj.deleted_by_user_id = None
            target_user_obj.deleted_at = None
            target_user_obj.status = True
            db.commit()
            # Restore permissions if any
            db.query(TblDatasetPermission).filter(
                TblDatasetPermission.user_id == target_user_obj.id
            ).update(
                {
                    TblDatasetPermission.px_create: True,
                    TblDatasetPermission.px_read: True,
                    TblDatasetPermission.px_update: True,
                    TblDatasetPermission.px_delete: True,
                    TblDatasetPermission.px_remarks: "Restoring permissions upon reactivation",
                    TblDatasetPermission.updated_by_user_id: logged_in_user_obj.id,
                    TblDatasetPermission.updated_at: datetime.now(),
                    TblDatasetPermission.deleted_by_user_id: None,
                    TblDatasetPermission.deleted_at: None,
                    TblDatasetPermission.status: False,
                },
                synchronize_session=False,
            )
            db.commit()
            return success_response(f"User with email {target_user_obj.email} has been reactivated, and the permissions have been restored")
        except Exception as e:
            return error_response(500, "Server side error - PATCH /auth/user_mgmt/{user_id}/reactivate", desc=str(e))


user_mgmt_auth_router = UserMgmtAuthController().router
