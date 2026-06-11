import json
import time
import requests
import hashlib

did = "10000000000000000000000000001501"
roomid = 500269

cookies = {
    "dy_did": did,
    "acf_did": did,
}

headers = {
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36",
    "referer": "https://www.douyu.com/",
    "content-type": "application/x-www-form-urlencoded",
}

params = {"did": did}
response = requests.get(
    "https://www.douyu.com/wgapi/livenc/liveweb/websec/getEncryption",
    params=params,
    cookies=cookies,
    headers=headers,
)
data = response.json()
enc_data = data['data']['enc_data']
key = data['data']['key']
rand_str = data['data']['rand_str']
enc_time = data['data']['enc_time']
print(f"enc_data: {enc_data}")

def md5(s: str) -> str:
    return hashlib.md5(s.encode("utf-8")).hexdigest()

ts = int(time.time())
base = str(roomid) + str(ts)

u = rand_str
for _ in range(enc_time):
    u = md5(u + key)
auth = md5(u + key + base)


data_post = {
    "enc_data": enc_data,
    "tt": ts,
    "did": did,
    "auth": auth,
    "rate": "-1",
    "ver": "Douyu_new",
    "hevc": "0",
    "fa": "0",
}

response = requests.post(
    f"https://www.douyu.com/lapi/live/getH5PlayV1/{roomid}",
    cookies=cookies,
    headers=headers,
    data=data_post,
)

result = response.json()
print(json.dumps(result, indent=2, ensure_ascii=False))

rtmp_url = result['data']['rtmp_url']
rtmp_live = result['data']['rtmp_live']
full_stream_url = f"{rtmp_url}/{rtmp_live}"
print(full_stream_url)