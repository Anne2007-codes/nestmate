from typing import List

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import User
from app.models.enums import IdDocType
from app.schemas.auth import CollegeEmailRequest, IdDocumentOut, LinkConfirm, OTPRequestResult, UserOut
from app.schemas.common import Message
from app.routers.auth import build_user_out
from app.services import verification_service

router = APIRouter(prefix="/verification", tags=["Verification"])


@router.post("/college-email/request", response_model=OTPRequestResult)
def college_request(body: CollegeEmailRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return verification_service.request_college_email(db, user, body.email)


@router.post("/college-email/confirm", response_model=UserOut)
def college_confirm(body: LinkConfirm, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_user_out(db, verification_service.confirm_college_email(db, user, body.identifier, body.code))


@router.post("/id-document", response_model=IdDocumentOut, status_code=201, summary="Upload an ID document for admin review (JPEG/PNG/WebP/PDF)")
def upload_id(doc_type: IdDocType = Form(...), file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return verification_service.submit_id_document(db, user, doc_type.value, file)


@router.get("/id-documents", response_model=List[IdDocumentOut])
def my_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return verification_service.list_documents(db, user.id)


@router.delete("/id-documents/{doc_id}", response_model=Message, summary="Delete an uploaded ID document and its file")
def delete_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    verification_service.delete_document(db, user, doc_id)
    return {"message": "Document deleted"}
