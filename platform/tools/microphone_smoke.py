"""Local microphone helpers for course notebooks; no web routes or cloud calls."""
import argparse
from array import array
import ctypes
import glob
import json
import math
import os
from pathlib import Path
import select
import subprocess
import sys
import termios
import time
import tty
import wave


def record_audio(output, seconds=3, device="plughw:CARD=L6Microphone,DEV=0"):
    """Capture 16 kHz mono PCM and return file/level diagnostics."""
    if not 1 <= seconds <= 30:
        raise ValueError("seconds must be between 1 and 30")
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    import board_audio_io
    route=board_audio_io.record(output,seconds,device)
    with wave.open(str(output)) as wav:
        info = {"rate": wav.getframerate(), "channels": wav.getnchannels(),
                "sample_width": wav.getsampwidth(), "frames": wav.getnframes()}
        samples = array("h", wav.readframes(wav.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    rms = math.sqrt(sum(x*x for x in samples)/len(samples)) if samples else 0
    return dict(info, audio_route=route, file=str(output), duration=info["frames"]/info["rate"],
                peak=max(map(abs,samples),default=0), rms=round(rms,2),
                dbfs=round(20*math.log10(rms/32768),2) if rms else None,
                nonzero_samples=sum(x != 0 for x in samples),
                clipped_samples=sum(abs(x)>=32767 for x in samples))


def inspect_library(directory):
    """Load ARM64 MSC in isolation and query its version; never log in."""
    directory = Path(directory).resolve()
    result = {"directory": str(directory), "libraries": []}
    for file in sorted(directory.glob("*.so*")):
        data = file.read_bytes()[:20]
        machine = int.from_bytes(data[18:20], "little") if data[:4] == b"\x7fELF" else None
        result["libraries"].append({"file":file.name,"elf_machine":machine})
    lib = ctypes.CDLL(str(directory / "libmsc.so"))
    fn = lib.MSPGetVersion
    fn.argtypes = [ctypes.c_char_p,ctypes.POINTER(ctypes.c_int)]
    fn.restype = ctypes.c_char_p
    error = ctypes.c_int()
    version = fn(b"ver_msc",ctypes.byref(error))
    result.update(msc_loaded=True, version=version.decode(errors="replace") if version else None,
                  version_error=error.value)
    return result


def decode_frames(data):
    """Decode bounded M2 frames using header, little-endian length and checksum."""
    frames = []
    offset = 0
    while offset + 8 <= len(data):
        if data[offset:offset+2] != b"\xa5\x01":
            offset += 1
            continue
        length = int.from_bytes(data[offset+3:offset+5],"little")
        if length > 8192:
            offset += 1
            continue
        end = offset + length + 8
        if end > len(data):
            offset += 1
            continue
        frame = data[offset:end]
        if sum(frame) & 255:
            offset += 1
            continue
        item = {"command": frame[2], "message_id":int.from_bytes(frame[5:7],"little"),
                "payload_bytes":length,"checksum_ok":True}
        if frame[2] == 4:
            try:
                content=json.loads(frame[7:-1].decode())["content"]["info"]
                info=json.loads(content) if isinstance(content,str) else content
                item["wake_angle"]=info["ivw"]["angle"]
            except (ValueError,KeyError,TypeError,UnicodeError):
                item["wake_angle"]=None
        frames.append(item)
        offset = end
    return frames


def listen_serial(port, seconds=4):
    """Read only, at 115200 baud. No configuration/firmware commands are sent."""
    if not 0 < seconds <= 30:
        raise ValueError("seconds must be between 0 and 30")
    fd = os.open(port,os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    previous = None
    data = bytearray()
    try:
        previous = termios.tcgetattr(fd)
        tty.setraw(fd)
        settings = termios.tcgetattr(fd)
        settings[4] = settings[5] = termios.B115200
        termios.tcsetattr(fd,termios.TCSANOW,settings)
        deadline = time.monotonic()+seconds
        while time.monotonic() < deadline:
            ready,_,_ = select.select([fd],[],[],max(0,deadline-time.monotonic()))
            if ready:
                try: chunk=os.read(fd,4096)
                except BlockingIOError: continue
                if not chunk: break
                data.extend(chunk)
                if len(data)>=65536: break
    finally:
        if previous is not None: termios.tcsetattr(fd,termios.TCSANOW,previous)
        os.close(fd)
    return {"port":port,"opened":True,"bytes_received":len(data),
            "sample_hex":bytes(data[:64]).hex(), "frames":decode_frames(data),
            "status":"data_received" if data else "no_event_observed"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",type=Path,required=True)
    parser.add_argument("--library-dir",type=Path,required=True)
    args=parser.parse_args()
    args.output_dir.mkdir(parents=True,exist_ok=True)
    report={}
    jobs={"audio":lambda:record_audio(args.output_dir/"capture.wav"),
          "sdk":lambda:inspect_library(args.library_dir)}
    for port in sorted(glob.glob("/dev/serial/by-id/usb-*")):
        if "ListenGo" in port or "WCH" in port:
            jobs[port]=lambda port=port:listen_serial(port)
    for name,fn in jobs.items():
        try:report[name]=fn()
        except Exception as error:report[name]={"error":str(error)}
    (args.output_dir/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return int(any("error" in value for value in report.values()))

if __name__=="__main__":
    raise SystemExit(main())
