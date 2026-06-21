from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel

from app.api.deps import get_current_shop
from app.core.storage import upload_image
from app.db.models import Shop

router = APIRouter(prefix="/api/uploads", tags=["uploads"])

ALLOWED_CONTENT_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
}
MAX_FILE_SIZE = 5 * 1024 * 1024


class UploadOut(BaseModel):
    url: str


@router.post("", response_model=UploadOut)
async def upload_file(file: UploadFile, shop: Shop = Depends(get_current_shop)):
    extension = ALLOWED_CONTENT_TYPES.get(file.content_type or "")
    if extension is None:
        raise HTTPException(status_code=400, detail="فقط فایل تصویری (png، jpeg، webp) مجاز است")

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="حجم فایل باید کمتر از ۵ مگابایت باشد")

    try:
        url = upload_image(shop.id, extension, content, file.content_type)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    return UploadOut(url=url)
