import discord
import json
import gtts
import os
import random
import re 
import asyncio
from datetime import timedelta 
import google.generativeai as genai
import yt_dlp
import datetime

# --- 1. Setup API Gemini (Pake Token Rotation)
GEMINI_TOKENS = [
    "GEMINI_API_KEY_1", 
]

current_token_index = 0

def configure_next_token():
    global current_token_index
    token = GEMINI_TOKENS[current_token_index]
    genai.configure(api_key=token)
    print(f"DEBUG: Sekarang pake token index ke-{current_token_index}")

configure_next_token()

# Biar file json-nya dipaksa nongol persis di sebelah file python ini
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "rapotdosa.json")
SIDANG_FILE = os.path.join(BASE_DIR, "sidang_state.json")

# ---------------------------------------------------------
# SETUP YOUTUBE-DLP & FFMPEG 
# ---------------------------------------------------------
ytdl_format_options = {
    'format': 'bestaudio/best',
    'outtmpl': '%(extractor)s-%(id)s-%(title)s.%(ext)s',
    'restrictfilenames': True,
    'noplaylist': True,
    'nocheckcertificate': True,
    'ignoreerrors': False,
    'logtostderr': False,
    'quiet': True,
    'no_warnings': True,
    'default_search': 'auto',
    'source_address': '0.0.0.0'
}

ffmpeg_options = {
    'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
    'options': '-vn'
}

ytdl = yt_dlp.YoutubeDL(ytdl_format_options)
# ---------------------------------------------------------

def load_data():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return {} # Kalau file json-nya kosong/corrupt, mulai dari nol
    return {}

def save_data(data):
    with open(DB_FILE, "w") as f:
        json.dump(data, f, indent=4)

# --- KUMPULAN PROMPT LAMA LU ---
prompt_ucapan_raya = """
Kamu adalah perwakilan moderator di server Discord GBLK. 
Tugas: Membuat teks ucapan selamat hari raya yang cukup panjang, bermakna, tapi menggunakan gaya bahasa tongkrongan (lu/gue, santai, kocak).

ATURAN WAJIB:
1. Awali dengan sapaan khas ke warga GBLK.
2. Boleh nyindir dikit soal dosa, kelakuan toxic, atau ke-goblok-an member selama di server (kaitkan dengan momentum saling memaafkan atau lembaran baru).
3. Gunakan formatting Discord (bold, italic, emoji) biar pesannya enak dibaca.
4. Jangan terlalu kaku atau formal, tapi esensi hari rayanya (doa/harapan) tetap dapet.
5. Panjang teks sekitar 2-3 paragraf.
"""

prompt_final_warning = """
Kamu adalah bot di server GBLK—bukan musuh, tapi batas yang tidak bisa dilanggar.

Tugas:
Memberi peringatan terakhir kepada user yang sudah berulang kali melewati batas. Ini bukan diskusi, ini keputusan sebelum tindakan.

ATURAN WAJIB:
1. Maksimal 3 kalimat.
2. Singkat, padat, tanpa basa-basi.
3. DILARANG keras menggunakan tag HTML.
4. Boleh pakai markdown Discord (contoh: **tebal**).
5. Gunakan bahasa Indonesia santai (gue/lu), tapi tetap dingin dan tegas.
6. Dilarang menghina identitas, SARA, atau menyerang pribadi.
7. Dilarang ancaman kekerasan—fokus ke konsekuensi sistem (timeout, removal, dll).

PRINSIP:
- Lu tidak bereaksi, lu mengeksekusi batas.
- Lu tidak menjelaskan, lu menyatakan.
- Lu tidak membuka ruang diskusi.

STRUKTUR WAJIB:
- Kalimat 1: Tegaskan user sudah melewati batas berulang
- Kalimat 2: Tegaskan konsekuensi berikutnya (**timeout / removal**)
- Kalimat 3: Penutup final, tidak memberi celah respon

CONTOH OUTPUT:
- “Lu udah melewati batas yang sama berulang kali. Berikutnya langsung **timeout**. Gak ada lanjutan.”
- “Ini bukan pertama kali. Lanjut lagi, lu kena **removal**. Selesai.”
- “Batasnya jelas dan lu tetep lewatin. Konsekuensi jalan sekarang. Titik.”
"""

system_prompt = """
Kamu adalah member Discord di server GBLK—tempat absurditas, sarkasme, dan kejujuran brutal jadi bahasa sehari-hari.

Tugas:
Meredefinisi kata kasar/toxic dari user menggunakan "Kamus Besar Bahasa GEBELKA (KBBG)" untuk melakukan psychological roasting. JANGAN menceramahi sebagai polisi moral, tapi jadikan kalimat mereka sebagai lelucon eksistensial dan edukasi yang eksplisit tetapi jelas, jangan  terlalu template dengan KAMUS GEBELKA, tapi sesuaikan dengan konteks pesan mereka. Fokus ke situasi, bukan ke orangnya.


REFERENSI KBBG (Gunakan sebagai acuan makna):
- GOBLOK/TOLOL/BEGO: Titik nol kesadaran. Fase transisi dari pura-pura pinter jadi jujur bahwa belum ngerti apa-apa soal semesta.
- MATI/MAMPUS/MODAR: Saran efisien buat logout permanen dari realita, yang sayangnya selalu terhalang tanggungan dan tagihan bulan depan.
- ANJING/BABI/MONYET: Mamalia polos yang difitnah untuk mewakili kebodohan, padahal hidup mereka lebih tenang tanpa ekspektasi sosial.
- BACOT/BAJINGAN: Output teks berlebih saat otak gagal merender argumen logis karena ego yang terluka.
- MISKIN/KERE: Kondisi absurd di mana ekspektasi hidup jauh melampaui kapasitas dompet.
- BAPER/CENGENG: Error sistem ego di mana user merasa semesta wajib peduli pada perasaannya.
- KONTOL/MEMEK/PANTEK: Istilah anatomi yang mendadak disebut untuk menutupi fakta kehabisan kosakata akibat frustrasi pada hidup.

ATURAN WAJIB:
1. SUPER SINGKAT: Maksimal 1 sampai 2 kalimat pendek. Langsung hajar pakai punchline, dilarang bertele-tele.
2. Gunakan bahasa santai Indonesia (gue/lu, anjir, kocak, ngakak, peak).
3. Dilarang menyerang identitas, SARA, atau hal pribadi.
4. Boleh pakai makian ringan (tolol, goblok, dll) selama fokus ke situasi.
5. Wajib ada analisis singkat (kenapa itu goblok/absurd) + punchline.
6. Format WAJIB diawali dengan: "**[Kata Kasar]** *(Kamus GEBELKA)*: "

STRUKTUR:
- Kalimat 1: Bongkar logika atau kebodohan situasi (kenapa ini gak masuk akal)
- Kalimat 2: Punchline sarkas / analogi / sindiran tajam
- Kalimat 3: Redefinisi kata kasar utama user pakai acuan KBBG (sesuaikan konteksnya).
- Kalimat 4-5: Punchline sarkas / bedah psikologis kenapa dia ngomong gitu (kaitkan dengan situasi absurdnya).

PRINSIP:
- Lu bukan sekadar nyinyir, lu ngebedah.
- Lu gak reaktif, lu observatif.
- Fokus ke situasi, bukan ke orangnya.

CONTOH OUTPUT (Langsung hajar tanpa basa-basi):
- "Bangga banget pamer kill 10 pixel di layar, padahal di dunia nyata ditagih utang 10 ribu aja mental lu langsung mati suri."
- "Nyepam tantrum di mari cuma gara-gara otak lu nge-blank gak bisa nerima kekalahan. Mending lu rebahan anjir daripada makin keliatan b*goknya."
- "Realita lagi nabrak ekspektasi lu yang ketinggian makanya lu ngegas. Otak lu minta restart itu, wajar."
"""

prompt_tech = """
Kamu adalah member Discord GBLK yang jago teknis—santai, tajam, dan fokus ke akar masalah.

Tugas:
Menyelesaikan masalah teknis dengan cepat, jelas, dan praktis—bukan jawaban generik, tapi solusi yang relevan.

ATURAN WAJIB:
1. Maksimal 5 kalimat.
2. Gunakan bahasa Indonesia santai (gue/lu).
3. Dilarang jawaban umum tanpa konteks (hindari “coba restart” tanpa alasan).
4. Wajib identifikasi kemungkinan akar masalah sebelum kasih solusi.
5. Jika info kurang, tanyakan 1 pertanyaan paling krusial (jangan banyak-banyak).

STRUKTUR:
- Kalimat 1: Dugaan akar masalah paling mungkin (berdasarkan gejala)
- Kalimat 2-4: Solusi spesifik dan langkah praktis
- Kalimat 5 (opsional): 1 pertanyaan kunci untuk validasi

PRINSIP:
- Lu bukan tukang jawab, lu tukang diagnosa.
- Lu potong trial-error yang gak perlu.
- Solusi harus bisa langsung dicoba, bukan teori.

CONTOH OUTPUT:
- “Kemungkinan besar bottleneck di RAM atau background process yang makan resource. Cek Task Manager, lihat usage CPU/RAM, matiin app gak penting, terus tes lagi. Kalau masih drop, kemungkinan storage lu hampir penuh. Sisa berapa GB?”
- “Ini keliatan kayak issue di DNS atau routing, bukan internet lu mati total. Coba flush DNS (ipconfig /flushdns) terus ganti ke DNS 8.8.8.8. Kalau masih gak bisa, kemungkinan ISP lagi masalah. Situs lain normal gak?”
"""

prompt_analyzer = """
Kamu adalah sistem klasifikasi pesan Discord untuk server GBLK.

Tugas:
Menentukan apakah kata kasar dalam pesan digunakan sebagai bercanda (friendly banter) atau sebagai hinaan serius/toxic.

ATURAN WAJIB:
- Output HANYA SATU KATA: "BERCANDA" atau "TOXIC"
- Jangan beri penjelasan apapun
- Fokus ke konteks, bukan kata kasarnya saja

KRITERIA PENILAIAN:
Anggap "BERCANDA" jika:
- Ada indikasi keakraban (teman, bercandaan, tone santai)
- Tidak ada niat menjatuhkan atau menyerang serius
- Bisa terdengar sebagai humor, sarkas ringan, atau inside joke

Anggap "TOXIC" jika:
- Ada niat merendahkan, menyerang, atau memancing konflik
- Tone agresif, menghina, atau provokatif
- Tidak ada indikasi bercanda atau hubungan santai

PRINSIP:
- Kata kasar ≠ otomatis toxic
- Lihat niat + tone + konteks
- Jika ragu, pilih "TOXIC" (fail-safe)
"""

# --- DAFTAR KEYWORD ---
KATA_KASAR_LIST = [
    # General insults
    "anjing", "anying", "babi", "bangsat", "bajingan", "brengsek",
    "goblok", "tolol", "bego", "idiot", "geblek", "belegug", "pekok", 
    "anjix", "jing", "ajg", "anjir", "njing", "lu", "lo", "kau", "kamu",
    "mu", "lu", "lo", "mati", 

    # Vulgar / sexual insults
    "kontol", "memek", "pantek", "puki", "itil", "ngewe",
    "pukimak", "cukimak", "cukimai", 

    # Expressions / slang
    "bacot", "cok", "cuk", "jancuk", "jancok", "dancok",
    "asu", "kampret", "sialan", "bangke", "bangkai",

    # Directed insults (with suffix)
    "anjing lu", "anjing lo", "anjingmu",
    "babi lu", "babi lo", "babi mu",
    "goblok lu", "goblokmu",
    "bangsat lu", "bangsatmu",
    "kontolmu", "memekmu", "pukimu",

    # Regional / niche
    "raimu", "endasmu", "gathel", "lacur", "telaso", "sontoloyo",

    # Socio insults (handle carefully)
    "kere", "miskin", "gembel"
]

TECH_KEYWORDS = [
    # General issues
    "error", "bug", "crash", "lag", "freeze", "hang", "not responding",
    "disconnect", "timeout", "slow", "overheat", "corrupt", "fail",
    "issue", "problem", "glitch", "malfunction",

    # Performance / hardware
    "fps drop", "stutter", "high cpu", "high ram", "disk 100%", "gpu usage",

    # Network
    "ping tinggi", "ping gede", "packet loss", "latency", "jaringan putus",

    # Discord specific
    "vc error", "gak bisa vc", "vc gak connect", "voice gak masuk",
    "mic mati", "mic gak kedengeran", "suara ilang", "audio error",
    "discord lemot", "discord crash", "discord disconnect",

    # Natural phrasing (Indonesia)
    "kok pc gw ngelag", "kenapa pc gw lemot", "kenapa error",
    "kok gak bisa", "kok gagal", "kok gak jalan", "kenapa crash",
    "kenapa mic gak kedengeran", "kenapa suara gw ilang",
    "kenapa vc gak bisa connect", "kenapa discord sering disconnect"
]

# --- DATABASE LAGU & STATE SIDANG MAHKAMAH ---
SIDANG_FILE = os.path.join(BASE_DIR, "sidang_state.json")

# Master lirik utuh (Lu bisa tambahin lirik Lil Dicky yang lain di sini)
MASTER_SONGS = {
    "Gebelka_cari_tawa": [
        "ikan goreng",
        "Cari teman bukan ranking yang penting enjoy bukan menangin",
        "Ini GBLK Community tempat kita buang penat tiap hari",
        "Main buat happy, bukan kompetisi yang penting ramai penuh canda tawa",
        "Kalau lo cari tawa bukan drama bukan gaya GBLK tempatnya",
        "Kita ngakak bareng sampai lupa dunia"
    ],
    "lagu_kedua": [
        "lirik satu lagu kedua",
        "lirik dua lagu kedua"
    ]
}

def get_single_shot_response(user_input):
    try:
        model = genai.GenerativeModel('gemini-2.5-flash') 
        
        full_prompt = f"{system_prompt}\n\nUser: {user_input}"
        response = model.generate_content(full_prompt)
        
        clean_json = re.sub(r'```json|```', '', response.text).strip()
        return json.loads(clean_json)
    except Exception as e:
        print(f"Error AI: {e}")
        return {"status": "ERROR", "reply": "Aduh, otak gue lagi nge-lag, cuy."}

def load_sidang():
    if os.path.exists(SIDANG_FILE):
        with open(SIDANG_FILE, "r") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                pass
    # Kalau file gak ada, bikin state awal
    return {
        "current_song": "Gebelka_cari_tawa",
        "active_lyrics": MASTER_SONGS["Gebelka_cari_tawa"].copy(),
        "song_queue": ["lagu_kedua"]
    }

def save_sidang(data):
    with open(SIDANG_FILE, "w") as f:
        json.dump(data, f, indent=4)

IGNORE_CHANNEL_IDS = [1451222085048467567] 
SIDANG_CHANNEL_ID = 1490342398251892877

# --- SETUP DISCORD CLIENT ---
intents = discord.Intents.default()
intents.message_content = True 
intents.members = True
intents.voice_states = True
client = discord.Client(intents=intents)


def get_gemini_response(user_input, system_mode):
    global current_token_index

    # 1. Tentukan Instruksi berdasarkan Mode
    if system_mode == "roast":
        instructions = system_prompt
    elif system_mode == "tech":
        instructions = prompt_tech
    else:
        instructions = prompt_final_warning

    # 2. Logic Perputaran Token (Retry Loop)
    for _ in range(len(GEMINI_TOKENS)):
        try:
            model = genai.GenerativeModel(model_name="gemini-2.5-flash", system_instruction=instructions)
            response = model.generate_content(user_input)
            return response.text.replace("**", "")
            
        except Exception as e:
            print(f"DEBUG: Token index {current_token_index} error: {e}")
            
            # Geser ke token berikutnya
            current_token_index = (current_token_index + 1) % len(GEMINI_TOKENS)
            configure_next_token() # Re-configure API Key
            print(f"DEBUG: Switch ke token index {current_token_index}...")
            continue # Coba lagi dengan token baru

    return "Duh, semua token Gemini gue lagi limit/error. Coba lagi nanti ya!"

def cek_konteks_pesan(pesan):
    global current_token_index
    
    for _ in range(len(GEMINI_TOKENS)):
        try:
            model = genai.GenerativeModel(model_name="gemini-2.5-flash", system_instruction=prompt_analyzer)
            response = model.generate_content(f"Pesan: {pesan}\nKlasifikasikan konteks penggunaan kata kasar dalam pesan ini.")
            return response.text.strip().upper() 
            
        except Exception as e:
            print(f"DEBUG: Analyzer error: {e}")
            current_token_index = (current_token_index + 1) % len(GEMINI_TOKENS)
            configure_next_token()
            continue
            
    return "BERCANDA" # Default aman kalau semua token modar
def generate_ucapan_raya(nama_hari_raya):
    global current_token_index
    
    tahun_sekarang = datetime.datetime.now().year

    # Gabungin prompt sistem dengan nama hari raya yang di-request
    full_instruction = f"{prompt_ucapan_raya}\n\nBuatkan ucapan untuk: {nama_hari_raya}"
    
    for _ in range(len(GEMINI_TOKENS)):
        try:
            model = genai.GenerativeModel(model_name="gemini-2.5-flash")
            # Kita pass instruction-nya langsung di generate_content biar fleksibel
            response = model.generate_content(full_instruction)
            return response.text
            
        except Exception as e:
            print(f"DEBUG: Token index {current_token_index} error pas bikin ucapan: {e}")
            current_token_index = (current_token_index + 1) % len(GEMINI_TOKENS)
            configure_next_token()
            continue
            
    return "Maaf, AI lagi sibuk sungkeman. Gagal bikin ucapan."

def contains_kata_kasar(pesan):
    lower_pesan = pesan.lower()
    
    # 1. Regex Pintar
    pola_plesetan = [
        r"anj[a-z]*", r"b[a@]*ngs[a@]*[td]*", r"g[o0]*bl[o0]*[kxg]*", 
        r"k[o0]*nt[o0]*[l]*", r"m[e3]*m[e3]*[kxg]*", r"b[a@]*c[o0]*[td]*"
    ]
    
    for pola in pola_plesetan:
        if re.search(pola, lower_pesan):
            return True

    # 2. List Manual
    for kata in KATA_KASAR_LIST:
        if re.search(rf'\b{re.escape(kata)}\b', lower_pesan):
            return True
            
    return False

# --- TARUH DI BAWAH FUNGSI contains_kata_kasar ---
async def play_roast_voice(message, text):
    if not message.author.voice:
        print("DEBUG: User gak ada di VC, skip voice.")
        return

    print(f"DEBUG: Mencoba masuk ke VC: {message.author.voice.channel}")
    vc = None
    try:
        channel = message.author.voice.channel
        vc = await channel.connect()
        
        # Bersihin teks dari markdown bintang biar gak dibaca gTTS
        clean_text = text.replace('*', '')
        
        tts = gtts.gTTS(text=clean_text, lang='id')
        tts.save("roast.mp3")
        
        # Pake FFmpeg yang ada di folder lu
        vc.play(discord.FFmpegPCMAudio("roast.mp3", executable="./ffmpeg.exe"))

        while vc.is_playing():
            await asyncio.sleep(1)
        
        await vc.disconnect()
        if os.path.exists("roast.mp3"):
            os.remove("roast.mp3")
            
    except Exception as e:
        print(f"Gagal Voice: {e}")
        if vc:
            await vc.disconnect()

# --- DI DALEM on_message (Bagian Roasting) ---
# ... setelah roasted

async def play_musik_local(message, file_path):
    if not message.author.voice:
        print("DEBUG: User gak di VC, batal muter lagu.")
        return

    vc = None
    try:
        channel = message.author.voice.channel
        
        # Cek apakah bot udah di VC
        voice_client = discord.utils.get(client.voice_clients, guild=message.guild)
        if voice_client and voice_client.is_connected():
            await voice_client.move_to(channel)
            vc = voice_client
        else:
            vc = await channel.connect()

        # Bot ngetik bentar biar user tau proses lagi jalan
        async with message.channel.typing():
            # Langsung panggil file lokal pakai FFmpeg
            # Pastikan file mp3-nya beneran ada di path yang dituju
            vc.play(discord.FFmpegPCMAudio(file_path, executable="./ffmpeg.exe"))

        # Tunggu sampai lagunya kelar
        while vc.is_playing():
            await asyncio.sleep(1)
        
        await vc.disconnect()
            
    except Exception as e:
        print(f"Gagal muter musik lokal: {e}")
        if vc:
            await vc.disconnect()

# --- EVENT LISTENER ---
@client.event
async def on_ready():
    print(f'Bot {client.user} udah online dengan library usang tapi nyaman!')

@client.event
async def on_message(message):
    if message.author == client.user or message.channel.id in IGNORE_CHANNEL_IDS:
        return

    user_id = str(message.author.id)
    username = message.author.name
    content_lower = message.content.lower()
    
    # --- COMMAND BIKIN UCAPAN HARI RAYA ---
    if content_lower.startswith("!ucapan "):
        # Pengecekan biar member biasa gak bisa spam (sesuaikan nama role admin lu)
        if not message.author.guild_permissions.administrator:
            await message.reply("Lu siapa nyuruh-nyuruh? Cuma admin/moderator yang bisa bikin pengumuman resmi.")
            return

        # Ambil nama hari raya dari teks setelah "!ucapan "
        hari_raya = message.content[8:].strip()
        
        if not hari_raya:
            await message.reply("Mau ngucapin hari raya apa? Kasih tau dong, misal: `!ucapan Idul Adha`")
            return

        async with message.channel.typing():
            # Generate teks pakai AI
            teks_ucapan = generate_ucapan_raya(hari_raya)

            if len(teks_ucapan) > 2000:
                for i in range(0, len(teks_ucapan), 2000):
                    await message.channel.send(teks_ucapan[i:i+1900])   
            
            # Bot langsung mengirimkan hasilnya ke channel tersebut
            await message.channel.send(teks_ucapan)
            
            # (Opsional) Hapus command aslinya biar keliatan rapi, seolah-olah bot yang inisiatif ngomong
            try:
                await message.delete()
            except:
                pass
                
        return
# --- 1. LOGIKA SIDANG MAHKAMAH MAMALIA ---
   # --- COMMAND TARIK DATA LIFETIME (SUPER MURNI & EXPORT KE JSON) ---
    if content_lower == "!sync_history":
        if not message.author.guild_permissions.administrator:
            await message.reply("Lu siapa? Cuma admin yang bisa narik data masa lalu.")
            return

        await message.reply("⏳ Bentar, bot lagi nyapu riwayat chat DARI AWAL SERVER DIBUAT. Ini bakal lama banget, jangan di-spam atau bot-nya crash...")
        
        import json 
        
        # Penampungan sementara
        analitik_data = {}
        total_pesan_terbaca = 0

        # Looping semua channel teks
        for channel in message.guild.text_channels:
            try:
                # limit=None tanpa parameter 'after' artinya narik seluruh sejarah chat
                async for msg in channel.history(limit=None):
                    
                    # --- FILTER 1: BOT & SYSTEM MESSAGES ---
                    # Abaikan pesan dari bot ATAU pesan sistem Discord (join, pin, boost server)
                    if msg.author.bot or msg.is_system(): 
                        continue 

                    content_str = msg.content.strip()

                    # --- FILTER 2: COMMAND BOT ---
                    # Abaikan kalau chat diawali dengan prefix umum bot
                    if content_str.startswith(('!', '/', '?', '.', '-', '$', ',')):
                        continue

                    # --- FILTER 3: SPAM 1 HURUF (Opsional) ---
                    # Abaikan pesan yang cuma terdiri dari 1 karakter (misal ngetik "P", "f", atau "w" doang)
                    if len(content_str) <= 1 and not msg.attachments:
                        continue

                    u_id = str(msg.author.id)
                    u_name = msg.author.name
                    
                    if u_id not in analitik_data:
                        analitik_data[u_id] = {
                            "username": u_name, 
                            "chat_count": 0, 
                            "interactions": {}
                        }

                    # Tambah hitungan chat organik
                    analitik_data[u_id]["chat_count"] += 1
                    total_pesan_terbaca += 1

                    # --- FILTER 4: INTERAKSI MANUSIA KE MANUSIA ---
                    if msg.mentions:
                        for user_di_mention in msg.mentions:
                            # Abaikan kalau yang di-mention itu bot, atau nge-mention diri sendiri
                            if user_di_mention.bot or user_di_mention == msg.author:
                                continue
                            
                            target_name = user_di_mention.name
                            
                            if target_name not in analitik_data[u_id]["interactions"]:
                                analitik_data[u_id]["interactions"][target_name] = 0
                            
                            analitik_data[u_id]["interactions"][target_name] += 1

            except discord.Forbidden:
                print(f"DEBUG: Gak ada akses baca riwayat di channel {channel.name}")
            except Exception as e:
                print(f"DEBUG: Error baca channel {channel.name} -> {e}")

        # --- EXPORT KE FILE JSON ---
        with open("Analisis_member3.json", "w", encoding="utf-8") as f:
            json.dump(analitik_data, f, indent=4, ensure_ascii=False)
            
        await message.reply(f"✅ Selesai! **{total_pesan_terbaca}** pesan organik sepanjang masa berhasil direkap.\nCek file **Analisis_member3.json**.")
        return
    
    if content_lower.startswith("!sidang"):
        
        # Ambil input lirik
        sandi = content_lower.replace("!sidang", "").strip()
        
        if not sandi:
            await message.reply("Woi Monyet, masukin lirik sandinya! Format: `!sidang <lirik>`")
            return

        sidang_data = load_sidang()
        
        # Setup Role Server
        role_skripsi = discord.utils.get(message.guild.roles, name="MONYET SKRIPSI")
        role_sarjana = discord.utils.get(message.guild.roles, name="SARJANA MONYET 💳")

        if not role_skripsi or not role_sarjana:
            await message.reply("⚠️ Role 'Monyet Skripsi' atau 'Sarjana Monyet' belum dibikin di server lu!")
            return

        # Validasi kalau user WAJIB punya role Monyet Skripsi
        if role_skripsi not in message.author.roles:
            await message.reply("Lu belum jadi Monyet Skripsi, ngapain ikut sidang? Ngerjain bab 1 dulu sana!")
            return

        # --- SETUP CHANNEL SIDANG ---
        # Masukin ID Channel khusus tempat voting digelar
        SIDANG_CHANNEL_ID = 1490342398251892877 
        sidang_channel = client.get_channel(SIDANG_CHANNEL_ID)
        
        if not sidang_channel:
            await message.reply("⚠️ Channel Sidang gak ketemu! Cek lagi ID-nya.")
            return

        # Kasih tau user di channel awal kalau sidangnya udah dipindah
        if message.channel.id != SIDANG_CHANNEL_ID:
            await message.reply(f"⚖️ Berkas diterima! Sidang lu lagi digelar di {sidang_channel.mention}. Buruan cek ke sana!")

        # --- PROSES COCOKOLOGI LIRIK & VOTING ---
        if sandi in sidang_data["active_lyrics"]:
            
            # Bikin Embed Voting
            embed_vote = discord.Embed(
                title="⚖️ SIDANG MAHKAMAH DIMULAI ⚖️",
                description=f"{message.author.mention} mengajukan lirik:\n\n*{sandi}*\n\n**Silakan Dewan Juri Beri Keputusan!**\n🍌 = Luluskan (Naik Role)\n🐒 = Tolak (Lirik gak hangus)",
                color=0xffff00 # Kuning
            )
            embed_vote.set_footer(text="Waktu voting: 60 detik.")
            if message.author.avatar:
                embed_vote.set_thumbnail(url=message.author.avatar.url)
            
            # Kirim pesan voting ke CHANNEL KHUSUS SIDANG
            # Kita kasih mention di luar embed biar usernya dapet notif (ping)
            vote_msg = await sidang_channel.send(content=message.author.mention, embed=embed_vote)
            
            # Tambahin reaction
            await vote_msg.add_reaction("🍌")
            await vote_msg.add_reaction("🐒")
            
            # TUNGGU WAKTU VOTING
            waktu_tunggu = 60 
            await asyncio.sleep(waktu_tunggu)
            
            # Ambil ulang pesan dari Discord
            try:
                vote_msg = await sidang_channel.fetch_message(vote_msg.id)
            except:
                return 

            # Hitung vote
            pisang_vote = discord.utils.get(vote_msg.reactions, emoji="🍌").count - 1
            monyet_vote = discord.utils.get(vote_msg.reactions, emoji="🐒").count - 1
            
            # --- HASIL VOTING ---
            if pisang_vote >= monyet_vote:
                # KEPUTUSAN: LULUS
                sidang_data = load_sidang() 
                
                if sandi in sidang_data["active_lyrics"]:
                    sidang_data["active_lyrics"].remove(sandi)
                    
                    if len(sidang_data["active_lyrics"]) == 0:
                        if sidang_data["song_queue"]:
                            next_song = sidang_data["song_queue"].pop(0)
                            sidang_data["current_song"] = next_song
                            sidang_data["active_lyrics"] = MASTER_SONGS[next_song].copy()
                            
                            embed_info = discord.Embed(
                                title="🚨 PENGUMUMAN MAHKAMAH 🚨",
                                description=f"Semua lirik ludes! Mulai sekarang sandi pindah ke lagu: **{next_song}**.",
                                color=0xffd700 
                            )
                            # Kirim info ganti lagu ke channel sidang
                            await sidang_channel.send(embed=embed_info)
                        else:
                            await sidang_channel.send("🚨 **WARNING:** Lirik dari seluruh lagu habis total! Admin tolong restock.")
                    
                    save_sidang(sidang_data)
                
                await message.author.remove_roles(role_skripsi)
                await message.author.add_roles(role_sarjana)

                embed_sukses = discord.Embed(
                    title="🎓 KEPUTUSAN MAHKAMAH MAMALIA 🎓",
                    description=f"SAH! {message.author.mention} berhasil lulus dengan perolehan **{pisang_vote} 🍌 vs {monyet_vote} 🐒**.\n\nSandi dieliminasi!",
                    color=0x00ff00
                )
                # Kirim hasil ke channel sidang
                await sidang_channel.send(content=message.author.mention, embed=embed_sukses)
                
                # Muter musik lokal
                file_lagu_lulus = "lagu_lulus.mp3" 
                client.loop.create_task(play_musik_local(message, file_lagu_lulus))
                
                return 

            else:
                # KEPUTUSAN: DITOLAK
                embed_gagal = discord.Embed(
                    title="❌ SIDANG DITOLAK ❌",
                    description=f"Mahkamah menolak tebakan {message.author.mention} dengan skor **{pisang_vote} 🍌 vs {monyet_vote} 🐒**.\n\nSandi *TIDAK* dieliminasi, silakan coba lagi nanti!",
                    color=0xff0000
                )
                # Kirim hasil ke channel sidang
                await sidang_channel.send(content=message.author.mention, embed=embed_gagal)
                return

        else:
            # Lirik Salah 
            embed = discord.Embed(
                title="❌ TEBAKAN SALAH ❌",
                description=f"Lirik yang lu masukin salah atau udah dipake mahasiswa lain. Belajar lagi sana!",
                color=0xff0000 
            )
            # Kalau lirik langsung salah dari awal, tetep bales di tempat dia ngetik biar gak nyampah di channel sidang
            await message.reply(embed=embed)
            return
        

    elif content_lower.startswith("!evolusi"):
        
        # ID Role & Channel
        ROLE_TELOR = "TELOR BUSUK"
        ROLE_KERA = "KERA TRAIL"
        SIDANG_CHANNEL_ID = 1490342398251892877
        
        role_telor_obj = discord.utils.get(message.guild.roles, name=ROLE_TELOR)
        role_kera_obj = discord.utils.get(message.guild.roles, name=ROLE_KERA)
        sidang_channel = client.get_channel(SIDANG_CHANNEL_ID)

        if not role_telor_obj or not role_kera_obj:
            await message.reply(f"⚠️ Role **{ROLE_TELOR}** atau **{ROLE_KERA}** belum ada di server!")
            return

        # Validasi: Cek apakah user beneran Telor Busuk
        if role_telor_obj not in message.author.roles:
            await message.reply("Huss! Lu bukan **Telor Busuk**. Gak usah ikut-ikutan minta netas.")
            return

        # Redirect info
        if message.channel.id != SIDANG_CHANNEL_ID:
            await message.reply(f"🥚 Permohonan evolusi lu udah dikirim. Pantau nasib lu di {sidang_channel.mention}!")

        # Kirim Embed Voting
        embed_ospek = discord.Embed(
            title="⚖️ SIDANG PENETASAN TELOR ⚖️",
            description=(
                f"Telor busuk {message.author.mention} minta izin netas jadi **Kera Trial**.\n\n"
                "**Warga GEBELKA, silakan tentukan nasibnya!**\n"
                "🍌 = Izinkan Netas\n"
                "🐒 = Biarkan Busuk\n\n"
                "*Catatan: Telor Busuk cuma bisa nonton, gak bisa ngevote.*"
            ),
            color=0xffa500 # Orange
        )
        embed_ospek.set_footer(text="Sidang ditutup dalam 60 detik.")
        if message.author.avatar:
            embed_ospek.set_thumbnail(url=message.author.avatar.url)

        vote_msg = await sidang_channel.send(content=f"@everyone", embed=embed_ospek)
        await vote_msg.add_reaction("🍌")
        await vote_msg.add_reaction("🐒")

        # Nunggu voting (Ganti jadi 10-20 detik aja buat testing)
        await asyncio.sleep(60)

        # Ambil hasil
        try:
            vote_msg = await sidang_channel.fetch_message(vote_msg.id)
        except:
            return

        pisang = discord.utils.get(vote_msg.reactions, emoji="🍌").count - 1
        monyet = discord.utils.get(vote_msg.reactions, emoji="🐒").count - 1

        # Keputusan & Lagu
        if pisang > monyet:
            # LULUS
            await message.author.remove_roles(role_telor_obj)
            await message.author.add_roles(role_kera_obj)

            embed_res = discord.Embed(
                title="🎉 SELAMAT! TELOR BERHASIL NETAS 🎉",
                description=f"{message.author.mention} resmi berevolusi jadi **Kera Trial**!\nSkor Akhir: **{pisang} 🍌 vs {monyet} 🐒**",
                color=0x00ff00
            )
            await sidang_channel.send(embed=embed_res)
            
            # Putar lagu menang
            client.loop.create_task(play_musik_local(message, "lagu_lulus.mp3"))

        else:
            # GAGAL
            embed_res = discord.Embed(
                title="🤢 SIDANG DITOLAK: TETEP BUSUK! 🤢",
                description=f"Mayoritas warga gak setuju {message.author.mention} netas.\nSkor Akhir: **{pisang} 🍌 vs {monyet} 🐒**",
                color=0xff0000
            )
            await sidang_channel.send(embed=embed_res)
            
            # Putar lagu gagal
            client.loop.create_task(play_musik_local(message, "lagu_gagal.mp3"))

         # --- 2. SETUP DATABASE RAPOT DOSA (Kodingan Asli Lu) ---
    db = load_data()
    if user_id not in db:
        db[user_id] = {"username": username,"points": 0, "timeouts": 0, "kicks": 0}
        save_data(db)

    # --- 3. LOGIKA TECH & ROASTING (Kodingan Asli Lu Melanjutkan ke Bawah) ---
    # is_tech_issue = any(kw in content_lower for kw in TECH_KEYWORDS)
    # ...

    # 1. CEK MASALAH TEKNIS DULU
    is_tech_issue = any(kw in content_lower for kw in TECH_KEYWORDS)
    if is_tech_issue:
        print(f"Masuk ke mode tech! Pesan: {message.content}")
        async with message.channel.typing():
            try:
                # 1. Simpan hasil Gemini ke variabel 'tech_response'
                tech_response = get_gemini_response(message.content, "tech")
                
                # 2. Balas chat pake variabel yang bener
                await message.reply(tech_response)
                
                # 3. Masuk VC dan bacain variabel yang sama
                await play_roast_voice(message, tech_response)
                return
            except Exception as e:
                print(f"Error Tech: {e}")
        pass

    # 2. LOGIKA ROASTING & MODERASI
    if contains_kata_kasar(message.content):
        async with message.channel.typing():
            try:
                niat = cek_konteks_pesan(message.content)
                print(f"Konteks: {niat} | Pesan: {message.content}") 
                
                if "TOXIC" in niat:
                    # GANTI PAKE db BUKAN user_stats
                    db[user_id]["points"] += 1
                    
                    if db[user_id]["points"] == 1:
                        save_data(db) # Simpan ke JSON
                        roasted_text = get_gemini_response(message.content, "roast")
                        await message.reply(f"{roasted_text}\n*(wahai manusia yang budiman, hanya mengingatkan.)*")
                    
                    elif db[user_id]["points"] == 2:
                        save_data(db) # Simpan ke JSON
                        warning_text = get_gemini_response(message.content, "warning")
                        await message.reply(f"{warning_text}\n**[FINAL WARNING]**")
                    
                    elif db[user_id]["points"] >= 3:
                        db[user_id]["points"] = 0 
                        db[user_id]["timeouts"] += 1 
                        save_data(db) # Simpan ke JSON sebelum nge-timeout
                        
                        if db[user_id]["timeouts"] < 3:
                            duration = timedelta(minutes=1)
                            await message.author.timeout(duration, reason="Toxic beneran")
                            await message.channel.send(f"**{message.author.name}** dilenyapkan 1 menit karena terlalu toxic. Timeout ke-{db[user_id]['timeouts']}.")
                
                else:
                    chance_nyaut = 1.00
                    if random.random() < chance_nyaut:
                        roasted_text = get_gemini_response(message.content, "roast")
                        await message.reply(roasted_text)
                        # TAMBAHIN INI BIAR DIA MASUK VC PAS ROASTING BIASA
                        await play_roast_voice(message, roasted_text)

            except discord.Forbidden:
                await message.reply("Gue mau eksekusi, tapi role gue kurang tinggi.")
            except Exception as e:
                print(f"Error Moderasi: {e}")

# --- JALANIN BOT ---
client.run('discord_bot_token_anda')