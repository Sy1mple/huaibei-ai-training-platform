"""Audio file preparation and playback on the board, never on the browser device."""
import base64,binascii,json,tempfile,sys,wave,subprocess
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent
def reply(h,data,status=200):
    raw=json.dumps(data,ensure_ascii=False).encode();h.send_response(status);h.send_header('Content-Type','application/json; charset=utf-8');h.send_header('Content-Length',str(len(raw)));h.send_header('Cache-Control','no-store');h.end_headers();h.wfile.write(raw)
def handle(h,path):
    if h.command!='POST' or path not in ('/api/v2/audio/normalize','/api/v2/audio/play'):return False
    try:
        origin=h.headers.get('Origin')
        if h.headers.get('Sec-Fetch-Site')=='cross-site' or (origin and urlsplit(origin).netloc!=h.headers.get('Host')):raise ValueError('请从课程平台提交音频')
        size=int(h.headers.get('Content-Length','0'))
        if not 0<size<=17000000:raise ValueError('音频请求超出大小限制')
        body=json.loads(h.rfile.read(size));raw=base64.b64decode(body['data_base64'],validate=True)
        if not 0<len(raw)<=12000000:raise ValueError('音频为空或超过12MB')
        sys.path.insert(0,str(ROOT/'course_content/task04-voice'))
        import voice_lab
        with tempfile.TemporaryDirectory(prefix='board-audio-') as folder:
            folder=Path(folder);source=folder/'input.wav';source.write_bytes(raw)
            rate,audio=voice_lab.read_audio(source);output=voice_lab.write_audio(folder/'audio.wav',audio,rate);seconds=len(audio)/rate
            if path.endswith('/normalize'):
                reply(h,{'data_base64':base64.b64encode(output.read_bytes()).decode(),'seconds':seconds,'sample_rate':rate,'processing_device':'board'});return True
            from extensions import _play_lock,SPEAKER
            if not _play_lock.acquire(timeout=5):reply(h,{'error':'开发板扬声器正在使用，请稍后重试'},409);return True
            try:
                volume=body.get('volume',100)
                import board_audio_io
                route=board_audio_io.play(output,volume)
            finally:_play_lock.release()
            reply(h,{'status':'playback_command_completed','device':'board_usb_speaker','alsa_device':SPEAKER,'seconds':seconds,'volume_percent':int(volume),'audio_route':route})
    except (ValueError,KeyError,TypeError,binascii.Error,wave.Error) as e:reply(h,{'error':str(e)},400)
    except Exception:reply(h,{'error':'开发板音频处理或播放未完成，请检查WAV格式与USB声卡'},503)
    return True
