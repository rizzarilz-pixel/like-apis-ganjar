from flask import Flask, request, jsonify
from flask_cors import CORS
import json, os, aiohttp, asyncio, requests, binascii, random
from datetime import datetime
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
from google.protobuf.json_format import MessageToJson
import like_pb2, like_count_pb2, uid_generator_pb2
from google.protobuf.message import DecodeError

app = Flask(__name__)
CORS(app)  # تمكين CORS لجميع المسارات

ACCOUNTS_FILE = 'accounts.json'

# ✅ تحميل الحسابات
def load_accounts():
    if os.path.exists(ACCOUNTS_FILE):
        with open(ACCOUNTS_FILE, 'r') as f:
            return json.load(f)
    return {}

# ✅ الحصول على عدد محدد من الحسابات العشوائية
def get_random_accounts(count):
    accounts = load_accounts()
    if not accounts:
        return {}
    
    # تحويل dict إلى list من tuples للمعاملات العشوائية
    account_items = list(accounts.items())
    
    # إذا كان العدد المطلوب أكبر من المتاح، استخدم كل الحسابات
    if count >= len(account_items):
        return dict(account_items)
    
    # اختيار عشوائي للعدد المطلوب
    selected = random.sample(account_items, count)
    return dict(selected)

async def fetch_token(session, uid, password):
    url = f"https://emoterara.pages.dev/api?action=jwt_generate&uid={uid}&password={password}"
    try:
        async with session.get(url, timeout=10) as res:
            if res.status == 200:
                text = await res.text()
                try:
                    data = json.loads(text)
                    if isinstance(data, list) and len(data) > 0 and "token" in data[0]:
                        return data[0]["token"]
                    elif isinstance(data, dict) and "token" in data:
                        return data["token"]
                except:
                    return None
    except:
        return None
    return None

# ✅ جلب التوكنات من عدد محدد من الحسابات العشوائية
async def get_tokens_live(limit=None):
    if limit and limit > 0:
        accounts = get_random_accounts(limit)
    else:
        accounts = load_accounts()
    
    if not accounts:
        return []
    
    tokens = []
    async with aiohttp.ClientSession() as session:
        tasks = [fetch_token(session, uid, password) for uid, password in accounts.items()]
        results = await asyncio.gather(*tasks)
        tokens = [token for token in results if token]
    return tokens

# ✅ التشفير
def encrypt_message(plaintext):
    key = b'Yg&tc%DEuh6%Zc^8'
    iv = b'6oyZDr22E3ychjM%'
    cipher = AES.new(key, AES.MODE_CBC, iv)
    return binascii.hexlify(cipher.encrypt(pad(plaintext, AES.block_size))).decode()

def create_uid_proto(uid):
    pb = uid_generator_pb2.uid_generator()
    pb.saturn_ = int(uid)
    pb.garena = 1
    return pb.SerializeToString()

def create_like_proto(uid):
    pb = like_pb2.like()
    pb.uid = int(uid)
    return pb.SerializeToString()

def decode_protobuf(binary):
    try:
        pb = like_count_pb2.Info()
        pb.ParseFromString(binary)
        return pb
    except DecodeError:
        return None

def make_request(enc_uid, token):
    url = "https://clientbp.ggpolarbear.com/GetPlayerPersonalShow"
    headers = {
        'User-Agent': "Dalvik/2.1.0 (Linux; U; Android 9; ASUS_Z01QD Build/PI)",
        'Connection': "Keep-Alive",
        'Accept-Encoding': "gzip",
        'Authorization': f"Bearer {token}",
        'Content-Type': "application/x-www-form-urlencoded",
        'Expect': "100-continue",
        'X-Unity-Version': "2018.4.11f1",
        'X-GA': "v1 1",
        'ReleaseVersion': "OB54"
    }
    try:
        res = requests.post(url, data=bytes.fromhex(enc_uid), headers=headers, verify=False)
        return decode_protobuf(res.content)
    except:
        return None

# ✅ إرسال طلب اللايك
async def send_request(enc_uid, token):
    url = "https://clientbp.ggpolarbear.com/LikeProfile"
    headers = {
        'User-Agent': "Dalvik/2.1.0 (Linux; U; Android 9; ASUS_Z01QD Build/PI)",
        'Connection': "Keep-Alive",
        'Accept-Encoding': "gzip",
        'Authorization': f"Bearer {token}",
        'Content-Type': "application/x-www-form-urlencoded",
        'Expect': "100-continue",
        'X-Unity-Version': "2018.4.11f1",
        'X-GA': "v1 1",
        'ReleaseVersion': "OB54"
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, data=bytes.fromhex(enc_uid), headers=headers, ssl=False) as r:
                return r.status
    except Exception as e:
        print(f"Error in send_request: {e}")
        return None

# ✅ إرسال لايكات لكل التوكنات
async def send_likes(uid, tokens):
    enc_uid = encrypt_message(create_like_proto(uid))
    tasks = [send_request(enc_uid, token) for token in tokens]
    return await asyncio.gather(*tasks)

# ✅ نقطة النهاية الرئيسية - معالجة طلبات اللايك
@app.route('/like', methods=['GET', 'OPTIONS'])
def like_handler():
    # معالجة طلبات OPTIONS مسبقاً
    if request.method == 'OPTIONS':
        response = jsonify({'message': 'OK'})
        response.headers.add('Access-Control-Allow-Origin', '*')
        response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
        response.headers.add('Access-Control-Allow-Methods', 'GET,POST,OPTIONS')
        return response

    uid = request.args.get("uid")
    if not uid:
        return jsonify({"error": "Missing UID"}), 400
    
    # الحصول على معامل jumlah (عدد الحسابات المطلوبة)
    try:
        jumlah = int(request.args.get("jumlah", 0))
        # إذا كان jumlah = 0 atau tidak diberikan, gunakan semua akun
        if jumlah <= 0:
            jumlah = None
    except ValueError:
        jumlah = None

    try:
        # جلب التوكنات مع تحديد العدد المطلوب
        tokens = asyncio.run(get_tokens_live(jumlah))
        if not tokens:
            return jsonify({"error": "No valid tokens available"}), 401

        # جلب البيانات قبل الإعجابات
        enc_uid = encrypt_message(create_uid_proto(uid))
        before = make_request(enc_uid, tokens[0])
        if not before:
            return jsonify({"error": "Failed to retrieve player info"}), 500

        before_data = json.loads(MessageToJson(before))
        likes_before = int(before_data.get("AccountInfo", {}).get("Likes", 0))
        nickname = before_data.get("AccountInfo", {}).get("PlayerNickname", "Unknown")

        # إرسال الإعجابات
        responses = asyncio.run(send_likes(uid, tokens))
        success_count = sum(1 for r in responses if r == 200)

        # جلب البيانات بعد الإعجابات
        after = make_request(enc_uid, tokens[0])
        likes_after = likes_before  # القيمة الافتراضية إذا فشل الطلب
        if after:
            after_data = json.loads(MessageToJson(after))
            likes_after = int(after_data.get("AccountInfo", {}).get("Likes", 0))

        return jsonify({
            "PlayerNickname": nickname,
            "UID": uid,
            "LikesBefore": likes_before,
            "LikesAfter": likes_after,
            "LikesGivenByAPI": likes_after - likes_before,
            "SuccessfulRequests": success_count,
            "TotalRequests": len(tokens),
            "AccountsUsed": len(tokens),
            "status": 1 if likes_after > likes_before else 2
        })

    except Exception as e:
        return jsonify({"error": f"Internal server error: {str(e)}"}), 500

# ✅ نقطة النهاية لجلب التوكنات
@app.route('/tokens', methods=['GET'])
def get_tokens():
    try:
        # يمكن إضافة معامل jumlah هنا أيضاً
        limit = request.args.get("jumlah", type=int, default=None)
        tokens = asyncio.run(get_tokens_live(limit))
        return jsonify({
            "total": len(tokens),
            "tokens": tokens
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ✅ نقطة النهاية لعرض عدد الحسابات المتاحة
@app.route('/accounts', methods=['GET'])
def get_accounts_count():
    accounts = load_accounts()
    return jsonify({
        "total_accounts": len(accounts),
        "available": len(accounts)
    })

# ✅ الصفحة الرئيسية
@app.route('/')
def home():
    return jsonify({
        "status": "online", 
        "message": "Like API is running ✅",
        "endpoints": {
            "/like": "GET - Send likes to a player (uid & jumlah parameters required)",
            "?uid=123456789&jumlah=5": "Example - Use 5 random accounts",
            "/tokens": "GET - Get available tokens",
            "/accounts": "GET - Get total accounts count",
            "/": "GET - API status"
        }
    })

# ✅ معالج CORS لجميع الردود
@app.after_request
def after_request(response):
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
    response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
    return response

# ✅ للتشغيل المحلي
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=3000, debug=True)