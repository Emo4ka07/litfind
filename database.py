import sqlite3

DB_PATH = "literature.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript("""
        CREATE TABLE IF NOT EXISTS genres (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS languages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS purposes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT,
            pages INTEGER,
            complexity INTEGER,
            year INTEGER
        );
        CREATE TABLE IF NOT EXISTS book_genres (
            book_id INTEGER,
            genre_id INTEGER,
            PRIMARY KEY (book_id, genre_id),
            FOREIGN KEY (book_id) REFERENCES books(id),
            FOREIGN KEY (genre_id) REFERENCES genres(id)
        );
        CREATE TABLE IF NOT EXISTS book_languages (
            book_id INTEGER,
            language_id INTEGER,
            PRIMARY KEY (book_id, language_id),
            FOREIGN KEY (book_id) REFERENCES books(id),
            FOREIGN KEY (language_id) REFERENCES languages(id)
        );
        CREATE TABLE IF NOT EXISTS book_purposes (
            book_id INTEGER,
            purpose_id INTEGER,
            PRIMARY KEY (book_id, purpose_id),
            FOREIGN KEY (book_id) REFERENCES books(id),
            FOREIGN KEY (purpose_id) REFERENCES purposes(id)
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS user_weights (
            user_id INTEGER PRIMARY KEY,
            genre INTEGER DEFAULT 1,
            language INTEGER DEFAULT 1,
            volume INTEGER DEFAULT 1,
            complexity INTEGER DEFAULT 1,
            purpose INTEGER DEFAULT 1,
            year INTEGER DEFAULT 1,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS user_genres (
            user_id INTEGER,
            genre_id INTEGER,
            PRIMARY KEY (user_id, genre_id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (genre_id) REFERENCES genres(id)
        );
        CREATE TABLE IF NOT EXISTS user_languages (
            user_id INTEGER,
            language_id INTEGER,
            PRIMARY KEY (user_id, language_id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (language_id) REFERENCES languages(id)
        );
        CREATE TABLE IF NOT EXISTS user_purposes (
            user_id INTEGER,
            purpose_id INTEGER,
            PRIMARY KEY (user_id, purpose_id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (purpose_id) REFERENCES purposes(id)
        );
        CREATE TABLE IF NOT EXISTS last_selection (
            user_id INTEGER PRIMARY KEY,
            min_pages INTEGER DEFAULT 0,
            max_pages INTEGER DEFAULT 100000,
            target_complexity INTEGER DEFAULT 5,
            min_year INTEGER DEFAULT 0,
            max_year INTEGER DEFAULT 2100,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS favorites (
            user_id INTEGER,
            book_id INTEGER,
            added_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, book_id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (book_id) REFERENCES books(id)
        );
    """)

    conn.commit()
    conn.close()


def seed_data():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM genres")
    if cur.fetchone()[0] > 0:
        conn.close()
        return

    # Справочники
    cur.executemany("INSERT INTO genres (name) VALUES (?)",
                    [("фантастика",), ("детектив",), ("классика",), ("фэнтези",), ("антиутопия",)])
    cur.executemany("INSERT INTO languages (name) VALUES (?)",
                    [("русский",), ("английский",), ("французский",), ("немецкий",)])
    cur.executemany("INSERT INTO purposes (name) VALUES (?)",
                    [("развлечение",), ("литературное развитие",), ("эмоциональный отклик",), ("расширение кругозора",)])

    genres = {r["name"]: r["id"] for r in cur.execute("SELECT id, name FROM genres")}
    langs = {r["name"]: r["id"] for r in cur.execute("SELECT id, name FROM languages")}
    purps = {r["name"]: r["id"] for r in cur.execute("SELECT id, name FROM purposes")}

    books_data = [
        ("Война и мир", "Л. Н. Толстой", 1225, 9, 1869,
         ["классика"], ["русский"], ["литературное развитие", "расширение кругозора"]),
        ("Преступление и наказание", "Ф. М. Достоевский", 480, 8, 1866,
         ["классика", "детектив"], ["русский"], ["литературное развитие", "эмоциональный отклик"]),
        ("Мастер и Маргарита", "М. А. Булгаков", 480, 7, 1967,
         ["классика", "фантастика"], ["русский"], ["литературное развитие", "эмоциональный отклик"]),
        ("Дюна", "Ф. Герберт", 600, 7, 1965,
         ["фантастика"], ["английский"], ["развлечение", "расширение кругозора"]),
        ("1984", "Дж. Оруэлл", 320, 6, 1949,
         ["антиутопия", "фантастика"], ["английский"], ["расширение кругозора", "эмоциональный отклик"]),
        ("Мёртвые души", "Н. В. Гоголь", 350, 7, 1842,
         ["классика"], ["русский"], ["литературное развитие", "развлечение"]),
    ]

    for title, author, pages, complexity, year, g_list, l_list, p_list in books_data:
        cur.execute(
            "INSERT INTO books (title, author, pages, complexity, year) VALUES (?, ?, ?, ?, ?)",
            (title, author, pages, complexity, year)
        )
        book_id = cur.lastrowid
        for g in g_list:
            cur.execute("INSERT INTO book_genres (book_id, genre_id) VALUES (?, ?)", (book_id, genres[g]))
        for l in l_list:
            cur.execute("INSERT INTO book_languages (book_id, language_id) VALUES (?, ?)", (book_id, langs[l]))
        for p in p_list:
            cur.execute("INSERT INTO book_purposes (book_id, purpose_id) VALUES (?, ?)", (book_id, purps[p]))

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    seed_data()
    print("База данных создана и заполнена.")
