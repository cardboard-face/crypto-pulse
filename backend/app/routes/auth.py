"""Authentication endpoints: register, login, and current user profile."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.dependencies.auth import get_current_user, get_db
from app.schemas.auth import (
    AuthTokenResponse,
    UserLoginRequest,
    UserPublic,
    UserRegisterRequest,
)
from app.utils.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: UserRegisterRequest,
    db: AsyncDatabase = Depends(get_db),
):
    """Register a new user account and return an access token."""
    now = datetime.now(timezone.utc)
    normalized_email = payload.email.strip().lower()
    normalized_username = payload.username.strip()

    doc = {
        "username": normalized_username,
        "email": normalized_email,
        "hashed_password": hash_password(payload.password),
        "created_at": now,
    }

    try:
        result = await db["users"].insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with that email or username already exists",
        )

    user_id = str(result.inserted_id)
    # Initialize empty watchlist and default portfolio for the new user
    await db["watchlists"].insert_one(
        {"user_id": user_id, "coin_ids": [], "updated_at": now}
    )
    await db["portfolios"].insert_one(
        {"user_id": user_id, "name": "Main Portfolio", "created_at": now}
    )

    token = create_access_token(subject=user_id, extra_claims={"username": normalized_username})
    return AuthTokenResponse(
        access_token=token,
        user=UserPublic(
            id=user_id,
            username=normalized_username,
            email=normalized_email,
            created_at=now,
        ),
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login(
    payload: UserLoginRequest,
    db: AsyncDatabase = Depends(get_db),
):
    """Authenticate user by email or username and return a JWT."""
    identifier = payload.identifier.strip()
    user = await db["users"].find_one(
        {"$or": [{"email": identifier.lower()}, {"username": identifier}]}
    )
    if user is None or not verify_password(payload.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    user_id = str(user["_id"])
    token = create_access_token(subject=user_id, extra_claims={"username": user["username"]})
    return AuthTokenResponse(
        access_token=token,
        user=UserPublic(
            id=user_id,
            username=user["username"],
            email=user["email"],
            created_at=user["created_at"],
        ),
    )


@router.get("/me", response_model=UserPublic)
async def get_me(current_user: dict = Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return UserPublic(
        id=current_user["id"],
        username=current_user["username"],
        email=current_user["email"],
        created_at=current_user["created_at"],
    )
