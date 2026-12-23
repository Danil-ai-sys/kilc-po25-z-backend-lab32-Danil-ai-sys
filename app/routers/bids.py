from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import LimitedUser
from app.models import Bid, Lot
from app.schemas import BidIn, BidOut, bid_out
from app.tasks import notify

router = APIRouter(prefix="/lots/{lot_id}/bids", tags=["bids"])


def find_lot(db: Session, lot_id: int) -> Lot:
    lot = db.get(Lot, lot_id)
    if lot is None:
        raise HTTPException(404, "Lot not found")
    return lot


@router.post("", status_code=201, response_model=BidOut, responses={401: {"description": "Missing, wrong or expired access token"}, 404: {"description": "No lot with this id"}, 429: {"description": "Too many requests, wait Retry-After seconds"}})
def create_bid(
    lot_id: int,
    body: BidIn,
    user: LimitedUser,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Bid on a lot. Logged-in users; the lot owner gets a notification."""
    lot = find_lot(db, lot_id)
    bid = Bid(amount=body.amount, lot_id=lot_id, user_id=user.id)
    db.add(bid)
    db.commit()
    db.refresh(bid)
    if lot.owner_id != user.id:
        tasks.add_task(notify, lot.owner_id, f"{user.name} bid {bid.amount} on {lot.title}")
    return bid_out(bid)


@router.get("", response_model=list[BidOut], responses={404: {"description": "No lot with this id"}})
def list_bids(
    lot_id: int,
    limit: int = Query(20, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Bids on a lot, oldest first."""
    find_lot(db, lot_id)
    bids = db.scalars(
        select(Bid)
        .options(selectinload(Bid.user))
        .where(Bid.lot_id == lot_id)
        .order_by(Bid.id)
        .limit(limit)
        .offset(offset)
    )
    return [bid_out(bid) for bid in bids]