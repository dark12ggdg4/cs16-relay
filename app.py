import socket, threading, hashlib, base64, struct, os
PORT = int(os.environ.get('PORT', '18765'))
GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
# Only forward to GoldSrc/HLDS game ports, so this cannot be used as a general UDP proxy.
PORT_MIN = 27000
PORT_MAX = 27999

def send_frame(conn, payload, opcode=2, lock=None):
    hdr = bytearray([0x80 | opcode]); ln = len(payload)
    if ln < 126: hdr.append(ln)
    elif ln < 65536: hdr.append(126); hdr += struct.pack('>H', ln)
    else: hdr.append(127); hdr += struct.pack('>Q', ln)
    if lock: lock.acquire()
    try: conn.sendall(bytes(hdr) + payload)
    finally:
        if lock: lock.release()

def recv_exact(conn, n):
    buf = b''
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk: raise ConnectionError('closed')
        buf += chunk
    return buf

def read_message(conn):
    payload = b''
    while True:
        h = recv_exact(conn, 2); fin = h[0] & 0x80; op = h[0] & 15; masked = h[1] & 0x80; ln = h[1] & 127
        if ln == 126: ln = struct.unpack('>H', recv_exact(conn, 2))[0]
        elif ln == 127: ln = struct.unpack('>Q', recv_exact(conn, 8))[0]
        mask = recv_exact(conn, 4) if masked else b'\x00\x00\x00\x00'
        data = bytearray(recv_exact(conn, ln)) if ln else bytearray()
        if masked:
            for i in range(ln): data[i] ^= mask[i % 4]
        if op == 8: raise ConnectionError('wsclose')
        if op == 9:
            send_frame(conn, bytes(data), opcode=10); continue
        if op == 10: continue
        payload += bytes(data)
        if fin: return payload

def handle(conn, addr):
    print('conn', addr, flush=True)
    udp = None; t = None; stop = False
    try:
        req = b''
        while b'\r\n\r\n' not in req:
            chunk = conn.recv(4096)
            if not chunk: return
            req += chunk
            if len(req) > 65536: return
        text = req.decode('iso-8859-1', 'replace')
        low = text.lower()
        key = None
        for line in text.split('\r\n'):
            if line.lower().startswith('sec-websocket-key:'): key = line.split(':', 1)[1].strip()
        if not key or 'upgrade: websocket' not in low:
            body = b'cs16-relay ok\n'
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: ' + str(len(body)).encode() + b'\r\nConnection: close\r\n\r\n' + body)
            return
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        conn.sendall(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ' + accept + '\r\n\r\n').encode())
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); udp.bind(('0.0.0.0', 0))
        lock = threading.Lock(); seen_dest = set()
        def udp_loop():
            udp.settimeout(0.5)
            while not stop:
                try: data, src = udp.recvfrom(65535)
                except socket.timeout: continue
                except OSError: break
                msg = bytes([2]) + socket.inet_aton(src[0]) + struct.pack('>H', src[1]) + data
                try: send_frame(conn, msg, 2, lock)
                except OSError: break
        t = threading.Thread(target=udp_loop, daemon=True); t.start()
        while True:
            msg = read_message(conn)
            if len(msg) < 11 or msg[0] != 1: continue
            dest = (socket.inet_ntoa(msg[1:5]), struct.unpack('>H', msg[5:7])[0])
            # GoldSrc packets start with 0xFFFFFFFF; only game ports are allowed.
            if not (PORT_MIN <= dest[1] <= PORT_MAX): continue
            if msg[7:11] != b'\xff\xff\xff\xff': continue
            if dest not in seen_dest:
                seen_dest.add(dest); print('udp ->', dest, flush=True)
            udp.sendto(msg[7:], dest)
    except Exception as e:
        print('conn end', addr, e, flush=True)
    finally:
        stop = True
        if udp:
            try: udp.close()
            except Exception: pass
        try: conn.close()
        except Exception: pass

srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(('0.0.0.0', PORT)); srv.listen(50); print('relay listening', PORT, flush=True)
while True:
    c, a = srv.accept(); threading.Thread(target=handle, args=(c, a), daemon=True).start()
