from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from passlib.hash import pbkdf2_sha256

import database
import scoring
import promethee

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key="change-me-in-production")

templates = Jinja2Templates(directory="templates")

# Инициализация БД при старте
database.init_db()
database.seed_data()


def get_current_user(request: Request):
    """Возвращает id пользователя из сессии или None."""
    return request.session.get("user_id")


def require_user(request: Request):
    """Зависимость: если не залогинен — редирект на /login."""
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return user_id


# ---------- Главная ----------

@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    user_id = get_current_user(request)

    conn = database.get_connection()
    stats = {
        "books": conn.execute("SELECT COUNT(*) FROM books").fetchone()[0],
        "genres": conn.execute("SELECT COUNT(*) FROM genres").fetchone()[0],
        "users": conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
    }
    conn.close()

    return templates.TemplateResponse(request, "index.html", {
        "user_id": user_id,
        "stats": stats,
    })


# ---------- Регистрация ----------

@app.get("/register", response_class=HTMLResponse)
def register_form(request: Request):
    return templates.TemplateResponse(request, "register.html", {"error": None})


@app.post("/register", response_class=HTMLResponse)
def register(request: Request, username: str = Form(...), password: str = Form(...)):
    conn = database.get_connection()
    existing = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if existing:
        conn.close()
        return templates.TemplateResponse(request, "register.html", {
            "error": "Пользователь с таким именем уже существует"
        })

    password_hash = pbkdf2_sha256.hash(password)
    cur = conn.execute(
        "INSERT INTO users (username, password_hash) VALUES (?, ?)",
        (username, password_hash)
    )
    user_id = cur.lastrowid

    # Создаём пустой профиль: веса по умолчанию = 1
    conn.execute("INSERT INTO user_weights (user_id) VALUES (?)", (user_id,))
    conn.commit()
    conn.close()

    request.session["user_id"] = user_id
    return RedirectResponse("/profile", status_code=303)


# ---------- Вход ----------

@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": None})


@app.post("/login", response_class=HTMLResponse)
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    conn = database.get_connection()
    user = conn.execute("SELECT id, password_hash FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()

    if not user or not pbkdf2_sha256.verify(password, user["password_hash"]):
        return templates.TemplateResponse(request, "login.html", {
            "error": "Неверное имя пользователя или пароль"
        })

    request.session["user_id"] = user["id"]
    return RedirectResponse("/profile", status_code=303)


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)


# ---------- Профиль ----------

@app.get("/profile", response_class=HTMLResponse)
def profile(request: Request):
    user_id = require_user(request)
    if not user_id:
        return RedirectResponse("/login", status_code=303)

    conn = database.get_connection()

    user = conn.execute(
        "SELECT username, created_at FROM users WHERE id = ?", (user_id,)).fetchone()

    prefs = scoring.load_user_preferences(conn, user_id)

    # Названия выбранных жанров/языков/целей
    genre_names = [r["name"] for r in conn.execute("""
        SELECT g.name FROM genres g
        JOIN user_genres ug ON g.id = ug.genre_id
        WHERE ug.user_id = ?
    """, (user_id,))]

    language_names = [r["name"] for r in conn.execute("""
        SELECT l.name FROM languages l
        JOIN user_languages ul ON l.id = ul.language_id
        WHERE ul.user_id = ?
    """, (user_id,))]

    purpose_names = [r["name"] for r in conn.execute("""
        SELECT p.name FROM purposes p
        JOIN user_purposes up ON p.id = up.purpose_id
        WHERE up.user_id = ?
    """, (user_id,))]

    # Избранное
    favorites = []
    fav_rows = conn.execute("""
        SELECT b.id FROM favorites f
        JOIN books b ON b.id = f.book_id
        WHERE f.user_id = ?
        ORDER BY f.added_at DESC
    """, (user_id,)).fetchall()

    for row in fav_rows:
        info = scoring.get_book_display_info(conn, row["id"])
        if info:
            favorites.append(info)

    conn.close()

    return templates.TemplateResponse(request, "profile.html", {
        "user_id": user_id,
        "username": user["username"],
        "created_at": user["created_at"],
        "prefs": prefs,
        "genre_names": genre_names,
        "language_names": language_names,
        "purpose_names": purpose_names,
        "favorites": favorites,
        "saved": request.query_params.get("saved") == "1",
    })


# ---------- Подбор ----------

@app.get("/select", response_class=HTMLResponse)
def select_form(request: Request):
    user_id = require_user(request)
    if not user_id:
        return RedirectResponse("/login", status_code=303)

    conn = database.get_connection()
    prefs = scoring.load_user_preferences(conn, user_id)

    genres = conn.execute("SELECT id, name FROM genres").fetchall()
    languages = conn.execute("SELECT id, name FROM languages").fetchall()
    purposes = conn.execute("SELECT id, name FROM purposes").fetchall()
    conn.close()

    # Если подбора ещё не было — подставляем значения по умолчанию
    if prefs["selection"] is None:
        prefs["selection"] = {
            "min_pages": 0,
            "max_pages": 1000,
            "target_complexity": 5,
            "min_year": 1800,
            "max_year": 2024,
        }

    return templates.TemplateResponse(request, "select.html", {
        "user_id": user_id,
        "prefs": prefs,
        "genres": genres,
        "languages": languages,
        "purposes": purposes,
    })


def compute_and_render_recommendations(
    request: Request,
    user_id: int,
    genre_weight: int,
    language_weight: int,
    volume_weight: int,
    complexity_weight: int,
    purpose_weight: int,
    year_weight: int,
    genre_ids: list[int],
    language_ids: list[int],
    purpose_ids: list[int],
    min_pages: int,
    max_pages: int,
    target_complexity: int,
    min_year: int,
    max_year: int,
    save_to_profile: bool = True,
):
    """Общая логика расчёта рекомендаций и рендеринга шаблона."""
    conn = database.get_connection()

    if save_to_profile:
        # Сохраняем веса и выбранные значения в профиль
        conn.execute("""
            UPDATE user_weights
            SET genre = ?, language = ?, volume = ?, complexity = ?, purpose = ?, year = ?
            WHERE user_id = ?
        """, (genre_weight, language_weight, volume_weight,
              complexity_weight, purpose_weight, year_weight, user_id))

        conn.execute("DELETE FROM user_genres WHERE user_id = ?", (user_id,))
        for gid in genre_ids:
            conn.execute("INSERT INTO user_genres (user_id, genre_id) VALUES (?, ?)", (user_id, gid))

        conn.execute("DELETE FROM user_languages WHERE user_id = ?", (user_id,))
        for lid in language_ids:
            conn.execute("INSERT INTO user_languages (user_id, language_id) VALUES (?, ?)", (user_id, lid))

        conn.execute("DELETE FROM user_purposes WHERE user_id = ?", (user_id,))
        for pid in purpose_ids:
            conn.execute("INSERT INTO user_purposes (user_id, purpose_id) VALUES (?, ?)", (user_id, pid))

        # Сохраняем последний подбор
        conn.execute("""
            INSERT INTO last_selection (user_id, min_pages, max_pages, target_complexity, min_year, max_year)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                min_pages = excluded.min_pages,
                max_pages = excluded.max_pages,
                target_complexity = excluded.target_complexity,
                min_year = excluded.min_year,
                max_year = excluded.max_year,
                created_at = CURRENT_TIMESTAMP
        """, (user_id, min_pages, max_pages, target_complexity, min_year, max_year))

        conn.commit()

    # Считаем соответствия
    books = scoring.load_books_with_relations(conn)

    weights = {
        "genre": genre_weight,
        "language": language_weight,
        "volume": volume_weight,
        "complexity": complexity_weight,
        "purpose": purpose_weight,
        "year": year_weight,
    }

    scored_books = []
    for book in books:
        scores = scoring.score_book(
            book, genre_ids, language_ids, purpose_ids,
            min_pages, max_pages, target_complexity, min_year, max_year,
        )
        row = {"id": book["id"], **scores}
        scored_books.append(row)

    ranking = promethee.compute_promethee(scored_books, weights, scoring.CRITERIA)

    # Пороговая фильтрация по чистому потоку Φ
    # Φ ≥ 0.5 — сильно лучше среднего, показываем только такие
    # Φ > 0 — лучше среднего, показываем если нет сильных
    # иначе — топ-3 с предупреждением
    warning_message = None
    strong = [r for r in ranking if r[1] >= 0.5]
    if strong:
        filtered = strong
    else:
        positive = [r for r in ranking if r[1] > 0]
        if positive:
            filtered = positive
        else:
            filtered = ranking[:3]
            warning_message = "Ни одна книга не прошла порог по критериям. Показаны три наиболее близких варианта — попробуйте смягчить параметры."

    # Обогащаем результат данными для вывода
    book_by_id = {b["id"]: b for b in books}
    enriched = []
    for book_id, phi in filtered:
        book = book_by_id[book_id]
        info = scoring.get_book_display_info(conn, book_id)
        enriched.append({
            "id": book_id,
            "title": book["title"],
            "author": book["author"],
            "year": book["year"],
            "pages": book["pages"],
            "genres": info["genres"] if info else [],
            "languages": info["languages"] if info else [],
        })

    # Названия выбранных параметров
    genre_names = [r["name"] for r in conn.execute(
        "SELECT name FROM genres WHERE id IN ({})".format(
            ",".join("?" * len(genre_ids)) or "NULL"
        ), genre_ids)] if genre_ids else []

    language_names = [r["name"] for r in conn.execute(
        "SELECT name FROM languages WHERE id IN ({})".format(
            ",".join("?" * len(language_ids)) or "NULL"
        ), language_ids)] if language_ids else []

    purpose_names = [r["name"] for r in conn.execute(
        "SELECT name FROM purposes WHERE id IN ({})".format(
            ",".join("?" * len(purpose_ids)) or "NULL"
        ), purpose_ids)] if purpose_ids else []

    conn.close()

    return templates.TemplateResponse(request, "recommendations.html", {
        "user_id": user_id,
        "ranking": enriched,
        "weights": weights,
        "warning": warning_message,
        "params": {
            "min_pages": min_pages,
            "max_pages": max_pages,
            "target_complexity": target_complexity,
            "min_year": min_year,
            "max_year": max_year,
            "genres": genre_names,
            "languages": language_names,
            "purposes": purpose_names,
        },
    })


@app.post("/recommendations", response_class=HTMLResponse)
def recommendations_post(
    request: Request,
    genre_weight: int = Form(...),
    language_weight: int = Form(...),
    volume_weight: int = Form(...),
    complexity_weight: int = Form(...),
    purpose_weight: int = Form(...),
    year_weight: int = Form(...),
    genre_ids: list[int] = Form(default=[]),
    language_ids: list[int] = Form(default=[]),
    purpose_ids: list[int] = Form(default=[]),
    min_pages: int = Form(...),
    max_pages: int = Form(...),
    target_complexity: int = Form(...),
    min_year: int = Form(...),
    max_year: int = Form(...),
):
    user_id = require_user(request)
    if not user_id:
        return RedirectResponse("/login", status_code=303)

    return compute_and_render_recommendations(
        request, user_id,
        genre_weight, language_weight, volume_weight,
        complexity_weight, purpose_weight, year_weight,
        genre_ids, language_ids, purpose_ids,
        min_pages, max_pages, target_complexity, min_year, max_year,
        save_to_profile=True,
    )


@app.get("/recommendations", response_class=HTMLResponse)
def recommendations_get(request: Request):
    """Показывает рекомендации на основе последнего сохранённого подбора."""
    user_id = require_user(request)
    if not user_id:
        return RedirectResponse("/login", status_code=303)

    conn = database.get_connection()
    prefs = scoring.load_user_preferences(conn, user_id)
    conn.close()

    if prefs["selection"] is None:
        return RedirectResponse("/select", status_code=303)

    sel = prefs["selection"]

    return compute_and_render_recommendations(
        request, user_id,
        prefs["weights"]["genre"], prefs["weights"]["language"],
        prefs["weights"]["volume"], prefs["weights"]["complexity"],
        prefs["weights"]["purpose"], prefs["weights"]["year"],
        prefs["genre_ids"], prefs["language_ids"], prefs["purpose_ids"],
        sel["min_pages"], sel["max_pages"], sel["target_complexity"],
        sel["min_year"], sel["max_year"],
        save_to_profile=False,
    )


# ---------- Избранное ----------

@app.post("/favorites/add/{book_id}")
def add_favorite(request: Request, book_id: int):
    user_id = require_user(request)
    if not user_id:
        return RedirectResponse("/login", status_code=303)

    conn = database.get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO favorites (user_id, book_id) VALUES (?, ?)",
        (user_id, book_id)
    )
    conn.commit()
    conn.close()

    return RedirectResponse("/recommendations", status_code=303)


@app.post("/favorites/remove/{book_id}")
def remove_favorite(request: Request, book_id: int):
    user_id = require_user(request)
    if not user_id:
        return RedirectResponse("/login", status_code=303)

    conn = database.get_connection()
    conn.execute(
        "DELETE FROM favorites WHERE user_id = ? AND book_id = ?",
        (user_id, book_id)
    )
    conn.commit()
    conn.close()

    return RedirectResponse("/profile", status_code=303)
