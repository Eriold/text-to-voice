import io
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from studio.server.domain import chunks_for, estimate


class NarrationTests(unittest.TestCase):
    def test_newlines_survive_preview_and_have_distinct_pauses(self):
        from studio.server.domain import preview_parts, pause_after_ms
        text = '(sad) Primera línea\r\nSegunda línea\r\n\r\nTercer párrafo'
        content, _ = preview_parts(text)
        self.assertEqual(content, text.replace('\r\n', '\n'))
        chunks = chunks_for(content)
        self.assertEqual(chunks, ['(sad) Primera línea\n', 'Segunda línea\n\n', 'Tercer párrafo'])
        self.assertEqual(pause_after_ms(chunks[0]), 220)
        self.assertEqual(pause_after_ms(chunks[1]), 350)

    def test_emotion_continues_within_line_but_resets_on_newline(self):
        chunks = chunks_for('(whispering) Primera frase. Segunda frase.\nTercera frase.')
        self.assertEqual(chunks, ['(whispering) Primera frase.', '(whispering) Segunda frase.\n', 'Tercera frase.'])

    def test_style_changes_replace_emotion_and_keep_tone_without_repeating_sounds(self):
        text = '(sad) (soft tone) Primera frase. (serious) Otra frase. (laughing) Ha, ha. Final.'
        chunks = chunks_for(text)
        self.assertNotIn('(sad)', chunks[-1])
        self.assertIn('(serious)', chunks[-1])
        self.assertIn('(soft tone)', chunks[-1])
        self.assertNotIn('(laughing)', chunks[-1])
        self.assertEqual(chunks_for('Primera\n \nSegunda'), ['Primera\n\n', 'Segunda'])

    def test_multiword_tags_are_indivisible_and_not_generated_alone(self):
        text = 'palabra ' * 15 + '(in a hurry tone) ' + 'otra ' * 25
        chunks = chunks_for(text)
        self.assertTrue(any('(in a hurry tone)' in c for c in chunks))
        self.assertTrue(all(c.count('(') == c.count(')') for c in chunks))
        standalone = chunks_for('(whispering)\nUna frase para narrar.')
        self.assertEqual(standalone, ['(whispering) Una frase para narrar.'])

    def test_sound_event_on_its_own_last_line_is_not_lost(self):
        self.assertEqual(chunks_for('Hola.\n(laughing)'), ['Hola.\n', '(laughing)'])

    def test_long_enumeration_keeps_context_and_all_words(self):
        text = ('También tiene bastante interés por la estética: maquillaje, cabello, '
                'skincare, tratamientos faciales y cómo diferentes colores o estilos '
                'pueden favorecer sus facciones.')
        chunks = chunks_for(text)
        self.assertEqual(' '.join(chunks), text)
        self.assertLessEqual(len(chunks), 2)
        self.assertTrue(all(len(c.split()) >= 5 for c in chunks))
        self.assertTrue(all(len(c) <= 160 for c in chunks))

    def test_unpunctuated_text_preserves_words_and_avoids_tiny_tail(self):
        text = ' '.join(['palabra'] * 43)
        chunks = chunks_for(text)
        self.assertEqual(' '.join(chunks), text)
        self.assertTrue(all(len(c) <= 160 for c in chunks))
        self.assertTrue(all(len(c.split()) >= 5 for c in chunks))

    def test_short_sentence_and_decimal_are_preserved(self):
        text = 'Mide 1,52 m. Tiene treinta años.'
        self.assertEqual(chunks_for(text), ['Mide 1,52 m.', 'Tiene treinta años.'])

    def test_punctuation_pauses_and_estimate_agree(self):
        from studio.server.domain import pause_after_ms
        self.assertLess(pause_after_ms('una lista,'), pause_after_ms('una frase.'))
        self.assertLess(pause_after_ms('continúa'), pause_after_ms('una frase.'))
        text = ' '.join(['palabra'] * 43)
        chunks = chunks_for(text)
        expected = len(text.split()) * .4 + sum(pause_after_ms(c) for c in chunks[:-1]) / 1000
        self.assertEqual(estimate(text)['seconds'], round(expected, 1))

    def test_audio_ramps_keep_samples_and_middle_intact(self):
        from studio.server.audio import write_narration_audio
        rate = 8000
        original = np.full((800, 2), .5, dtype=np.float32)
        stream = io.BytesIO()
        sf.write(stream, original, rate, format='WAV', subtype='PCM_16')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_narration_audio([stream.getvalue()] * 2, ['Lista,', 'Final.'], root / 'audio.wav', root / 'segments')
            result, result_rate = sf.read(root / 'audio.wav', always_2d=True)
            from studio.server.domain import pause_after_ms
            gap = int(rate * pause_after_ms('Lista,') / 1000)
            self.assertEqual(result_rate, rate)
            self.assertEqual(result.shape, (1600 + gap, 2))
            self.assertTrue(np.all(result[800:800+gap] == 0))
            self.assertTrue(np.all(result[[0, 799, 800+gap, -1]] == 0))
            np.testing.assert_array_equal(result[80:720], original[80:720])
            self.assertLess(np.max(np.abs(np.diff(result[:, 0]))), .02)
            self.assertEqual((root / 'segments/0001.wav').read_bytes(), stream.getvalue())


if __name__ == '__main__':
    unittest.main()
