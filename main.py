from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from api_auth.routes import (
    general_auth_router, profile_auth_router
)
from settings.database import Base, engine


app = FastAPI(root_path="/test_climate_api")

Base.metadata.create_all(bind=engine)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(general_auth_router, prefix="/auth")
app.include_router(profile_auth_router, prefix="/auth/profile")
