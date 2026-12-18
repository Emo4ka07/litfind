"""
Скрипт для добавления новых книг в существующую базу.
Запуск: python add_books.py
"""

import database

def add_book(conn, title, author, pages, complexity, year, genres, languages, purposes):
    """Добавляет книгу со связями. Не дублирует, если такое название уже есть."""
    
    # Проверка на дубликат
    existing = conn.execute("SELECT id FROM books WHERE title = ?", (title,)).fetchone()
    if existing:
        print(f"  Пропущено (уже есть): {title}")
        return existing["id"]
    
    # Добавляем книгу
    cur = conn.execute(
        "INSERT INTO books (title, author, pages, complexity, year) VALUES (?, ?, ?, ?, ?)",
        (title, author, pages, complexity, year)
    )
    book_id = cur.lastrowid
    
    # Связи с жанрами (создаём справочник, если нужно)
    for g_name in genres:
        conn.execute("INSERT OR IGNORE INTO genres (name) VALUES (?)", (g_name,))
        g_id = conn.execute("SELECT id FROM genres WHERE name = ?", (g_name,)).fetchone()["id"]
        conn.execute("INSERT OR IGNORE INTO book_genres (book_id, genre_id) VALUES (?, ?)", (book_id, g_id))
    
    # Связи с языками
    for l_name in languages:
        conn.execute("INSERT OR IGNORE INTO languages (name) VALUES (?)", (l_name,))
        l_id = conn.execute("SELECT id FROM languages WHERE name = ?", (l_name,)).fetchone()["id"]
        conn.execute("INSERT OR IGNORE INTO book_languages (book_id, language_id) VALUES (?, ?)", (book_id, l_id))
    
    # Связи с целями
    for p_name in purposes:
        conn.execute("INSERT OR IGNORE INTO purposes (name) VALUES (?)", (p_name,))
        p_id = conn.execute("SELECT id FROM purposes WHERE name = ?", (p_name,)).fetchone()["id"]
        conn.execute("INSERT OR IGNORE INTO book_purposes (book_id, purpose_id) VALUES (?, ?)", (book_id, p_id))
    
    print(f"  Добавлено: {title}")
    return book_id


if __name__ == "__main__":
    conn = database.get_connection()
    
    new_books = [
        # (название, автор, страниц, сложность, год, [жанры], [языки], [цели])
        ("Анна Каренина", "Л. Н. Толстой", 864, 7, 1877,
         ["классика"], ["русский"], ["литературное развитие", "эмоциональный отклик"]),

	("Записки из мертвого дома", "Ф. М. Достоевский", 352, 7, 1861,
         ["классика"], ["русский"], ["литературное развитие", "эмоциональный отклик"]),

	("Бесы", "Ф. М. Достоевский", 608, 6, 1873,
         ["классика", "роман"], ["русский"], ["литературное развитие", "эмоциональный отклик"]),
        
        ("Евгений Онегин", "А. С. Пушкин", 224, 6, 1831,
         ["классика", "детектив"], ["русский"], ["литературное развитие"]),
        
        ("Хроники Нарнии", "К. С. Льюис", 768, 3, 1950,
         ["фэнтези"], ["английский"], ["развлечение"]),
        
        ("Чума", "А. Камю", 232, 7, 1947,
         ["философия", "роман"], ["французский"], ["эмоциональный отклик", "расширение кругозора"]),

	("Миф о Сизифе", "А. Камю", 87, 9, 1942,
         ["философия"], ["французский"], ["эмоциональный отклик", "расширение кругозора"]),

	("Ночь в Лиссабоне", "Э. М. Ремарк", 315, 6, 1962,
         ["роман"], ["немецкий"], ["эмоциональный отклик", "расширение кругозора"]),

	("На западном фронте без перемен", "Э. М. Ремарк", 230, 7, 1929,
         ["роман"], ["немецкий"], ["эмоциональный отклик", "расширение кругозора"]),
        
        ("Маленький принц", "А. де Сент-Экзюпери", 96, 2, 1943,
         ["классика", "фэнтези"], ["французский"], ["развлечение", "эмоциональный отклик"]),
    ]
    
    print("Добавление книг...")
    for book_data in new_books:
        add_book(conn, *book_data)
    
    conn.commit()
    conn.close()
    print("Готово.")