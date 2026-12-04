"""Local template recognizer for a small set of Mandarin teaching phrases."""
from functools import lru_cache
from array import array
import math
from pathlib import Path
import sys
from time import perf_counter
import wave


PHRASES = {
    'wake': '你好客服',
    'warranty': '如何查询产品保修期限',
    'manual': '如何下载产品使用说明书',
    'repair': '如何查看维修进度',
    'serial': '在哪里查看产品序列号',
    'weather': '今天的天气怎么样',
}
WINDOW = 320
FREQUENCIES = (220, 280, 355, 450, 565, 710, 890, 1120, 1410, 1775, 2230, 2805, 3500, 4400, 5500)
COEFFICIENTS = tuple(2 * math.cos(2 * math.pi * frequency / 16000) for frequency in FREQUENCIES)
TAPER = tuple(.5 - .5 * math.cos(2 * math.pi * i / (WINDOW - 1)) for i in range(WINDOW))
MIN_SCORE = .70


def features(signal):
    frames = [signal[index:index+WINDOW] for index in range(0, len(signal) - WINDOW + 1, WINDOW)]
    if len(frames) < 3:
        return []
    levels = [math.sqrt(sum(sample * sample for sample in frame) / WINDOW) for frame in frames]
    floor = sorted(levels)[len(levels) // 5]
    active = [i for i, level in enumerate(levels) if level >= max(140, floor * 1.6, max(levels) * .09)]
    if len(active) < 3:
        return []
    vectors = []
    for frame in frames[max(0, active[0]-2):active[-1]+3]:
        preemphasis = (frame[0], *(b - .94 * a for a, b in zip(frame, frame[1:])))
        weighted = [value * weight for value, weight in zip(preemphasis, TAPER)]
        bands = []
        for coefficient in COEFFICIENTS:
            last = previous = 0
            for value in weighted:
                last, previous = value + coefficient * last - previous, last
            energy = max(0, last * last + previous * previous - coefficient * last * previous)
            bands.append(math.log1p(energy))
        mean = sum(bands) / len(bands)
        centered = [value - mean for value in bands]
        scale = math.sqrt(sum(value * value for value in centered)) or 1
        vectors.append(tuple(value / scale for value in centered))
    return vectors


def similarity(left, right):
    if not left or not right or not .42 <= len(left) / len(right) <= 2.4:
        return 0.0
    width = max(8, round(len(right) * .26))
    previous = [0.] + [math.inf] * len(right)
    for i, frame in enumerate(left, 1):
        current = [math.inf] * (len(right) + 1)
        center = i * len(right) / len(left)
        for j in range(max(1, round(center)-width), min(len(right), round(center)+width)+1):
            distance = max(0., 1 - sum(a * b for a, b in zip(frame, right[j-1])))
            current[j] = min(previous[j-1] + 2 * distance, previous[j] + distance + .03,
                             current[j-1] + distance + .03)
        previous = current
    # Scale dynamic time warping cost to an interpretable similarity, not a probability.
    return max(0., 1 - previous[-1] / (len(left) + len(right)))


@lru_cache(maxsize=1)
def reference_bank(folder):
    bank = {key: [] for key in PHRASES}
    for key in bank:
        for path in sorted(Path(folder).glob(key + '-*.wav')):
            with wave.open(str(path), 'rb') as wav:
                if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (16000, 1, 2):
                    raise ValueError('教学短语模板应为 16 kHz、16 位、单声道 WAV。')
                signal = array('h')
                signal.frombytes(wav.readframes(wav.getnframes()))
                if sys.byteorder != 'little':
                    signal.byteswap()
            bank[key].append(features(signal))
    return bank


def recognize(signal, folder, keyword_only=False):
    start = perf_counter()
    vector = features(signal)
    bank = reference_bank(str(folder))
    keys = ['wake'] if keyword_only else [key for key in PHRASES if key != 'wake']
    scores = {key: max((similarity(vector, template) for template in bank[key]), default=0.) for key in keys}
    best = max(scores, key=scores.get)
    score = scores[best]
    accepted = score >= MIN_SCORE
    return {'text': PHRASES[best] if accepted else '', 'elapsed_ms': round((perf_counter()-start)*1000, 2),
            'similarity': round(score, 4), 'min_similarity': MIN_SCORE, 'engine': '离线短语识别',
            'words': [], 'supported_phrases': [PHRASES[key] for key in keys]}
