from fastapi import APIRouter

router = APIRouter()


@router.get("/reports/{report_id}")
async def get_report(report_id: int) -> dict:
    return await fetch_report(report_id)
