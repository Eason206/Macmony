"""Optional macOS integration test. No guest, app window or installed data required."""
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def build(directory):
    # Import the same App files the launcher uses, without invoking its @main.
    swift = ['swiftc', '-O', '-parse-as-library', '-target', 'arm64-apple-macos13.0']
    if os.environ.get('SDKROOT'):
        swift += ['-sdk', os.environ['SDKROOT']]
    subprocess.run(swift + ['-emit-module', '-emit-library', '-enable-testing',
                            '-module-name', 'DisplayTestApp', *sorted((ROOT/'App').glob('*.swift')),
                            '-o', directory/'libDisplayTestApp.dylib'], cwd=directory, check=True)
    subprocess.run(swift + ['-I', directory, '-L', directory, '-lDisplayTestApp',
                            ROOT/'Tests/DisplayTests.swift', '-o', directory/'check'],
                   cwd=directory, check=True)


def listen(path):
    stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stream.bind(str(path))
    stream.listen()
    stream.settimeout(30)
    return stream


def frame(width, height, rgba):
    header = struct.pack('<IIII', 0x5852474d, width, height, width*height*4)
    return header + bytes(rgba)*(width*height)


def send_rfb(conn):
    def expect(n):
        if len(conn.recv(n, socket.MSG_WAITALL)) != n:
            raise EOFError('RFB connection closed early')

    conn.settimeout(10)
    conn.sendall(b'RFB 003.008\n')
    expect(12)
    conn.sendall(bytes([1, 1]))
    expect(1)
    conn.sendall(bytes(4))
    expect(1)
    conn.sendall(struct.pack('>HH', 20, 20) + bytes(20))
    expect(20+12+10)
    for size, color in [(20, 88), (1, 17)]:
        update = struct.pack('>BBHHHHHi', 0, 0, 1, 0, 0, size, size, 0)
        conn.sendall(update + bytes([color, 0, 0, 0])*(size*size))
        expect(10)


def run(directory):
    with listen(directory/'scanout.sock') as scanout, listen(directory/'venus.sock') as venus, \
            listen(directory/'display.sock') as display:
        process = subprocess.Popen([directory/'check', directory], cwd=directory)
        try:
            with scanout.accept()[0] as conn:
                conn.sendall(frame(38, 75, [250, 40, 10, 0]))
                time.sleep(1.5)  # The static frame outlasts the client's one-second receive timeout.
                for data in (frame(1280, 800, [16, 90, 15, 8]), frame(2560, 1600, [33, 44, 55, 0])):
                    conn.sendall(data[:11])
                    conn.sendall(data[11:135])
                    conn.sendall(data[135:])
                conn.sendall(struct.pack('<IIII', 0x5852474d, 1024, 900, 4))  # Wrong frame length.
            with venus.accept()[0] as conn:
                for i in range(20):
                    side = 256 if i < 16 else 64
                    conn.sendall(frame(side, side, [35+i, 22, 33, 0]))
                # A partial header must still time out, even after a good frame.
                conn.sendall(frame(1, 1, [0, 0, 0, 0])[:5])
                conn.settimeout(5)
                if conn.recv(1):
                    raise RuntimeError('Expected the client to close the stalled stream')
            with display.accept()[0] as conn:
                send_rfb(conn)
            if process.wait(timeout=30):
                raise RuntimeError(f'Display tests exited with {process.returncode}')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='macmony-display-') as tmp:
        build(Path(tmp))
        run(Path(tmp))
