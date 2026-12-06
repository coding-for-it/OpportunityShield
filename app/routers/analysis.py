"""Endpoints for analysing an email and viewing your own history. All require login."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Analysis, User
from app.schemas import AnalysisCreate, AnalysisOut, AnalysisSummary
from app.services.analyzer import analyze_email

logger = logging.getLogger(__name__)

# dependencies=[...] on the router protects EVERY route in this file.
router = APIRouter(
    prefix="/analysis",
    tags=["Analysis"],
    dependencies=[Depends(get_current_user)],
)


def _get_own_analysis(db: Session, analysis_id: int, user: User) -> Analysis:
    """Fetch an analysis only if it belongs to this user.

    We filter by BOTH id and user_id. If it belongs to someone else we answer 404 (not 403),
    so nobody can discover which analysis IDs exist for other users.
    """
    analysis = db.scalar(
        select(Analysis).where(Analysis.id == analysis_id, Analysis.user_id == user.id)
    )
    if analysis is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Analysis not found")
    return analysis


@router.post("", response_model=AnalysisOut, status_code=status.HTTP_201_CREATED)
def create_analysis(
    data: AnalysisCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Analyse an email / job offer with the rule engine and save the result."""
    result = analyze_email(data.content)

    analysis = Analysis(
        user_id=current_user.id,
        content=data.content,
        risk_score=result.risk_score,
        risk_level=result.risk_level,
        warning_signs=result.warning_signs,
        recommendation=result.recommendation,
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    logger.info(
        "Analysis created: analysis_id=%s user_id=%s score=%s level=%s",
        analysis.id, current_user.id, analysis.risk_score, analysis.risk_level,
    )
    return analysis


@router.get("", response_model=list[AnalysisSummary])
def list_analyses(
    skip: int = Query(0, ge=0, description="How many records to skip"),
    limit: int = Query(10, ge=1, le=50, description="Maximum records to return"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Your analysis history, newest first."""
    rows = db.scalars(
        select(Analysis)
        .where(Analysis.user_id == current_user.id)
        .order_by(Analysis.created_at.desc(), Analysis.id.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return [
        AnalysisSummary(
            id=row.id,
            risk_score=row.risk_score,
            risk_level=row.risk_level,
            content_preview=row.content[:80] + ("..." if len(row.content) > 80 else ""),
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get("/{analysis_id}", response_model=AnalysisOut)
def get_analysis(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Full details of one of your previous analyses."""
    return _get_own_analysis(db, analysis_id, current_user)


@router.delete("/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_analysis(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete one of your analyses."""
    analysis = _get_own_analysis(db, analysis_id, current_user)
    db.delete(analysis)
    db.commit()
    logger.info("Analysis deleted: analysis_id=%s user_id=%s", analysis_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
