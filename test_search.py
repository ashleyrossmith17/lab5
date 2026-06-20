import unittest

from main import create_test_db, search_products


class ProductSearchTests(unittest.TestCase):
    def setUp(self):
        self.connection = create_test_db()

    def tearDown(self):
        self.connection.close()

    def test_exact_match(self):
        exact, partial, similar = search_products(
            self.connection, "Смартфон Apple iPhone 15 Pro"
        )
        self.assertEqual(exact, ["Смартфон Apple iPhone 15 Pro"])
        self.assertFalse(partial)
        self.assertFalse(similar)

    def test_partial_match(self):
        exact, partial, similar = search_products(self.connection, "Samsung")
        self.assertFalse(exact)
        self.assertGreaterEqual(len(partial), 5)
        self.assertFalse(similar)

    def test_typo(self):
        exact, partial, similar = search_products(self.connection, "galxy")
        self.assertFalse(exact)
        self.assertFalse(partial)
        self.assertTrue(any("Galaxy" in item.name for item in similar))

    def test_cyrillic_macbook_query(self):
        exact, partial, similar = search_products(self.connection, "макбук")
        self.assertFalse(exact)
        self.assertFalse(partial)
        self.assertEqual(len(similar), 2)
        self.assertTrue(all("MacBook" in item.name for item in similar))

    def test_no_match(self):
        exact, partial, similar = search_products(self.connection, "кирпич")
        self.assertFalse(exact)
        self.assertFalse(partial)
        self.assertFalse(similar)


if __name__ == "__main__":
    unittest.main()
