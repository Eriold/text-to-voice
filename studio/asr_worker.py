"""Run only in the isolated ASR environment, using CPU rather than TTS VRAM."""
import json
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

CATALOG = json.loads((Path(__file__).with_name('emotions.json')).read_text(encoding='utf-8'))
TAGS = {tag for group in CATALOG for tag, _ in group['items']}


def normalize(text):
    from num2words import num2words
    text = text.lower()
    text = re.sub(r'\(([^()]*)\)', lambda m: '' if m[1] in TAGS else m[0], text)
    text = re.sub(r'\b(\d+(?:[.,]\d+)?)\s*kg\b', r'\1 kilogramos', text)
    text = re.sub(r'\b(\d+(?:[.,]\d+)?)\s*m\b', r'\1 metros', text)
    text = re.sub(r'\bc\s*1\b', 'ce uno', text)
    text = re.sub(r'\bskin\s+care\b', 'skincare', text)
    def number(match):
        integer, *decimal = re.split(r'[.,]', match.group())
        value = num2words(int(integer), lang='es')
        if decimal:
            fraction = decimal[0]
            value += ' coma ' + (' '.join(num2words(int(n), lang='es') for n in fraction)
                                if fraction.startswith('0') else num2words(int(fraction), lang='es'))
        return value
    text = re.sub(r'-?\d+(?:[.,]\d+)?', number, text)
    text = ''.join(c for c in unicodedata.normalize('NFD', text) if not unicodedata.combining(c))
    return re.findall(r'\w+', text)


def compare(expected, actual):
    a, b = normalize(expected), normalize(actual)
    differences = [{'op': op, 'expected': ' '.join(a[i:j]), 'actual': ' '.join(b[k:l])}
                   for op, i, j, k, l in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != 'equal']
    return {'matched': bool(a) and not differences, 'transcript': actual, 'differences': differences}


def main():
    from faster_whisper import WhisperModel
    model = WhisperModel('large-v3-turbo', device='cpu', compute_type='int8', cpu_threads=4, download_root=sys.argv[1])
    for line in sys.stdin:
        request = {}
        try:
            request = json.loads(line)
            # No expected text is provided as an ASR prompt or hotword.
            segments, _ = model.transcribe(request['path'], language='es', beam_size=5,
                                            condition_on_previous_text=False, vad_filter=False, temperature=0)
            actual = ' '.join(segment.text.strip() for segment in segments)
            result = compare(request['text'], actual)
        except Exception as exc:
            result = {'error': str(exc)}
        print(json.dumps({'id': request.get('id'), **result}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
