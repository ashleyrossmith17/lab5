import re
import sqlite3
from dataclasses import dataclass


CYRILLIC_TO_LATIN = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
    "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
    "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "",
    "э": "e", "ю": "yu", "я": "ya",
}


@dataclass(frozen=True)
class SimilarMatch:
    name: str
    score: float
    distance: int
    fragment: str


def normalize(text: str) -> str:
    """Приводит строку к единому виду для сравнения."""
    text = text.lower().replace("ё", "е").strip()
    text = re.sub(r"[^a-zа-я0-9]+", " ", text, flags=re.IGNORECASE)
    return " ".join(text.split())


def transliterate(text: str) -> str:
    """Переводит русские буквы в латиницу, не меняя уже латинские символы."""
    return "".join(CYRILLIC_TO_LATIN.get(char, char) for char in normalize(text))


def text_variants(text: str) -> set[str]:
    """Возвращает нормализованный и транслитерированный варианты строки."""
    normalized = normalize(text)
    variants = {normalized}
    transliterated = transliterate(normalized)
    if transliterated:
        variants.add(transliterated)
    return {variant for variant in variants if variant}


def levenshtein_distance(first: str, second: str) -> int:
    """Вычисляет расстояние Левенштейна без сторонних библиотек."""
    if first == second:
        return 0
    if not first:
        return len(second)
    if not second:
        return len(first)

    if len(first) > len(second):
        first, second = second, first

    previous_row = list(range(len(first) + 1))
    for second_index, second_char in enumerate(second, start=1):
        current_row = [second_index]
        for first_index, first_char in enumerate(first, start=1):
            insertion = current_row[first_index - 1] + 1
            deletion = previous_row[first_index] + 1
            substitution = previous_row[first_index - 1] + (first_char != second_char)
            current_row.append(min(insertion, deletion, substitution))
        previous_row = current_row

    return previous_row[-1]


def similarity(first: str, second: str) -> tuple[float, int]:
    distance = levenshtein_distance(first, second)
    maximum_length = max(len(first), len(second), 1)
    return 1 - distance / maximum_length, distance


def create_test_db() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    cursor = connection.cursor()
    cursor.execute(
        """
        CREATE TABLE products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )
        """
    )

    products = [
        "Смартфон Apple iPhone 15 Pro",
        "Смартфон Apple iPhone 14",
        "Смартфон Samsung Galaxy S24 Ultra",
        "Смартфон Samsung Galaxy A54",
        "Ноутбук Apple MacBook Air 13 M2",
        "Ноутбук Apple MacBook Pro 16 M3",
        "Ноутбук ASUS ROG Strix G15",
        "Ноутбук Lenovo Legion 5",
        "Наушники Apple AirPods Pro 2",
        "Наушники Sony WH-1000XM5",
        "Умные часы Apple Watch Series 9",
        "Умные часы Samsung Galaxy Watch 6",
        "Планшет Apple iPad Air",
        "Планшет Samsung Galaxy Tab S9",
        "Игровая консоль Sony PlayStation 5",
        "Игровая консоль Xbox Series X",
        "Телевизор LG OLED 55",
        "Телевизор Samsung QLED 65",
        "Робот-пылесос Xiaomi Mi Robot Vacuum",
        "Электронная книга PocketBook 740",
        "Монитор Xiaomi Gaming Monitor G27i",
        "Клавиатура Logitech MX Keys",
        "Мышь Logitech G Pro X Superlight",
        "Фотоаппарат Canon EOS R50",
    ]

    cursor.executemany(
        "INSERT INTO products (name) VALUES (?)",
        [(product,) for product in products],
    )
    connection.commit()
    return connection


def best_fuzzy_score(query: str, product_name: str) -> SimilarMatch:
    query_variants = text_variants(query)
    name_variants = text_variants(product_name)

    candidates: set[str] = set(name_variants)
    for variant in name_variants:
        words = variant.split()
        candidates.update(words)
        # Добавляем пары соседних слов для запросов вида "iphone 15".
        candidates.update(
            " ".join(words[index:index + 2])
            for index in range(len(words) - 1)
        )

    best_score = -1.0
    best_distance = 10**9
    best_fragment = ""

    for query_variant in query_variants:
        for candidate in candidates:
            score, distance = similarity(query_variant, candidate)
            if score > best_score or (score == best_score and distance < best_distance):
                best_score = score
                best_distance = distance
                best_fragment = candidate

    return SimilarMatch(product_name, best_score, best_distance, best_fragment)


def search_products(
    connection: sqlite3.Connection,
    query: str,
    similarity_threshold: float = 0.70,
) -> tuple[list[str], list[str], list[SimilarMatch]]:
    normalized_query = normalize(query)
    if not normalized_query:
        return [], [], []

    cursor = connection.cursor()
    cursor.execute("SELECT name FROM products ORDER BY name")
    product_names = [row[0] for row in cursor.fetchall()]
    query_variants = text_variants(query)

    # Сначала проверяем точное совпадение. Если оно есть, не засоряем выдачу.
    exact_matches = [
        product_name
        for product_name in product_names
        if query_variants & text_variants(product_name)
    ]
    if exact_matches:
        return exact_matches, [], []

    # Затем ищем вхождение запроса в название товара.
    partial_matches = []
    for product_name in product_names:
        name_variants = text_variants(product_name)
        if any(
            query_variant in name_variant
            for query_variant in query_variants
            for name_variant in name_variants
        ):
            partial_matches.append(product_name)

    if partial_matches:
        return [], partial_matches, []

    # Если точных и частичных совпадений нет, выполняем нечеткий поиск.
    similar_matches: list[SimilarMatch] = []
    query_has_cyrillic = bool(re.search(r"[а-я]", normalized_query))

    for product_name in product_names:
        fuzzy_match = best_fuzzy_score(query, product_name)

        # Для запроса кириллицей и латинского названия допускаем более низкий
        # порог: после транслитерации "макбук" -> "makbuk", а MacBook -> "macbook".
        # Расстояние равно 3, сходство примерно 57%, поэтому товар будет найден.
        product_has_latin = bool(re.search(r"[a-z]", normalize(product_name)))
        threshold = 0.55 if query_has_cyrillic and product_has_latin else similarity_threshold

        if len(normalized_query) >= 3 and fuzzy_match.score >= threshold:
            similar_matches.append(fuzzy_match)

    similar_matches.sort(key=lambda item: (-item.score, item.distance, item.name))
    return [], [], similar_matches[:10]


def print_results(
    exact_matches: list[str],
    partial_matches: list[str],
    similar_matches: list[SimilarMatch],
) -> None:
    print("\nРезультаты поиска")
    print("=" * 60)

    if exact_matches:
        print("Точные совпадения:")
        for item in exact_matches:
            print(f"  - {item}")

    if partial_matches:
        print("\nЧастичные совпадения:")
        for item in partial_matches:
            print(f"  - {item}")

    if similar_matches:
        print("\nПохожие названия:")
        for item in similar_matches:
            print(
                f"  - {item.name} "
                f"(сходство {item.score:.0%}, расстояние {item.distance})"
            )

    if not exact_matches and not partial_matches and not similar_matches:
        print("Совпадений не найдено.")

    print("=" * 60)


def main() -> None:
    connection = create_test_db()
    cursor = connection.cursor()
    cursor.execute("SELECT COUNT(*) FROM products")
    product_count = cursor.fetchone()[0]

    print(f"База данных создана. Загружено товаров: {product_count}.")
    print("Для завершения введите: выход, exit или q.")

    try:
        while True:
            query = input("\nВведите название товара: ").strip()

            if query.lower() in {"выход", "exit", "q"}:
                print("Программа завершена.")
                break

            if not query:
                print("Запрос не должен быть пустым.")
                continue

            exact, partial, similar = search_products(connection, query)
            print_results(exact, partial, similar)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
