import socket
import ssl
import struct
import re
import os
import time
import threading
import zlib
import base64
from urllib.parse import unquote

# ================= 配置区 =================
ROOM_ID = '500269'  # 改成正在直播的房间号
HOST = 'danmuproxy.douyu.com'
PORT = 8502
HEARTBEAT_INTERVAL = 45
DEBUG = False  # 调试模式：设为 True 可看到所有服务器响应
# =========================================

class RawWebSocket:
    def __init__(self, host, port):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        context.set_ciphers('ALL:@SECLEVEL=0')
        self.ssl_sock = context.wrap_socket(self.sock, server_hostname=host)
        self.ssl_sock.settimeout(10)
        self.ssl_sock.connect((host, port))
        print(f"✅ TLS握手成功: {self.ssl_sock.version()}")

    def handshake(self, headers):
        key = base64.b64encode(os.urandom(16)).decode('utf-8')
        req = f"GET / HTTP/1.1\r\n"
        for k, v in headers.items():
            req += f"{k}: {v}\r\n"
        req += "Connection: Upgrade\r\nUpgrade: websocket\r\n"
        req += f"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {key}\r\n\r\n"
        
        self.ssl_sock.send(req.encode())
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self.ssl_sock.recv(1)
            if not chunk:
                break
            response += chunk
            
        if b"101" not in response:
            raise Exception(f"❌ WebSocket握手失败: {response.decode()}")
        print("✅ WebSocket握手成功")

    def send(self, data, opcode=2):
        if DEBUG and len(data) > 12:
            body = data[12:].decode('utf-8', errors='ignore').strip('\x00')
            print(f"\n📤 [发送] {body[:80]}")
        
        frame = bytearray()
        frame.append(0x80 | opcode)
        length = len(data)
        if length < 126:
            frame.append(0x80 | length)
        elif length < 65536:
            frame.append(0x80 | 126)
            frame.extend(struct.pack('>H', length))
        else:
            frame.append(0x80 | 127)
            frame.extend(struct.pack('>Q', length))
            
        mask_key = os.urandom(4)
        frame.extend(mask_key)
        for i in range(length):
            frame.append(data[i] ^ mask_key[i % 4])
        
        self.ssl_sock.send(bytes(frame))

    def recv(self):
        try:
            first = self.ssl_sock.recv(1)
            if not first:
                return None
            second = self.ssl_sock.recv(1)[0]
            is_masked = second & 0x80
            plen = second & 0x7F
            if plen == 126:
                plen = struct.unpack('>H', self.ssl_sock.recv(2))[0]
            elif plen == 127:
                plen = struct.unpack('>Q', self.ssl_sock.recv(8))[0]
            mask = self.ssl_sock.recv(4) if is_masked else None
            
            data = b""
            while len(data) < plen:
                chunk = self.ssl_sock.recv(plen - len(data))
                if not chunk:
                    break
                data += chunk
                
            if is_masked:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            
            try:
                decompress = zlib.decompressobj(-zlib.MAX_WBITS)
                data = decompress.decompress(data) + decompress.flush()
            except:
                pass
            
            return data
        except socket.timeout:
            return None
        except Exception as e:
            if DEBUG:
                print(f"❌ 接收异常: {e}")
            return None


def stt_pack(body_str):
    body_bytes = body_str.encode('utf-8') + b'\x00'
    length = 8 + len(body_bytes)
    header = struct.pack('<IIHBB', length, length, 689, 0, 0)
    return header + body_bytes


def build_login_packet(room_id):
    uid = "1210971305"
    username = "visitor3011753"
    dfl = "sn@AA=106@ASss@AA=1@Ssn@AA=107@ASss@AA=1@Ssn@AA=108@ASss@AA=1@Ssn@AA=105@ASss@AA=1"
    body = (
        f"type@=loginreq/roomid@={room_id}/"
        f"dfl@={dfl}/username@={username}/uid@={uid}/"
        f"ver@=20220825/aver@=218101901/ct@=0/"
    )
    return stt_pack(body)


def build_joingroup_packet(room_id):
    body = f"type@=joingroup/rid@={room_id}/gid@=-9999/"
    return stt_pack(body)


def build_sub_packet():
    return stt_pack("type@=sub/mt@=oul/")


def build_heartbeat_packet():
    return stt_pack("type@=mrkl/")


def build_pingres_packet(tick):
    return stt_pack(f"type@=pingres/tick@={tick}/")


def parse_stt_frames(data):
    messages = []
    offset = 0
    while offset < len(data):
        if len(data) - offset < 12:
            break
        length = struct.unpack('<I', data[offset:offset+4])[0]
        packet_end = offset + 4 + length
        if packet_end > len(data):
            break
        body = data[offset+12:packet_end].decode('utf-8', errors='ignore')
        messages.append(body)
        offset = packet_end
    return messages


def heartbeat_loop(ws):
    while True:
        time.sleep(HEARTBEAT_INTERVAL)
        try:
            ws.send(build_heartbeat_packet())
        except:
            break


if __name__ == '__main__':
    try:
        ws = RawWebSocket(HOST, PORT)
        ws.handshake({
            'Host': f'{HOST}:{PORT}',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Origin': 'https://www.douyu.com',
        })

        ws.send(build_login_packet(ROOM_ID))
        ws.send(build_heartbeat_packet())
        
        joined = False
        threading.Thread(target=heartbeat_loop, args=(ws,), daemon=True).start()

        print("\n" + "=" * 40)
        print(f"🎯 连接房间: {ROOM_ID}")
        print("👀 开始监听弹幕...")
        print("=" * 40 + "\n")
        
        while True:
            data = ws.recv()
            if not data:
                continue

            stt_bodies = parse_stt_frames(data)
            
            for body in stt_bodies:
                type_match = re.search(r'type@=(.+?)/', body)
                pkg_type = type_match.group(1) if type_match else 'unknown'
                
                # 调试模式：显示所有服务器响应
                if DEBUG and pkg_type not in ['mrkl']:
                    print(f"[DEBUG] {pkg_type}: {body[:100]}")

                # 处理 pingreq
                if pkg_type == 'pingreq':
                    tick_match = re.search(r'tick@=(\d+)/', body)
                    if tick_match:
                        # ws.send(build_pingres_packet(tick_match.group(1)))
                        if not joined:
                            print("🔗 加入弹幕分组...")
                            ws.send(build_joingroup_packet(ROOM_ID))
                            ws.send(build_sub_packet())
                            joined = True
                            print("✅ 已加入，开始接收弹幕\n")
                
                # 处理弹幕
                elif pkg_type == 'chatmsg':
                    nn_match = re.search(r'nn@=(.+?)/', body)
                    txt_match = re.search(r'txt@=(.+?)/', body)
                    if nn_match and txt_match:
                        nn = nn_match.group(1)
                        txt = unquote(txt_match.group(1))
                        print(f"💬 {nn}: {txt}")
                
                # 处理用户进房（可选）
                elif pkg_type == 'uenter' and DEBUG:
                    nn_match = re.search(r'nn@=(.+?)/', body)
                    if nn_match:
                        print(f"🚪 {nn_match.group(1)} 进入房间")
                
                # 处理礼物（可选）
                elif pkg_type == 'dgb' and DEBUG:
                    nn_match = re.search(r'nn@=(.+?)/', body)
                    gfid_match = re.search(r'gfid@=(\d+)/', body)
                    if nn_match and gfid_match:
                        print(f"🎁 {nn_match.group(1)} 赠送礼物 {gfid_match.group(1)}")
                        
    except KeyboardInterrupt:
        print("\n\n👋 程序已停止")
    except Exception as e:
        print(f"\n❌ 错误: {e}")