from datetime import datetime, timedelta, timezone
import logging
import os
import traceback
from pathlib import Path
from typing import Annotated, Optional
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import JSONResponse

from models import SessionLocal, Task, User, Submission, SubmissionStatus, init_db


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("sprut")

APP_NAME = "SPRUT API"
JWT_SECRET_KEY = "CHANGE_ME"
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7
STORAGE_SUBMISSIONS_DIR = Path("storage") / "submissions"
STORAGE_ROOT_DIR = Path("storage")
STORAGE_ROOT_DIR.mkdir(parents=True, exist_ok=True)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

app = FastAPI(title=APP_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/storage", StaticFiles(directory=str(STORAGE_ROOT_DIR)), name="storage")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    log.warning(
        "Ошибка валидации %s %s: %s",
        request.method,
        request.url.path,
        exc.errors(),
    )
    return JSONResponse(status_code=422, content={"detail": exc.errors()})


@app.middleware("http")
async def log_unhandled_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except HTTPException:
        raise
    except Exception as exc:
        log.error(
            "Сбой %s %s: %s\n%s",
            request.method,
            request.url.path,
            exc,
            traceback.format_exc(),
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Внутренняя ошибка сервера"},
        )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserRegisterIn(BaseModel):
    name: str
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr
    balance_sp: int


class TaskOut(BaseModel):
    id: int
    title: str
    description: str
    reward_sp: int
    lat: float
    lon: float


class SubmissionOut(BaseModel):
    id: int
    submitter_id: int
    task_id: int
    photo_path: str
    status: str


class AdminTaskCreateIn(BaseModel):
    title: str
    description: str
    reward_sp: int
    lat: float
    lon: float


class AdminPendingSubmissionOut(BaseModel):
    id: int
    submitter_id: int
    submitter_name: str
    task_id: int
    task_title: str
    reward_sp: int
    photo_path: str
    status: str


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return pwd_context.verify(password, hashed_password)


def create_access_token(*, subject: str, expires_delta: Optional[timedelta] = None) -> str:
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode = {"sub": subject, "iat": int(now.timestamp()), "exp": int(expire.timestamp())}
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Неверные учетные данные",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        subject: Optional[str] = payload.get("sub")
        if not subject:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    user = db.query(User).filter(User.id == int(subject)).first()
    if not user:
        raise credentials_exception
    return user


@app.on_event("startup")
def on_startup():
    db_url = os.getenv("DATABASE_URL", "sqlite:///./sprut.db")
    if db_url.startswith("sqlite"):
        log.info("Инициализация БД: SQLite (%s)", db_url)
    else:
        log.info("Инициализация БД: внешний сервер (DATABASE_URL)")
    init_db()
    STORAGE_SUBMISSIONS_DIR.mkdir(parents=True, exist_ok=True)


@app.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
@app.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterIn, db: Annotated[Session, Depends(get_db)]):
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=409, detail="Пользователь с таким email уже существует")
    user = User(
        name=payload.name,
        email=str(payload.email),
        password=hash_password(payload.password),
        balance_sp=0,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except SQLAlchemyError as exc:
        db.rollback()
        log.error("Ошибка БД при регистрации: %s\n%s", exc, traceback.format_exc())
        raise HTTPException(
            status_code=500,
            detail="Не удалось сохранить пользователя. Проверьте базу данных.",
        ) from exc
    return UserOut(id=user.id, name=user.name, email=user.email, balance_sp=user.balance_sp)


@app.post("/auth/login", response_model=TokenOut)
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
):
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user:
        raise HTTPException(
            status_code=400,
            detail="Пользователь с таким email не найден. Сначала зарегистрируйтесь.",
        )
    if not verify_password(form_data.password, user.password):
        raise HTTPException(status_code=400, detail="Неверный пароль.")
    token = create_access_token(subject=str(user.id))
    return TokenOut(access_token=token)


@app.get("/tasks", response_model=list[TaskOut])
def list_tasks(db: Annotated[Session, Depends(get_db)]):
    tasks = db.query(Task).order_by(Task.id.desc()).all()
    return [
        TaskOut(
            id=t.id,
            title=t.title,
            description=t.description,
            reward_sp=t.reward_sp,
            lat=t.lat,
            lon=t.lon,
        )
        for t in tasks
    ]


@app.post("/submissions", response_model=SubmissionOut, status_code=status.HTTP_201_CREATED)
def create_submission(
    task_id: Annotated[int, Form()],
    photo: Annotated[UploadFile, File()],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Задание не найдено")
    ext = Path(photo.filename or "").suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise HTTPException(status_code=400, detail="Поддерживаются только JPG/PNG/WEBP")
    filename = f"{uuid4().hex}{ext}"
    file_path = STORAGE_SUBMISSIONS_DIR / filename
    data = photo.file.read()
    file_path.write_bytes(data)
    db_path = f"/storage/submissions/{filename}"
    submission = Submission(
        submitter_id=current_user.id,
        task_id=task.id,
        photo_path=db_path,
        status=SubmissionStatus.pending,
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)
    return SubmissionOut(
        id=submission.id,
        submitter_id=submission.submitter_id,
        task_id=submission.task_id,
        photo_path=submission.photo_path,
        status=submission.status.value if hasattr(submission.status, "value") else str(submission.status),
    )


@app.get("/admin/pending-submissions", response_model=list[AdminPendingSubmissionOut])
def list_pending_submissions(db: Annotated[Session, Depends(get_db)]):
    submissions = (
        db.query(Submission)
        .filter(Submission.status == SubmissionStatus.pending)
        .order_by(Submission.id.desc())
        .all()
    )
    result: list[AdminPendingSubmissionOut] = []
    for submission in submissions:
        user = db.query(User).filter(User.id == submission.submitter_id).first()
        task = db.query(Task).filter(Task.id == submission.task_id).first()
        if not user or not task:
            continue
        result.append(
            AdminPendingSubmissionOut(
                id=submission.id,
                submitter_id=user.id,
                submitter_name=user.name,
                task_id=task.id,
                task_title=task.title,
                reward_sp=task.reward_sp,
                photo_path=submission.photo_path,
                status=submission.status.value if hasattr(submission.status, "value") else str(submission.status),
            )
        )
    return result


@app.post("/admin/submissions/{submission_id}/approve", response_model=SubmissionOut)
def approve_submission(submission_id: int, db: Annotated[Session, Depends(get_db)]):
    submission = db.query(Submission).filter(Submission.id == submission_id).first()
    if not submission:
        raise HTTPException(status_code=404, detail="Отчёт не найден")
    if submission.status != SubmissionStatus.pending:
        raise HTTPException(status_code=400, detail="Отчёт уже обработан")
    user = db.query(User).filter(User.id == submission.submitter_id).first()
    task = db.query(Task).filter(Task.id == submission.task_id).first()
    if not user or not task:
        raise HTTPException(status_code=400, detail="Некорректная связь отчёта")
    submission.status = SubmissionStatus.approved
    user.balance_sp = int(user.balance_sp) + int(task.reward_sp)
    db.commit()
    db.refresh(submission)
    return SubmissionOut(
        id=submission.id,
        submitter_id=submission.submitter_id,
        task_id=submission.task_id,
        photo_path=submission.photo_path,
        status=submission.status.value if hasattr(submission.status, "value") else str(submission.status),
    )


@app.post("/admin/submissions/{submission_id}/reject", response_model=SubmissionOut)
def reject_submission(submission_id: int, db: Annotated[Session, Depends(get_db)]):
    submission = db.query(Submission).filter(Submission.id == submission_id).first()
    if not submission:
        raise HTTPException(status_code=404, detail="Отчёт не найден")
    if submission.status != SubmissionStatus.pending:
        raise HTTPException(status_code=400, detail="Отчёт уже обработан")
    submission.status = SubmissionStatus.rejected
    db.commit()
    db.refresh(submission)
    return SubmissionOut(
        id=submission.id,
        submitter_id=submission.submitter_id,
        task_id=submission.task_id,
        photo_path=submission.photo_path,
        status=submission.status.value if hasattr(submission.status, "value") else str(submission.status),
    )


@app.post("/admin/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(payload: AdminTaskCreateIn, db: Annotated[Session, Depends(get_db)]):
    task = Task(
        title=payload.title,
        description=payload.description,
        reward_sp=payload.reward_sp,
        lat=payload.lat,
        lon=payload.lon,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return TaskOut(
        id=task.id,
        title=task.title,
        description=task.description,
        reward_sp=task.reward_sp,
        lat=task.lat,
        lon=task.lon,
    )
