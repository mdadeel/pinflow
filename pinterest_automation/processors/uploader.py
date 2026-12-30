import logging
from pathlib import Path

from pinterest_automation.api.pinterest import PinCreateOutcomeUnknown, create_pin, get_boards
from pinterest_automation.config.settings import settings
from pinterest_automation.database.db import utcnow
from pinterest_automation.database.models import Pin
from pinterest_automation.services import events
from pinterest_automation.services.board_mapper import map_board

log = logging.getLogger(__name__)


def publish_pin(db, pin: Pin, token: str | None = None,
                boards: list[dict] | None = None) -> bool:
    """Publish one pin. Returns True iff it reached status=published."""
    try:
        boards = boards if boards is not None else get_boards(token=token)
    except Exception as e:  # noqa: BLE001 - record and report False
        pin.error_message = str(e)[:500]
        db.commit()
        return False

    board_id = (pin.board_id or 
                map_board(pin.board_name or "", boards, overrides=settings.board_overrides) or 
                settings.pinterest_board_id)
    if not board_id:
        pin.status = "failed"
        pin.error_message = f"no matching pinterest board for {pin.board_name!r}"
        events.publish("publish.failed", pin_id=pin.id, error=pin.error_message)
        db.commit()
        return False
    pin.board_id = board_id

    try:
        res = create_pin(board_id, pin.title, pin.description or "",
                         Path(pin.image_path), token=token)
        if not res.get("id"):
            # a 2xx means Pinterest accepted the request, so a retry could
            # duplicate it even though no id came back
            raise PinCreateOutcomeUnknown(
                "Pinterest accepted the create but returned no pin id; not "
                "retrying automatically to avoid a duplicate. Check the board, "
                "then retry manually.")
    except PinCreateOutcomeUnknown as e:
        # Do not leave it "scheduled": run_due would post it again.
        pin.retry_count += 1
        pin.status = "failed"
        pin.error_message = str(e)[:500]
        events.publish("publish.failed", pin_id=pin.id, error=str(e)[:200])
        db.commit()
        log.error("pin %s create outcome unknown, marked failed: %s", pin.id, str(e)[:200])
        return False
    except Exception as e:  # noqa: BLE001 - keep status; scheduler retries with backoff
        pin.retry_count += 1
        pin.error_message = str(e)[:500]
        events.publish("publish.failed", pin_id=pin.id, error=str(e)[:200])
        db.commit()
        log.warning("pin %s create failed: %s", pin.id, str(e)[:200])
        return False

    pin.pin_id_str = str(res.get("id"))
    pin.pin_url = res.get("url")
    pin.published_time = utcnow()
    pin.status = "published"
    pin.error_message = None
    db.commit()
    events.publish("pin.published", pin_id=pin.id, pin_url=pin.pin_url)
    log.info("published pin %s -> %s", pin.id, pin.pin_url)
    return True
