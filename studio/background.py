"""Opt-in S1-mini runner. Core files and the ordinary API runner stay unchanged."""
from collections import OrderedDict
import hashlib
import os
import runpy
import time


class ReferenceCache:
    """Small process-local cache keyed by both audio and transcript."""
    def __init__(self, limit=8):
        self.limit = limit
        self.entries = OrderedDict()

    def load(self, references, use_cache, encode):
        tokens, texts = [], []
        for ref in references:
            key = (hashlib.sha256(ref.audio).digest(), ref.text)
            if use_cache == 'on' and key in self.entries:
                token = self.entries[key]
                self.entries.move_to_end(key)
            else:
                token = encode(ref.audio)
                if use_cache == 'on':
                    self.entries[key] = token
                    self.entries.move_to_end(key)
                    while len(self.entries) > self.limit:
                        self.entries.popitem(last=False)
            tokens.append(token)
            texts.append(ref.text)
        return tokens, texts


def paced(decode, duty, synchronize, clock=time.monotonic, sleep=time.sleep):
    if not 0 < duty <= 1:
        raise ValueError('duty must be in (0, 1]')
    def generate(*args, **kwargs):
        started = clock()
        result = decode(*args, **kwargs)
        synchronize()
        # Cap the delay after a cold compilation. This is not a hard GPU quota.
        sleep(min(clock() - started, .2) * (1 / duty - 1))
        return result
    return generate


def main():
    os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:4])
    os.nice(10)
    import torch
    torch.set_num_threads(2)
    torch.set_num_interop_threads(2)
    from fish_speech.models.text2semantic import inference
    from fish_speech.inference_engine.reference_loader import ReferenceLoader
    original_init = inference.init_model

    def initialize(*args, **kwargs):
        model, decode = original_init(*args, **kwargs)
        return model, paced(decode, .45, torch.cuda.synchronize)

    def load_by_hash(loader, references, use_cache):
        if not hasattr(loader, '_studio_reference_cache'):
            loader._studio_reference_cache = ReferenceCache()
        return loader._studio_reference_cache.load(
            references, use_cache,
            lambda audio: loader.encode_reference(reference_audio=audio, enable_reference_audio=True),
        )

    inference.init_model = initialize
    ReferenceLoader.load_by_hash = load_by_hash
    print('Perfil experimental: compilación, prioridad reducida y duty 45 %. No es un techo de GPU.', flush=True)
    runpy.run_module('tools.api_server', run_name='__main__')


if __name__ == '__main__':
    main()
