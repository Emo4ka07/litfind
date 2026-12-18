"""
Реализация метода PROMETHEE для ранжирования книг.
"""


def preference(diff):
    """
    Обычная функция предпочтения:
    если разница > 0, предпочтение = 1, иначе 0.
    diff — разница между оценками двух книг по одному критерию.
    """
    return 1.0 if diff > 0 else 0.0


def compute_promethee(books, weights, criteria):
    """
    books: список словарей, каждый словарь — книга.
           Ключи должны совпадать с именами критериев.
    weights: словарь {имя критерия: вес}.
    criteria: список имён критериев (порядок не важен).

    Возвращает список кортежей (id книги, чистый поток),
    отсортированный по убыванию чистого потока.
    """
    n = len(books)
    if n == 0:
        return []

    # Матрица индексов предпочтения pi[i][k]
    pi = [[0.0] * n for _ in range(n)]

    total_weight = sum(weights[c] for c in criteria)
    if total_weight == 0:
        total_weight = 1.0

    for i in range(n):
        for k in range(n):
            if i == k:
                continue
            s = 0.0
            for c in criteria:
                diff = books[i][c] - books[k][c]
                s += weights[c] * preference(diff)
            pi[i][k] = s / total_weight

    # Положительный и отрицательный потоки
    phi_plus = [0.0] * n
    phi_minus = [0.0] * n

    for i in range(n):
        phi_plus[i] = sum(pi[i][k] for k in range(n) if k != i) / (n - 1)
        phi_minus[i] = sum(pi[k][i] for k in range(n) if k != i) / (n - 1)

    # Чистый поток
    result = []
    for i in range(n):
        phi = phi_plus[i] - phi_minus[i]
        result.append((books[i]["id"], phi))

    result.sort(key=lambda x: x[1], reverse=True)
    return result


if __name__ == "__main__":
    # Тестовые данные: 6 книг, 6 критериев
    # Все значения — числа (чем больше, тем лучше)
    criteria = ["genre", "language", "volume", "complexity", "purpose", "year"]

    books = [
        {"id": 1, "genre": 3, "language": 5, "volume": 5, "complexity": 5, "purpose": 4, "year": 2},
        {"id": 2, "genre": 4, "language": 5, "volume": 4, "complexity": 4, "purpose": 5, "year": 2},
        {"id": 3, "genre": 5, "language": 5, "volume": 4, "complexity": 4, "purpose": 4, "year": 3},
        {"id": 4, "genre": 4, "language": 2, "volume": 5, "complexity": 4, "purpose": 3, "year": 4},
        {"id": 5, "genre": 5, "language": 2, "volume": 3, "complexity": 3, "purpose": 5, "year": 3},
        {"id": 6, "genre": 3, "language": 5, "volume": 4, "complexity": 4, "purpose": 3, "year": 2},
    ]

    # Веса критериев (задаются пользователем)
    weights = {
        "genre": 1,
        "language": 5,     # хотим российскую классику
        "volume": 2,
        "complexity": 2,
        "purpose": 3,
        "year": 4,         # хотим дореволюционную
    }

    ranking = compute_promethee(books, weights, criteria)

    print("Ранжирование книг:")
    for i, (book_id, phi) in enumerate(ranking, 1):
        print(f"{i}. ID {book_id} — {phi:.4f}")
