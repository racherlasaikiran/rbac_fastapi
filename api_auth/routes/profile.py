from settings.database import get_db
from settings.responses import StandardDataResponse, success_response, error_response
from sqlalchemy.orm import Session, joinedload
from fastapi import APIRouter, Request, Depends
from fastapi.responses import JSONResponse
from ..models import LkpUserRole, TblUser
from ..utils.security import decode_jwt
from jose.exceptions import JWTError, ExpiredSignatureError
from ..schemas import ProfileOut
from datetime import datetime


class AuthProfileController:
    def __init__(self):
        self.router = APIRouter(tags=["Profile Management"])
        self.router.add_api_route("", self.view_profile, methods=["GET"])
        self.router.add_api_route("", self.update_profile, methods=["PATCH"])

    
    async def view_profile(self, request:Request, db:Session=Depends(get_db)):
        try:
            decoded_jwt = decode_jwt(token=request.headers.get("authorization"))
            # Check logged_in_user  - existence, status and is_admin
            logged_in_user_obj = db.query(TblUser).filter(TblUser.id == decoded_jwt.get("user_id")).first()
            if not logged_in_user_obj:
                return error_response(404, "Invalid user id, please login with a valid email and retry")
            if not logged_in_user_obj.status:
                return error_response(401, "Your account has been deactivated, please reach out to admin for reactivation")
            user_obj = db.query(TblUser).filter(TblUser.id == decoded_jwt.get("user_id")).first()
            data = ProfileOut(
                user_id=user_obj.id,
                name=user_obj.name,
                email=user_obj.email,
                role=user_obj.role.role,
                access_key=user_obj.access_key,
                recent_login=(
                    user_obj.recent_login.strftime("%b %d, %Y %I:%M %p")
                    if user_obj.recent_login
                    else None
                ),
                previous_login=(
                    user_obj.previous_login.strftime("%b %d, %Y %I:%M %p")
                    if user_obj.previous_login
                    else None
                ),
            )
            return {"success": 1, "data": data.model_dump(by_alias=True)}
        except ExpiredSignatureError:
            return error_response(401, "Access token is expired, please login again")
        except Exception as e:
            return error_response(500, "Server side error - GET /auth/profile")

    
    
    async def update_profile(self, request: Request):
        pass

    
    async def rotate_api_token(self, request: Request):
        pass
    

    async def deactivate_profile(self, request: Request):
        pass


profile_auth_router = AuthProfileController().router
