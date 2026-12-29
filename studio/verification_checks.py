"""Run with studio/.data/asr-venv/bin/python -m studio.verification_checks."""
import unittest
from studio.asr_worker import compare


class NormalizationTests(unittest.TestCase):
    def test_numbers_units_and_orthography(self):
        self.assertTrue(compare('Mide 1,52 m y pesa 49 kg.', 'Mide uno coma cincuenta y dos metros y pesa cuarenta y nueve kilogramos.')['matched'])
        self.assertTrue(compare('(soft tone) Tiene nivel C1 y usa skincare.', 'Tiene nivel ce uno y usa skin care.')['matched'])

    def test_never_hides_missing_words_or_changed_names(self):
        self.assertFalse(compare('Cambios que corresponden a ella.', 'Cambios.')['matched'])
        self.assertFalse(compare('Danila Yamile', 'Daniela Yamile')['matched'])
        self.assertFalse(compare('Mide 1,05 m.', 'Mide uno coma cinco metros.')['matched'])
        self.assertFalse(compare('Hola (amiga).', 'Hola.')['matched'])
        self.assertFalse(compare('(laughing)', '')['matched'])
        self.assertFalse(compare('La temperatura es -5.', 'La temperatura es 5.')['matched'])


if __name__ == '__main__':
    unittest.main()
