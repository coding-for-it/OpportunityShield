"""Registration and login endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import Token, UserCreate, UserOut
from app.security import create_access_token, hash_password, verify_password

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(user_in: UserCreate, db: Session = Depends(get_db)):
    """Create a new account. The password is stored only as a bcrypt hash."""
    existing = db.scalar(select(User).where(User.email == user_in.email))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Email is already registered")

    user = User(
        name=user_in.name,
        email=user_in.email,
        hashed_password=hash_password(user_in.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Two people registering the same email at the same moment: the DB unique index wins.
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Email is already registered")
    db.refresh(user)
    logger.info("New user registered: user_id=%s", user.id)
    return user


@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Log in with email + password and receive a JWT.

    OAuth2PasswordRequestForm has a field called 'username'; we use it for the email.
    """
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    # Same error for "no such email" and "wrong password" so attackers can't tell which emails exist.
    if user is None or not verify_password(form.password, user.hashed_password):
        logger.warning("Failed login attempt")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    logger.info("User logged in: user_id=%s", user.id)
    return Token(access_token=create_access_token(user.id))
