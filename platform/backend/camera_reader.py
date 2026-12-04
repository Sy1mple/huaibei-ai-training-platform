#!/usr/bin/python3
"""Jetson hardware camera reader.

USB camera MJPEG -> nvv4l2decoder (hardware JPEG decode) -> nvvidconv (VIC hardware scaling)
-> BGR frames published to shared memory (/dev/shm) for the backend.

Runs under the system Python, whose OpenCV is built with GStreamer (the backend venv's OpenCV is not).
Layout of the shared file: uint64 seq @0 (odd while writing), uint32 width @8, uint32 height @12,
float64 camera fps @16, BGR pixels from byte 32.
"""
import mmap
import os
import struct
import sys
import time

import cv2
import numpy as np

HEADER = 32


def main():
    device, path = sys.argv[1], sys.argv[6]
    cw, ch, w, h = map(int, sys.argv[2:6])
    pipeline = (
        f"v4l2src device={device} io-mode=2 ! image/jpeg,width={cw},height={ch},framerate=30/1 ! "
        "nvv4l2decoder mjpeg=1 ! nvvidconv ! "
        f"video/x-raw,format=BGRx,width={w},height={h} ! videoconvert ! video/x-raw,format=BGR ! "
        "appsink drop=1 max-buffers=1 sync=false")
    cap = cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)
    if not cap.isOpened():
        sys.exit("hardware camera pipeline failed to open: " + device)
    size = HEADER + w * h * 3
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o600)
    os.ftruncate(fd, size)
    mm = mmap.mmap(fd, size)
    struct.pack_into("<QIId", mm, 0, 0, w, h, 0.0)
    view = np.ndarray((h, w, 3), np.uint8, buffer=mm, offset=HEADER)
    parent, seq, frames, t0, last_ok = os.getppid(), 0, 0, time.monotonic(), time.monotonic()
    try:
        while os.getppid() == parent:
            ok, frame = cap.read()
            now = time.monotonic()
            if not ok or frame.shape != (h, w, 3):
                if now - last_ok > 5:
                    sys.exit("camera stopped delivering frames")
                time.sleep(0.01)
                continue
            last_ok = now
            seq += 2
            struct.pack_into("<Q", mm, 0, seq - 1)  # odd: frame being written
            view[:] = frame
            struct.pack_into("<Q", mm, 0, seq)
            frames += 1
            if now - t0 >= 1:
                struct.pack_into("<d", mm, 16, frames / (now - t0))
                frames, t0 = 0, now
    finally:
        cap.release()
        mm.close()
        os.close(fd)


if __name__ == "__main__":
    main()
