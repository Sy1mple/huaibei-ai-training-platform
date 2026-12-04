"""Offline FAQ retrieval, Mandarin speech and PCM processing for task 9."""
import argparse
from array import array
from collections import Counter
from contextlib import nullcontext
import ctypes
from functools import lru_cache
import hashlib
from importlib.util import find_spec
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter
import unicodedata
import wave

import phrase_recognizer


RESOURCES = Path(__file__).resolve().parent / 'task09_resources'
SAMPLE_RATE = 16000
WAKE_WORD = '你好客服'
DEFAULT_THRESHOLD = .30
MAX_WAV = 1_450_000
MAX_SECONDS = 10
FAQ_ID = re.compile(r'[A-Z0-9][A-Z0-9-]{1,23}')
HANDOFF = '这条问题需要人工确认，请联系实训服务台。'
TTS_LOCK = Lock()
MODEL_LOCK = Lock()


class SpeechUnavailable(RuntimeError):
    pass


def compact(text):
    return ''.join(char for char in unicodedata.normalize('NFKC', text).casefold() if char.isalnum())


def terms(text):
    normalized = compact(text)
    return Counter(a + b for a, b in zip(normalized, normalized[1:]))


def clean_text(value, label, maximum, optional=False):
    if not isinstance(value, str) or len(value) > maximum or '\x00' in value:
        raise ValueError(f'{label}须为不超过 {maximum} 字的文本。')
    value = value.strip()
    if not value and not optional:
        raise ValueError(f'请填写{label}。')
    return value


def faq_entry(row):
    if not isinstance(row, dict):
        raise ValueError('每条 FAQ 应是一个对象。')
    code = clean_text(row.get('id'), 'FAQ 编号', 24)
    if not FAQ_ID.fullmatch(code):
        raise ValueError('FAQ 编号须由 2–24 位大写字母、数字或短横线组成，首位为字母或数字。')
    question = clean_text(row.get('question'), '标准问句', 150)
    if len(compact(question)) < 2:
        raise ValueError('标准问句至少需要两个有效字符。')
    answer = clean_text(row.get('answer'), '答复', 500)
    aliases = row.get('aliases', [])
    if not isinstance(aliases, list) or len(aliases) > 8:
        raise ValueError('每条 FAQ 最多 8 个同义问句。')
    aliases = [clean_text(item, '同义问句', 150) for item in aliases]
    if any(len(compact(item)) < 2 for item in aliases):
        raise ValueError('同义问句至少需要两个有效字符。')
    return {'id': code, 'question': question, 'answer': answer, 'aliases': aliases}


def validate_knowledge(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 80:
        raise ValueError('知识库需要 1–80 条 FAQ。')
    entries = [faq_entry(row) for row in rows]
    if len({row['id'] for row in entries}) != len(entries):
        raise ValueError('FAQ 编号重复。')
    prompts = [compact(prompt) for row in entries for prompt in [row['question'], *row['aliases']]]
    if len(set(prompts)) != len(prompts):
        raise ValueError('标准问句和同义问句须唯一。')
    return entries


def version(rows):
    encoded = json.dumps(rows, ensure_ascii=False, sort_keys=True).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def threshold(value):
    if type(value) not in (int, float) or not .05 <= value <= 1:
        raise ValueError('匹配阈值须在 0.05–1.00 之间。')
    return float(value)


def rank(rows, question, minimum=DEFAULT_THRESHOLD):
    question = clean_text(question, '问题', 240)
    if not compact(question):
        raise ValueError('问题至少需要一个有效字符。')
    minimum = threshold(minimum)
    start = perf_counter()
    documents = [(row['id'], prompt, terms(prompt)) for row in rows for prompt in [row['question'], *row['aliases']]]
    frequency = Counter(token for _, _, doc in documents for token in doc)

    def unit_vector(bag):
        weights = {token: value * (math.log((len(documents) + 1) / (frequency[token] + 1)) + 1)
                   for token, value in bag.items()}
        norm = math.sqrt(sum(value * value for value in weights.values())) or 1
        return {token: value / norm for token, value in weights.items()}

    query = unit_vector(terms(question))
    best = {}
    for code, prompt, words in documents:
        score = sum(query.get(token, 0.0) * weight for token, weight in unit_vector(words).items())
        if code not in best or score > best[code]['score']:
            best[code] = {'id': code, 'question': prompt, 'score': min(1.0, score)}
    candidates = sorted(best.values(), key=lambda row: (-row['score'], row['id']))[:3]
    top = candidates[0]
    selected = next((row for row in rows if row['id'] == top['id']), None) if top['score'] + 1e-12 >= minimum else None
    return {'question': question, 'status': 'answer' if selected else 'handoff',
            'faq_id': selected['id'] if selected else None, 'score': round(top['score'], 4),
            'answer': selected['answer'] if selected else HANDOFF, 'threshold': minimum,
            'knowledge_version': version(rows), 'candidates': [{**row, 'score': round(row['score'], 4)} for row in candidates],
            'elapsed_ms': round((perf_counter() - start) * 1000, 2)}


def cer(reference, recognized):
    expected, actual = compact(reference), compact(recognized)
    if not expected:
        return None
    costs = list(range(len(actual) + 1))
    for index, target in enumerate(expected, 1):
        updated = [index]
        for column, heard in enumerate(actual, 1):
            updated.append(min(updated[-1] + 1, costs[column] + 1, costs[column - 1] + (target != heard)))
        costs = updated
    return {'edits': costs[-1], 'characters': len(expected), 'rate': round(costs[-1] / len(expected), 4)}


def audio_values(data):
    if len(data) > MAX_WAV:
        raise ValueError('WAV 文件超过 1.45 MB，请使用短录音。')
    try:
        with wave.open(io.BytesIO(data), 'rb') as wav:
            channels, width, rate, frames = wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()
            if wav.getcomptype() != 'NONE' or width != 2 or channels not in (1, 2) or not 8000 <= rate <= 48000:
                raise ValueError('请使用 8–48 kHz、单或双声道、16 位 PCM WAV。')
            if not 0 < frames <= rate * MAX_SECONDS:
                raise ValueError('每段录音须在 10 秒以内且包含音频。')
            raw = wav.readframes(frames)
    except (wave.Error, EOFError) as error:
        raise ValueError('未能读取 PCM WAV，请先检查文件格式。') from error
    if len(raw) != frames * channels * width:
        raise ValueError('WAV 文件缺少采样数据。')
    signal = array('h')
    signal.frombytes(raw)
    if sys.byteorder != 'little':
        signal.byteswap()
    mono = signal if channels == 1 else [(left + right) // 2 for left, right in zip(signal[::2], signal[1::2])]
    return mono, {'channels': channels, 'sample_rate': rate, 'frames': frames,
                  'duration': round(frames / rate, 3), 'sha256': hashlib.sha256(data).hexdigest()}


def resample(signal, source_rate):
    if source_rate == SAMPLE_RATE:
        return signal
    ratio = source_rate / SAMPLE_RATE
    output = []
    for index in range(max(1, round(len(signal) / ratio))):
        start = index * ratio
        left = min(int(start), len(signal) - 1)
        if ratio > 1:
            end = min(len(signal), start + ratio)
            if end > start:
                weighted = sum(signal[j] * (min(j + 1, end) - max(j, start))
                               for j in range(left, math.ceil(end)))
                output.append(round(weighted / (end - start)))
                continue
        right = min(left + 1, len(signal) - 1)
        output.append(round(signal[left] + (signal[right] - signal[left]) * (start - int(start))))
    return output


def pcm(signal):
    values = array('h', (max(-32768, min(32767, int(value))) for value in signal))
    if sys.byteorder != 'little':
        values.byteswap()
    return values.tobytes()


def wav_bytes(signal):
    return pack_wav(pcm(signal), SAMPLE_RATE)


def pack_wav(data, rate):
    output = io.BytesIO()
    with wave.open(output, 'wb') as wav:
        wav.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        wav.writeframes(data)
    return output.getvalue()


def rms(signal):
    return math.sqrt(sum(value * value for value in signal) / len(signal)) if len(signal) else 0


def audio_metadata(data):
    signal, meta = audio_values(data)
    size = max(1, math.ceil(len(signal) / 96))
    return {**meta, 'rms': round(rms(signal), 1),
            'envelope': [[round(min(block)/32768, 4), round(max(block)/32768, 4)]
                         for block in (signal[i:i+size] for i in range(0, len(signal), size))]}


def denoise(signal):
    # High-pass plus a soft gate estimated from the quietest 20 ms windows.
    high = []
    previous = filtered = 0
    for value in signal:
        filtered = .958 * (filtered + value - previous)
        high.append(filtered)
        previous = value
    blocks = [high[i:i+320] for i in range(0, len(high), 320)]
    levels = [rms(block) for block in blocks]
    floor = sorted(levels)[len(levels) // 5]
    boundary = max(20, 2.0 * floor)
    gain = 1
    output = []
    for block, level in zip(blocks, levels):
        target = max(.14, min(1, (level / boundary) ** 2))
        for sample in block:
            gain += .008 * (target - gain)
            output.append(sample * gain)
    return output, {'algorithm': 'highpass-soft-gate-v1', 'estimated_noise_rms': round(floor, 1),
                    'input_rms': round(rms(signal), 1), 'output_rms': round(rms(output), 1)}


def model_path():
    configured = os.environ.get('EDGE_LAB_VOSK_MODEL')
    return Path(configured).expanduser().resolve() if configured else RESOURCES / 'vosk-model-small-cn-0.22'


def speech_backend():
    path = model_path()
    if find_spec('vosk') is not None and (path / 'am' / 'final.mdl').is_file():
        return 'Vosk'
    folder = RESOURCES / 'templates'
    if all((folder / (key + '-a.wav')).is_file() for key in phrase_recognizer.PHRASES):
        return '离线短语识别'
    return None


def tts_backend():
    engine = shutil.which('espeak-ng') or shutil.which('espeak')
    if engine:
        return engine, 'espeak-ng' if Path(engine).stem == 'espeak-ng' else 'espeak'
    if find_spec('espeakng_loader') is not None:
        return 'library', 'eSpeak NG'
    if os.name == 'nt':
        powershell = shutil.which('powershell.exe')
        if powershell:
            return powershell, 'Windows SAPI'
    return None, None


def engine_status():
    model = model_path()
    backend = speech_backend()
    return {'asr_configured': bool(backend), 'tts': tts_backend()[1], 'capture': bool(shutil.which('arecord')),
            'system': platform.system(), 'machine': platform.machine(), 'node': platform.node(),
            'model': model.name if backend == 'Vosk' else 'DTW 教学短语库',
            'processing': 'local', 'asr_engine': backend,
            'phrases': [text for key, text in phrase_recognizer.PHRASES.items() if key != 'wake']
                       if backend == '离线短语识别' else []}


@lru_cache(maxsize=1)
def loaded_model(path):
    if not (Path(path) / 'am' / 'final.mdl').is_file():
        raise SpeechUnavailable('缺少本地中文模型，请按使用说明部署 Vosk 模型。')
    try:
        from vosk import Model, KaldiRecognizer, SetLogLevel
        SetLogLevel(-1)
        return Model(model_path=path), KaldiRecognizer
    except Exception as error:
        raise SpeechUnavailable('本机 Vosk 或模型无法载入，请核对平台、依赖和模型目录。') from error


def decode(signal, grammar=None):
    backend = speech_backend()
    if backend == '离线短语识别' and grammar is None:
        return phrase_recognizer.recognize(signal, RESOURCES / 'templates')
    with MODEL_LOCK:
        model, recognizer_type = loaded_model(str(model_path()))
    start = perf_counter()
    options = (json.dumps(grammar, ensure_ascii=False),) if grammar else ()
    engine = recognizer_type(model, SAMPLE_RATE, *options)
    engine.SetWords(True)
    data = pcm(signal)
    results = []
    for index in range(0, len(data), 8000):
        if engine.AcceptWaveform(data[index:index+8000]):
            results.append(json.loads(engine.Result()))
    results.append(json.loads(engine.FinalResult()))
    words = [word for result in results for word in result.get('result', [])]
    text = ' '.join(result.get('text', '') for result in results).strip()
    # Vosk inserts spaces between Chinese tokens.
    text = re.sub(r'(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])', '', text)
    return {'text': text, 'elapsed_ms': round((perf_counter() - start) * 1000, 2), 'words': words, 'engine': 'Vosk'}


def wake(signal):
    if speech_backend() == '离线短语识别':
        result = phrase_recognizer.recognize(signal, RESOURCES / 'templates', keyword_only=True)
        return {**result, 'detected': result['text'] == WAKE_WORD, 'phrase': WAKE_WORD,
                'confidence': result['similarity'], 'min_confidence': result['min_similarity'], 'metric': '相似度'}
    with MODEL_LOCK:
        model, _ = loaded_model(str(model_path()))
    tokens = ['你好', '客服']
    if any(model.vosk_model_find_word(token) < 0 for token in tokens):
        tokens = list(WAKE_WORD)
    if any(model.vosk_model_find_word(token) < 0 for token in tokens):
        raise SpeechUnavailable('配置的模型词表缺少教学唤醒词。')
    result = decode(signal, [' '.join(tokens), '[unk]'])
    words = result['words']
    confidence = min((word['conf'] for word in words), default=0)
    target = compact(result['text']) == WAKE_WORD
    return {**result, 'detected': target and confidence >= .6, 'confidence': round(confidence, 4),
            'min_confidence': .6, 'phrase': WAKE_WORD, 'metric': '置信度'}


SAPI_SCRIPT = '''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
  $voice = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'zh-CN' } | Select-Object -First 1
  if (-not $voice) { throw 'No offline Mandarin SAPI voice installed.' }
  $s.SelectVoice($voice.VoiceInfo.Name)
  $s.SetOutputToWaveFile($env:EDGE_LAB_TTS_WAV)
  $s.Speak([IO.File]::ReadAllText($env:EDGE_LAB_TTS_INPUT, [Text.Encoding]::UTF8))
} finally {
  $s.Dispose()
}
'''


TTS_CALLBACK = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.c_void_p)


@lru_cache(maxsize=1)
def load_espeak():
    from espeakng_loader import get_data_path, get_library_path

    library = Path(get_library_path())
    search = os.add_dll_directory(str(library.parent)) if os.name == 'nt' else nullcontext()
    with search:
        engine = ctypes.CDLL(str(library))
    engine.espeak_Initialize.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int)
    engine.espeak_SetVoiceByName.argtypes = (ctypes.c_char_p,)
    engine.espeak_SetParameter.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_int)
    engine.espeak_SetSynthCallback.argtypes = (TTS_CALLBACK,)
    engine.espeak_SetSynthCallback.restype = None
    engine.espeak_Synth.argtypes = (ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_int,
                                   ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p)
    rate = engine.espeak_Initialize(2, 0, os.fsencode(Path(get_data_path()).parent), 0x8000)
    if rate <= 0 or engine.espeak_SetVoiceByName(b'cmn'):
        raise SpeechUnavailable('eSpeak NG 未能载入普通话语音。')
    return engine, rate


def synthesize_espeak(text, speed=175, voice='cmn'):
    with TTS_LOCK:
        engine, rate = load_espeak()
        if engine.espeak_SetVoiceByName(voice.encode('ascii')) or engine.espeak_SetParameter(1, speed, 0):
            raise SpeechUnavailable('eSpeak NG 无法配置普通话语音。')
        chunks = []

        @TTS_CALLBACK
        def listen(buffer, count, _events):
            if buffer and count:
                chunks.append(ctypes.string_at(buffer, count * 2))
            return 0

        engine.espeak_SetSynthCallback(listen)
        data = text.encode('utf-8')
        try:
            status = engine.espeak_Synth(data, len(data) + 1, 0, 1, 0, 1 | 0x1000, None, None)
        finally:
            engine.espeak_SetSynthCallback(TTS_CALLBACK())
        if status or not chunks:
            raise SpeechUnavailable('eSpeak NG 没有生成普通话音频。')
        return pack_wav(b''.join(chunks), rate)


def synthesize(text):
    text = clean_text(text, '播报文本', 500)
    engine, label = tts_backend()
    if not engine:
        raise SpeechUnavailable('本机未找到离线中文播报引擎。')
    start = perf_counter()
    if engine == 'library':
        try:
            data = synthesize_espeak(text)
        except (OSError, RuntimeError) as error:
            raise SpeechUnavailable('eSpeak NG 播报组件无法运行。') from error
        return data, {'engine': label, 'elapsed_ms': round((perf_counter() - start) * 1000, 2)}
    with TemporaryDirectory(prefix='course-tts-') as folder:
        path = Path(folder) / 'reply.wav'
        options = {'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE, 'timeout': 18}
        if label == 'Windows SAPI':
            source = Path(folder) / 'reply.txt'
            source.write_text(text, encoding='utf-8')
            options['env'] = {**os.environ, 'EDGE_LAB_TTS_WAV': str(path), 'EDGE_LAB_TTS_INPUT': str(source)}
            args = [engine, '-NoProfile', '-NonInteractive', '-Command', SAPI_SCRIPT]
        else:
            args = [engine, '-v', 'cmn' if label == 'espeak-ng' else 'zh', '-s', '150', '-w', str(path), '--stdin']
            options['input'] = text.encode('utf-8')
        try:
            result = subprocess.run(args, **options)
            if result.returncode or not path.is_file() or path.stat().st_size <= 44:
                raise SpeechUnavailable('中文播报失败，请核对本机普通话语音组件。')
            data = path.read_bytes()
        except (OSError, subprocess.TimeoutExpired) as error:
            raise SpeechUnavailable('本机播报引擎无法运行或超时。') from error
    return data, {'engine': label, 'elapsed_ms': round((perf_counter() - start) * 1000, 2)}


def capture():
    engine = shutil.which('arecord')
    if not engine:
        raise SpeechUnavailable('端侧录音需要在 Linux / Jetson 服务上安装 ALSA arecord。')
    device = os.environ.get('EDGE_LAB_AUDIO_DEVICE', 'default')
    with TemporaryDirectory(prefix='course-rec-') as folder:
        path = Path(folder) / 'input.wav'
        try:
            result = subprocess.run([engine, '-D', device, '-f', 'S16_LE', '-r', '16000', '-c', '1',
                                     '-d', '5', '-t', 'wav', str(path)], capture_output=True, timeout=12)
            if result.returncode or not path.is_file():
                raise SpeechUnavailable('端侧录音失败，请核对任务4中的音频设备和服务账号权限。')
            return path.read_bytes()
        except (OSError, subprocess.TimeoutExpired) as error:
            raise SpeechUnavailable('端侧录音服务不可用或超时。') from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    query = commands.add_parser('ask')
    query.add_argument('--knowledge', default=RESOURCES / 'faq.json', type=Path)
    query.add_argument('--question', required=True)
    query.add_argument('--threshold', type=float, default=DEFAULT_THRESHOLD)
    voice = commands.add_parser('speech')
    voice.add_argument('--input', required=True, type=Path)
    voice.add_argument('--wake', action='store_true')
    voice.add_argument('--reference', default='')
    voice.add_argument('--denoised', type=Path)
    tts = commands.add_parser('tts')
    tts.add_argument('--text', required=True)
    tts.add_argument('--output', required=True, type=Path)
    commands.add_parser('status')
    args = parser.parse_args()
    if args.action == 'ask':
        result = rank(validate_knowledge(json.loads(args.knowledge.read_text(encoding='utf-8-sig'))), args.question, args.threshold)
    elif args.action == 'speech':
        values, meta = audio_values(args.input.read_bytes())
        values = resample(values, meta['sample_rate'])
        result = wake(values) if args.wake else decode(values)
        if args.denoised:
            enhanced, metrics = denoise(values)
            args.denoised.write_bytes(wav_bytes(enhanced))
            result['enhanced'] = {**decode(enhanced), **metrics}
            result['enhanced']['cer'] = cer(args.reference, result['enhanced']['text'])
        result['cer'] = cer(args.reference, result['text'])
    elif args.action == 'tts':
        data, result = synthesize(args.text)
        args.output.write_bytes(data)
    else:
        result = engine_status()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
