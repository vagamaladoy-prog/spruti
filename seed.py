from passlib.context import CryptContext

from models import SessionLocal, Task, User, init_db

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def seed_user():
    init_db()
    db = SessionLocal()
    try:
        email = "admin@sprut.uz"
        exists = db.query(User).filter(User.email == email).first()
        if not exists:
            db.add(
                User(
                    name="Администратор",
                    email=email,
                    password=pwd_context.hash("admin123"),
                    balance_sp=0,
                )
            )
            db.commit()
    finally:
        db.close()


def seed_tasks():
    init_db()
    db = SessionLocal()
    try:
        tasks_data = [
            {
                "title": "Очистка двора у школы №50",
                "description": "Категория: Мусор. Соберите пластиковые бутылки и пакеты возле входа.",
                "reward_sp": 450,
                "lat": 41.3098,
                "lon": 69.2796,
            },
            {
                "title": "Сортировка бумаги у библиотеки",
                "description": "Категория: Макулатура. Соберите картон и бумагу в отдельные мешки.",
                "reward_sp": 520,
                "lat": 41.3127,
                "lon": 69.2813,
            },
            {
                "title": "Посадка саженцев во дворе",
                "description": "Категория: Дерево. Посадите молодые деревья и полейте их.",
                "reward_sp": 800,
                "lat": 41.3072,
                "lon": 69.2869,
            },
            {
                "title": "Сбор мусора у спортплощадки",
                "description": "Категория: Мусор. Очистите территорию вокруг турников и лавочек.",
                "reward_sp": 480,
                "lat": 41.3145,
                "lon": 69.2764,
            },
            {
                "title": "Приём макулатуры в пункте района",
                "description": "Категория: Макулатура. Принесите бумагу и картон в экопункт.",
                "reward_sp": 560,
                "lat": 41.3116,
                "lon": 69.2898,
            },
        ]
        for data in tasks_data:
            exists = db.query(Task).filter(Task.title == data["title"]).first()
            if exists:
                continue
            db.add(Task(**data))
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed_user()
    seed_tasks()
