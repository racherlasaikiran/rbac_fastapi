from settings import env, PROFILE_PIC_DIR
from settings.database import get_db
from settings.responses import StandardDataResponse, success_response, error_response
from sqlalchemy.orm import Session
from fastapi import APIRouter, Request, Depends
from ..models import TblUser
from ..utils.security import (
    decode_jwt, AUTH_SCHEME, verify_password, hash_password,
    generate_api_key,
)
from ..utils.field_validations import is_password_valid, to_timestring
from jose.exceptions import JWTError, ExpiredSignatureError
from ..schemas import ProfileOut, ProfileUpdateDetailsIn, ProfileResetPasswordIn
from datetime import datetime
from pathlib import Path
import uuid
import shutil


PROFILE_PIC_MAX_SIZE = 512 * 1024 
PROFILE_PIC_ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

class AuthProfileController:
    def __init__(self):
        self.router = APIRouter(tags=["Profile Management"])
        self.router.add_api_route("", self.view_profile, methods=["GET"])
        self.router.add_api_route("/details", self.update_profile_details, methods=["PATCH"])
        self.router.add_api_route("/picture", self.update_profile_picture, methods=["PATCH"])
        self.router.add_api_route("/reset-password", self.reset_password, methods=["PATCH"])
        self.router.add_api_route("/rotate-api-token", self.rotate_api_token, methods=["PATCH"])
        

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
            # Check logged_in_user  - existence, status
            logged_in_user_obj = db.query(TblUser).filter(TblUser.id == decoded_jwt.get("user_id")).first()
            if not logged_in_user_obj:
                return None, error_response(404, "The requested user is not available, please login with a valid email id")
            if not logged_in_user_obj.status:
                return None, error_response(401, "Your account has been deactivated, please contact admin for reactivation")
            return logged_in_user_obj, None
        except ExpiredSignatureError:
            return None, error_response(401, "Access token is expired, please login again")
        except JWTError:
            return None, error_response(401, "Access token is invalid, please try logging in")


    async def view_profile(self, request:Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Check for existence of profile image    
            profile_image_file = "default.png"
            if logged_in_user_obj.hashed_profile_image_filename:
                profile_image_file_path = PROFILE_PIC_DIR / logged_in_user_obj.hashed_profile_image_filename
                if profile_image_file_path.exists():
                    profile_image_file = logged_in_user_obj.hashed_profile_image_filename
            profile_image_link = f"{env.get('API_BASE_URL')}/uploads/profile_images/{profile_image_file}"
            data = ProfileOut(
                user_id=logged_in_user_obj.id,
                name=logged_in_user_obj.name,
                email=logged_in_user_obj.email,
                role=logged_in_user_obj.role.role,
                access_key=logged_in_user_obj.access_key,
                profile_image=profile_image_link,
                original_filename_profile_image=logged_in_user_obj.original_profile_image_filename,
                recent_login=to_timestring(logged_in_user_obj.recent_login),
                previous_login=to_timestring(logged_in_user_obj.previous_login),
            )
            return {"success": 1, "data": data.model_dump(by_alias=True)}
        except Exception as e:
            return error_response(500, "Server side error - GET /auth/profile", desc=str(e))

    
    async def update_profile_details(self, payload: ProfileUpdateDetailsIn, request: Request, db:Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            # Check for mandatory/unfilled fields
            name = payload.name if payload.name.strip(" ") else None
            unfilled_fields = []
            if not name: unfilled_fields.append("Name")
            if unfilled_fields:
                return error_response(401, f"Please enter the missing fields that cannot be left empty - {', '.join(unfilled_fields)}")
            logged_in_user_obj.name = name
            logged_in_user_obj.phone = payload.phone.strip(" ") or None
            logged_in_user_obj.reason_for_registering = payload.reason_for_registering.strip(" ") or None
            logged_in_user_obj.updated_at = datetime.now()
            db.commit()
            return success_response("Your profile details have been updated")
        except Exception as e:
            return error_response(500, "Server side error - PATCH /auth/profile/details", desc=str(e))
    

    async def update_profile_picture(self, request: Request, db: Session=Depends(get_db)):
        try:
            request_body = await request.form()
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            attachment = request_body.get("attachment")
            # Check file extension and size
            file_ext = Path(attachment.filename).suffix.lower()
            if file_ext not in PROFILE_PIC_ALLOWED_EXTENSIONS:
                return error_response(400, "Only JPG, JPEG, PNG and WEBP files are allowed for profile picture")
            attachment.file.seek(0, 2)
            file_size = attachment.file.tell()
            attachment.file.seek(0)
            if file_size > PROFILE_PIC_MAX_SIZE:
                return error_response(413, "Please ensure the picture size doesn't exceed 512 KB")
            hashed_file_name = f"{logged_in_user_obj.id}-{datetime.now().timestamp()}-{uuid.uuid4()}{file_ext}"
            # Check existing file , if present delete it before saving new
            existing_file = logged_in_user_obj.hashed_profile_image_filename
            if existing_file:
                existing_file_path = Path(PROFILE_PIC_DIR / existing_file)
                if existing_file_path.exists():
                    existing_file_path.unlink()
            destination  = PROFILE_PIC_DIR / hashed_file_name
            # Save the new file and update the user object row
            with open(destination, "wb") as new_file:
                shutil.copyfileobj(attachment.file, new_file)
            logged_in_user_obj.original_profile_image_filename = attachment.filename
            logged_in_user_obj.hashed_profile_image_filename = hashed_file_name
            logged_in_user_obj.updated_at = datetime.now()
            logged_in_user_obj.updated_by_user_id = logged_in_user_obj.id
            db.commit()
            return success_response("Your profile picture has been successfully updated")
        except Exception as e:
            return error_response(500, "Server side error - PATCH /auth/profile/picture", desc=str(e))


    async def reset_password(self, payload: ProfileResetPasswordIn, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            current_password = payload.current_password if payload.current_password.strip(" ") else None
            new_password = payload.new_password if payload.new_password.strip(" ") else None
            unfilled_fields = []
            if not current_password: unfilled_fields.append("Current password")
            if not new_password: unfilled_fields.append("New password")
            if unfilled_fields:
                return error_response(400, f"Please enter the mandatory fields - {', '.join(unfilled_fields)}")
            if not verify_password(current_password, logged_in_user_obj.password):
                return error_response(400, "Current password is incorrect")
            if not is_password_valid(new_password):
                return error_response(400, "Please ensure the password has atleast one of each - uppercase, lowercase and a digit, and is at least 8 characters long")
            logged_in_user_obj.password = hash_password(new_password)
            logged_in_user_obj.updated_at = datetime.now()
            logged_in_user_obj.updated_by_user_id = logged_in_user_obj.id
            db.commit()
            return success_response("Your password has been reset successfully")
        except Exception as e:
            return error_response(500, "Server side error - PATCH /auth/profile/reset_password", desc=str(e))
    

    async def rotate_api_token(self, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            credentials = generate_api_key()
            logged_in_user_obj.access_key = credentials["access_key"]
            logged_in_user_obj.secret_hash = credentials["secret_hash"]
            logged_in_user_obj.updated_at = datetime.now()
            logged_in_user_obj.updated_by_user_id = logged_in_user_obj.id
            db.commit()
            return success_response(
                "Your API key has been successfully reset, please copy this secret",
                api_credentials = {
                    "key": credentials["access_key"],
                    "secret": credentials["secret"]
                }
            )
        except Exception as e:
            return error_response(500, "Server side error - PATCH /auth/profile/rotate_api_token", desc=str(e))
        

    
    

profile_auth_router = AuthProfileController().router
