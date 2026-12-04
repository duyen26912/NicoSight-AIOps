from fastapi import APIRouter, Depends

from src.api.deps import current_user
from src.api.errors import error_responses
from src.changelog import ChangelogEntry, load_changelog

router = APIRouter(tags=["changelog"])


@router.get("/changelog", dependencies=[Depends(current_user)], responses=error_responses(401))
async def get_changelog() -> tuple[ChangelogEntry, ...]:
    """Lịch sử phiên bản của image đang chạy."""
    return tuple(entry for entry in load_changelog() if entry.markdown)
