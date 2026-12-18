"""
Расчёт соответствия книги предпочтениям пользователя по 6 критериям.
Каждое соответствие — число от 0 до 1.
"""

CRITERIA = ["genre", "language", "volume", "complexity", "purpose", "year"]

# Ширина плавного затухания за границами диапазона
PAGES_FADE = 200    # страниц
YEAR_FADE = 50      # лет


def _range_score(value, low, high, fade):
    """
    1 внутри [low, high], плавно убывает за границами.
    За пределами на расстоянии >= fade от границы — 0.
    """
    if low <= value <= high:
        return 1.0
    if value < low:
        distance = low - value
    else:
        distance = value - high
    if distance >= fade:
        return 0.0
    return 1.0 - distance / fade


def _complexity_score(value, target):
    """Чем ближе сложность книги к целевой, тем выше соответствие."""
    return max(0.0, 1.0 - abs(value - target) / 10.0)


def score_book(book, user_genre_ids, user_language_ids, user_purpose_ids,
               min_pages, max_pages, target_complexity, min_year, max_year):
    """
    book: dict с ключами id, pages, complexity, year
          и списками genre_ids, language_ids, purpose_ids
    Возвращает dict {критерий: соответствие 0..1}.
    """
    # Жанр: есть ли хотя бы один общий жанр
    genre_match = 1.0 if set(book["genre_ids"]) & set(user_genre_ids) else 0.0

    # Язык
    language_match = 1.0 if set(book["language_ids"]) & set(user_language_ids) else 0.0

    # Цель чтения
    purpose_match = 1.0 if set(book["purpose_ids"]) & set(user_purpose_ids) else 0.0

    # Объём
    volume_match = _range_score(book["pages"], min_pages, max_pages, PAGES_FADE)

    # Сложность
    complexity_match = _complexity_score(book["complexity"], target_complexity)

    # Год
    year_match = _range_score(book["year"], min_year, max_year, YEAR_FADE)

    return {
        "genre": genre_match,
        "language": language_match,
        "volume": volume_match,
        "complexity": complexity_match,
        "purpose": purpose_match,
        "year": year_match,
    }


def load_books_with_relations(conn):
    """
    Загружает все книги вместе с их жанрами, языками и целями.
    Возвращает список словарей.
    """
    books = []
    rows = conn.execute("SELECT id, title, author, pages, complexity, year FROM books").fetchall()

    for row in rows:
        book_id = row["id"]
        genre_ids = [r["genre_id"] for r in conn.execute(
            "SELECT genre_id FROM book_genres WHERE book_id = ?", (book_id,))]
        language_ids = [r["language_id"] for r in conn.execute(
            "SELECT language_id FROM book_languages WHERE book_id = ?", (book_id,))]
        purpose_ids = [r["purpose_id"] for r in conn.execute(
            "SELECT purpose_id FROM book_purposes WHERE book_id = ?", (book_id,))]

        books.append({
            "id": book_id,
            "title": row["title"],
            "author": row["author"],
            "pages": row["pages"],
            "complexity": row["complexity"],
            "year": row["year"],
            "genre_ids": genre_ids,
            "language_ids": language_ids,
            "purpose_ids": purpose_ids,
        })
    return books


def load_user_preferences(conn, user_id):
    """
    Возвращает словарь с предпочтениями пользователя из профиля:
    веса, выбранные жанры/языки/цели, последний подбор (если есть).
    """
    weights_row = conn.execute(
        "SELECT genre, language, volume, complexity, purpose, year FROM user_weights WHERE user_id = ?",
        (user_id,)).fetchone()

    if weights_row:
        weights = {c: weights_row[c] for c in CRITERIA}
    else:
        weights = {c: 1 for c in CRITERIA}

    user_genre_ids = [r["genre_id"] for r in conn.execute(
        "SELECT genre_id FROM user_genres WHERE user_id = ?", (user_id,))]
    user_language_ids = [r["language_id"] for r in conn.execute(
        "SELECT language_id FROM user_languages WHERE user_id = ?", (user_id,))]
    user_purpose_ids = [r["purpose_id"] for r in conn.execute(
        "SELECT purpose_id FROM user_purposes WHERE user_id = ?", (user_id,))]

    last = conn.execute(
        "SELECT min_pages, max_pages, target_complexity, min_year, max_year, created_at FROM last_selection WHERE user_id = ?",
        (user_id,)).fetchone()

    if last:
        selection = {
            "min_pages": last["min_pages"],
            "max_pages": last["max_pages"],
            "target_complexity": last["target_complexity"],
            "min_year": last["min_year"],
            "max_year": last["max_year"],
            "created_at": last["created_at"],
        }
    else:
        selection = None

    return {
        "weights": weights,
        "genre_ids": user_genre_ids,
        "language_ids": user_language_ids,
        "purpose_ids": user_purpose_ids,
        "selection": selection,
    }


def get_book_display_info(conn, book_id):
    """Возвращает словарь с отображаемой информацией о книге."""
    row = conn.execute(
        "SELECT id, title, author, pages, complexity, year FROM books WHERE id = ?",
        (book_id,)).fetchone()

    if not row:
        return None

    genres = [r["name"] for r in conn.execute("""
        SELECT g.name FROM genres g
        JOIN book_genres bg ON g.id = bg.genre_id
        WHERE bg.book_id = ?
    """, (book_id,))]

    languages = [r["name"] for r in conn.execute("""
        SELECT l.name FROM languages l
        JOIN book_languages bl ON l.id = bl.language_id
        WHERE bl.book_id = ?
    """, (book_id,))]

    return {
        "id": row["id"],
        "title": row["title"],
        "author": row["author"],
        "pages": row["pages"],
        "complexity": row["complexity"],
        "year": row["year"],
        "genres": genres,
        "languages": languages,
    }


if __name__ == "__main__":
    # Быстрая проверка на тестовых данных без пользователя
    import database

    conn = database.get_connection()
    books = load_books_with_relations(conn)

    # Имитируем предпочтения: русская классика XIX века, средняя сложность, 300–600 страниц
    user_genre_ids = [1, 3]      # фантастика, классика (условно)
    user_language_ids = [1]      # русский
    user_purpose_ids = [2]       # литературное развитие
    selection = {
        "min_pages": 300, "max_pages": 600,
        "target_complexity": 7,
        "min_year": 1800, "max_year": 1900,
    }

    for book in books:
        scores = score_book(
            book, user_genre_ids, user_language_ids, user_purpose_ids,
            selection["min_pages"], selection["max_pages"],
            selection["target_complexity"],
            selection["min_year"], selection["max_year"],
        )
        print(f"{book['title']}:")
        for c in CRITERIA:
            print(f"  {c}: {scores[c]:.2f}")

    conn.close()
