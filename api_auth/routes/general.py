from typing import List
from settings.database import get_db
from settings.responses import StandardDataResponse, success_response, error_response
from sqlalchemy.orm import Session, joinedload
from fastapi import APIRouter, Request, Depends
from ..utils.pagination import paginate
from ..models import LkpUserRole, TblUser
from ..schemas import (
    LkpUserRoleOut, 
    RegisterIn, LoginIn, 
    RegistrationReviewOut, RegistrationReviewIn,
)
from ..utils.security import (
    hash_password, verify_password, 
    generate_access_jwt, generate_refresh_jwt, decode_jwt, 
    generate_api_key, AUTH_SCHEME,
)
from ..utils.field_validations import is_email_valid, is_password_valid, is_phone_valid
from jose.exceptions import JWTError, ExpiredSignatureError
from fastapi import BackgroundTasks
from datetime import datetime



# NOTE: Permissions for TblDatasetIndex handled in the background
# --------------------------------------------------------------------
# Valid API key user - Stats (regardless of roles or login)

class GeneralAuthController:
    def __init__(self):
        self.router = APIRouter(tags=["General Authentication"])
        self.router.add_api_route(
            "/lkp/user_role", self.get_user_roles, methods=["GET"], 
            response_model=StandardDataResponse[List[LkpUserRoleOut]]
        )
        self.router.add_api_route("/register", self.register, methods=["POST"])
        self.router.add_api_route("/login", self.login, methods=["POST"])
        self.router.add_api_route("/register/open-requests", self.get_open_registrations, methods=["GET"])
        self.router.add_api_route("/register/review", self.registration_review, methods=["PATCH"])
        self.router.add_api_route("/logout", self.logout, methods=["POST"])
        self.router.add_api_route("/refresh", self.refresh_jwt, methods=["POST"])
        self.router.add_api_route("/reset-password-link", self.send_password_reset_link, methods=["POST"])
        self.router.add_api_route("/reset-password", self.reset_password, methods=["POST"])
        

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
            return error_response(400, "Please ensure the user_id is an integer")
        if user_id < 1:
            return None, error_response(400, "Please ensure the user_id is a positive integer")
        target_user_obj = db.query(TblUser).filter(TblUser.id == user_id).first()
        if not target_user_obj:
            return None, error_response(404, "The target user no longer exists in the database, please check the correct user id")
        if not target_user_obj.status:
            return None, error_response(403, "The user has been deactivated. Please contact admin or consider for reactivation")
        return target_user_obj, None


    async def get_user_roles(self, db:Session=Depends(get_db)):
        # When logged in then do not send superadmin role, keep superadmin registration off the api
        data = db.query(LkpUserRole).filter(LkpUserRole.status)
        return {"success": 1, "data": data}


    async def register(self, payload:RegisterIn, db: Session=Depends(get_db)):
        try:
            # Mandatory fields
            unfilled_fields = []
            if not payload.name or not payload.name.strip(): unfilled_fields.append("Name")
            if not payload.email or not payload.email.strip(): unfilled_fields.append("Email address")
            if not payload.password or not payload.password.strip(): unfilled_fields.append("Password")
            if not payload.role_id: unfilled_fields.append("Role")
            if unfilled_fields:
                return error_response(status_code=400, message=f"Please fill these fields - {','.join(unfilled_fields)}")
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
            # All checks passed then create user:
            user = TblUser(
                name=payload.name,
                email=payload.email,
                password=hash_password(payload.password),
                role_id=payload.role_id,
                phone=payload.phone,
                reason_for_registering=(
                    payload.reason_for_registering
                    if payload.role_id != 1
                    else (payload.reason_for_registering or "Auto approved for superadmin registration")
                ),
            )
            if payload.role_id == 1:
                api_credentials = generate_api_key()
                user.access_key = api_credentials["access_key"]
                user.secret_hash = api_credentials["secret_hash"]
                user.is_approved = True
                user.reviewed_at = datetime.now()
                user.review_remarks = "Auto approved registration request as superadmin"
                db.add(user)
                db.commit()
                user.reviewed_by_user_id = user.id
                db.commit()
                # threadpoolexecutor - background: mail notification push here
                return success_response(
                    f"You have been registered as a superadmin. Please copy these API credentials as they will be lost on page refresh.",
                    api_credentials={
                        "key": api_credentials["access_key"],
                        "secret": api_credentials["secret"]
                    }
                )
            else:    
                db.add(user)
                db.commit()
                role_ = str(db.query(LkpUserRole).filter(LkpUserRole.id == payload.role_id).first().role).lower()
                return success_response (f"You have been registered with the role: {role_}, your approval for accessing this portal is pending")
        except Exception as e:
            return error_response(500, "Server side error - POST /auth/register", desc=str(e))


    async def login(self, payload:LoginIn, db:Session = Depends(get_db)):
        try:
            # Mandatory fields
            unfilled_fields = []
            if not payload.email or not payload.email.strip(): unfilled_fields.append("Email address")
            if not payload.password or not payload.password.strip() : unfilled_fields.append("Password")
            # Check if user exists:
            user_obj = db.query(TblUser).filter(TblUser.email == payload.email).first()
            if not user_obj:
                return error_response(404, "No account is registered with this email")
            if user_obj.is_approved is None:
                return error_response(401, "Your registration request is not yet approved, please contact admin")
            if not user_obj.is_approved:
                return error_response(401, "Your registration request was rejected, please contact admin for any clarifications")
            # Check if user is active, then verify password
            if user_obj.status:
                password_matches = verify_password(payload.password, user_obj.password)
                if not password_matches:
                    return error_response(400, "Incorrect password, please try again")
                access_token = generate_access_jwt(user_obj)
                refresh_token = generate_refresh_jwt(user_obj)
                user_obj.previous_login = user_obj.recent_login
                user_obj.recent_login = datetime.now()
                user_obj.refresh_token = refresh_token
                db.commit()
                return success_response("Login successful", access_token=access_token, refresh_token=refresh_token)
            else:
                return error_response(401, "Your account has been deactivated, please contact admin for reactivation")
        except Exception as e:
            return error_response(500, "Server side error - POST /auth/login", desc=str(e))
    

    async def logout(self, request: Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            logged_in_user_obj.refresh_token = None
            logged_in_user_obj.previous_login = logged_in_user_obj.recent_login
            logged_in_user_obj.recent_login = None
            db.commit()
            return success_response("You have been succesfully logged out")
        except Exception as e:
            return error_response(500, "Server side error - POST /auth/logout", desc=str(e))
    

    async def get_open_registrations(self, request:Request, db:Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            if logged_in_user_obj.role.role != "Superadmin":
                return error_response(401, "You do not have the permissions to view the registration data up for review")
            page = request.query_params.get("page")
            size = request.query_params.get("size")
            queryset = (
                db.query(TblUser) 
                    .options(joinedload(TblUser.role)) 
                    .filter(
                        TblUser.is_approved.is_(None),
                        TblUser.status == True
                    )
            )
            if not queryset.count():
                return success_response("You have no user registrations pending for review")
            transformer = lambda items: [
                RegistrationReviewOut(
                    user_id=user.id,
                    name=user.name,
                    email=user.email,
                    role=user.role.role,
                    reason_for_registering=user.reason_for_registering,
                ) for user in items
            ]
            if page is not None and size is not None:
                paginated_data = paginate(
                    queryset, int(page), int(size), 
                    route="auth/register/open_requests", 
                    transformer=transformer
                )
                return {"success": 1, **paginated_data}
            return {"success": 1, "data": transformer(queryset.all())}
        except Exception as e:
            return error_response(500, "Server side error - GET /auth/register/open-requests", desc= str(e))


    async def registration_review(self, payload:RegistrationReviewIn, request:Request, db:Session=Depends(get_db)):
        try:
            # Logged in user validation
            authorization = request.headers.get("authorization")
            logged_in_user_obj, lu_error = self._validate_logged_in_user(authorization=authorization, db=db)
            if lu_error:
                return lu_error
            if logged_in_user_obj.role.role != "Superadmin":
                return error_response(401, "You do not have the permissions to review a user registration")
            # Target user validation
            target_user_obj, tu_error = self._validate_target_user(payload.user_id)
            if tu_error:
                return tu_error
            if payload.approve is None:
                return error_response(400, "Please ensure to either approve or reject the registration request")
            if payload.approve:
                api_credentials = generate_api_key()
                target_user_obj.access_key = api_credentials["access_key"]
                target_user_obj.secret_hash = api_credentials["secret_hash"]
            else:
                target_user_obj.access_key = None
                target_user_obj.secret_hash = None
            target_user_obj.is_approved = payload.approve
            target_user_obj.review_remarks = payload.review_remarks or "Rejected by superadmin"
            target_user_obj.reviewed_at = datetime.now()
            target_user_obj.reviewed_by_user_id = logged_in_user_obj.id                
            db.commit()
            # Send the key and secret to the user via a different channel - Email
            return ( 
                success_response(
                    f"The registration request is approved for the user with email - {target_user_obj.email}",
                    api_credentials={
                        "key": api_credentials["access_key"],
                        "secret": api_credentials["secret"]
                    }
                ) if payload.approve == True
                else success_response(f"The registration request is rejected for the user with the email - {target_user_obj.email}")
            )
        except ExpiredSignatureError:
            return error_response(401, "Access token is expired, please login again")
        except Exception as e:
            return error_response(500, "Server side error - PATCH /auth/register/review", desc=str(e))


    async def refresh_jwt(self, request:Request, db: Session=Depends(get_db)):
        try:
            authorization = request.headers.get("authorization")
            # Check refresh_token's validity
            if not authorization:
                return None, error_response(401, "Please ensure you are logged in and the Authorization (Bearer token) is passed")
            if not authorization.startswith(AUTH_SCHEME):
                return None, error_response(
                    401, 
                    "Please ensure you are sending a Bearer prefixed token in Authorization",
                    usage="Bearer <your refresh_token>"
                )
            _scheme, token = authorization.split(" ", 1)
            # Check if the user and accompanying refresh token is valid
            decoded_jwt = decode_jwt(token)
            logged_in_user_obj = db.query(TblUser).filter(TblUser.id == decoded_jwt.get("user_id")).first()
            if not logged_in_user_obj:
                return error_response(404, "User not found")
            if not logged_in_user_obj.status:
                return error_response(401, "Your account has been deactivated")
            if logged_in_user_obj.refresh_token != token:
                return error_response(400, "The refresh token is invalid")
            access_token = generate_access_jwt(logged_in_user_obj)
            return success_response("Access token created successfully", access_token=access_token)
        except ExpiredSignatureError:
            return error_response(401, "Refresh token has expired, you are required to login again", token_expired=True)
        except Exception as e:
            return error_response(500, "Server side error - PATCH /auth/refresh", desc=str(e))


    async def send_password_reset_link(self, request: Request, db: Session=Depends(get_db)):
        try:
            request_body = await request.json()
            email = request_body.get("email")
            if not is_email_valid(email):
                return error_response() 
        except Exception as e:
            return error_response(500, "Server side error - POST /auth/reset-password-link", desc=str(e))


    async def reset_password(self, request: Request, db: Session=Depends(get_db)):
        try:
            pass
        except Exception as e:
            return error_response(500, "Server side error - POST /auth/reset-password", desc=str(e))


general_auth_router = GeneralAuthController().router
