from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy import select

from app.security import user_from_token
from app.database import SessionLocal
from app.models import Bid, Lot
from app.realtime import manager
from app.schemas import BidIn, bid_out

router = APIRouter(tags=["live"])

HISTORY_SIZE = 20


def describe(error: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())


@router.websocket("/ws/lots/{lot_id}")
async def lot_room(websocket: WebSocket, lot_id: int, token: str | None = None):
    with SessionLocal() as db:
        user = user_from_token(db, token) if token else None
        if user is None or db.get(Lot, lot_id) is None:
            await websocket.close(code=1008)      # before accept
            return
        name, user_id = user.name, user.id
        last = db.scalars(
            select(Bid).where(Bid.lot_id == lot_id).order_by(Bid.id.desc()).limit(HISTORY_SIZE)
        ).all()
        history = [bid_out(bid) for bid in reversed(last)]

    await websocket.accept()
    await websocket.send_json({"type": "history", "bids": history})
    manager.connect(lot_id, websocket, name)
    await manager.broadcast(lot_id, {"type": "join", "user": name, "online": manager.online(lot_id)})

    try:
        while True:
            try:
                data = await websocket.receive_json()
            except ValueError:
                await websocket.send_json({"type": "error", "detail": "Send a JSON object"})
                continue
            try:
                body = BidIn.model_validate(data)
            except ValidationError as error:
                await websocket.send_json({"type": "error", "detail": describe(error)})
                continue
            with SessionLocal() as db:
                if db.get(Lot, lot_id) is None:
                    await websocket.send_json({"type": "error", "detail": "This lot was deleted"})
                    continue
                bid = Bid(amount=body.amount, lot_id=lot_id, user_id=user_id)
                db.add(bid)
                db.commit()
                db.refresh(bid)
                event = bid_out(bid)
            await manager.broadcast(lot_id, event)
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(lot_id, websocket)
        await manager.broadcast(lot_id, {"type": "leave", "user": name, "online": manager.online(lot_id)})
