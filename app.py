import streamlit as st
import sqlite3
import os
import re
import yaml
import streamlit_authenticator as stauth
from openai import OpenAI

# ================= 0. 自动生成配置文件与数据库 =================
CONFIG_PATH = 'config.yaml'

# 1. 如果找不到配置文件，自动生成一个（账号 admin，密码 123456）
if not os.path.exists(CONFIG_PATH):
    config_data = {
        'credentials': {
            'usernames': {
                'admin': {
                    'email': 'admin@example.com',
                    'name': '管理员',
                    'password': '123456'
                }
            }
        },
        'cookie': {
            'expiry_days': 30,
            'key': 'a_very_secret_random_key_123456',
            'name': 'philosopher_cookie'
        }
    }
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        yaml.dump(config_data, f, allow_unicode=True)

# 2. 自动建数据库
DB_PATH = "app_data.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS chat_history (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS wise_lessons (username TEXT PRIMARY KEY, lessons TEXT NOT NULL DEFAULT '')''')
    conn.commit()
    conn.close()

def save_message(username, role, content):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO chat_history (username, role, content) VALUES (?, ?, ?)", (username, role, content))
    conn.commit()
    conn.close()

def load_history(username):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT role, content FROM chat_history WHERE username = ? ORDER BY id ASC", (username,))
    rows = c.fetchall()
    conn.close()
    return [{"role": r, "content": c} for r, c in rows]

def update_wise_lessons(username, new_lesson):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO wise_lessons (username, lessons) VALUES (?, '')", (username,))
    c.execute("UPDATE wise_lessons SET lessons = lessons || ? WHERE username = ?", (f"\n- {new_lesson}", username))
    conn.commit()
    conn.close()

def get_wise_lessons(username):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT lessons FROM wise_lessons WHERE username = ?", (username,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else ""

# ================= 1. 登录验证 =================
with open(CONFIG_PATH, 'r', encoding='utf-8') as file:
    config = yaml.load(file, Loader=yaml.SafeLoader)

authenticator = stauth.Authenticate(
    config['credentials'],
    config['cookie']['name'],
    config['cookie']['key'],
    config['cookie']['expiry_days']
)

authenticator.login(location='main')

authentication_status = st.session_state.get("authentication_status")
name = st.session_state.get("name")
username = st.session_state.get("username")

if authentication_status is False:
    st.error('用户名或密码错误')
    st.stop()
elif authentication_status is None or authentication_status is False:
    st.warning('请输入用户名和密码 (默认 admin / 123456)')
    st.stop()
elif authentication_status is True:
    pass 

# ================= 2. 页面设置与公共书库 =================
st.set_page_config(page_title="哲人王 vs 智者", layout="centered")
init_db()

authenticator.logout('退出登录', 'sidebar')
st.sidebar.write(f"👤 当前用户：**{name}**")
st.sidebar.markdown("---")

api_key = st.sidebar.text_input("输入 DeepSeek API Key", type="password")

PHILO_DIR = "library/philo_public"
WISE_DIR = "library/wise_public"
os.makedirs(PHILO_DIR, exist_ok=True)
os.makedirs(WISE_DIR, exist_ok=True)

# ---- 哲人王喂书 ----
st.sidebar.subheader("📚 给哲人王喂书 (公共)")
philo_files = st.sidebar.file_uploader("上传哲学书籍 (TXT)", type=["txt"], accept_multiple_files=True, key="philo_book")
if philo_files:
    for pf in philo_files:
        file_path = os.path.join(PHILO_DIR, pf.name)
        if os.path.exists(file_path): # 防覆盖机制
            base_name, ext = os.path.splitext(pf.name)
            file_path = os.path.join(PHILO_DIR, f"{base_name}_{name}{ext}") 
        
        # 自动兼容 UTF-8 和 GBK 编码
        raw_data = pf.getvalue()
        try:
            text_content = raw_data.decode("utf-8")
        except UnicodeDecodeError:
            text_content = raw_data.decode("gbk", errors="ignore")
            
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(text_content)
    st.sidebar.success(f"✅ 已加入哲人王书库！")

philo_books = os.listdir(PHILO_DIR)
if philo_books:
    with st.sidebar.expander(f"📖 哲人王书库 (共 {len(philo_books)} 本)"):
        for b in philo_books: st.write(f"- {b.replace('.txt', '')}")

# ---- 现实智者喂书 ----
st.sidebar.subheader("📕 给现实智者喂书 (公共)")
wise_files = st.sidebar.file_uploader("上传世俗/经验书籍 (TXT)", type=["txt"], accept_multiple_files=True, key="wise_book")
if wise_files:
    for wf in wise_files:
        file_path = os.path.join(WISE_DIR, wf.name)
        if os.path.exists(file_path):
            base_name, ext = os.path.splitext(wf.name)
            file_path = os.path.join(WISE_DIR, f"{base_name}_{name}{ext}")
            
        # 自动兼容 UTF-8 和 GBK 编码
        raw_data = wf.getvalue()
        try:
            text_content = raw_data.decode("utf-8")
        except UnicodeDecodeError:
            text_content = raw_data.decode("gbk", errors="ignore")

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(text_content)
    st.sidebar.success(f"✅ 已加入智者书库！")

wise_books = os.listdir(WISE_DIR)
if wise_books:
    with st.sidebar.expander(f"📖 智者书库 (共 {len(wise_books)} 本)"):
        for b in wise_books: st.write(f"- {b.replace('.txt', '')}")

if not api_key:
    st.info("请先在左侧填入 DeepSeek API Key 才能开始辩论。")
    st.stop()

client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")

# ================= 3. 检索书籍 =================
def search_books(query, directory):
    if not os.path.exists(directory) or not os.listdir(directory): return "（暂无书籍参考）"
    keywords = [word for word in re.sub(r'[^\w\s]', '', query).split() if len(word) > 1]
    scored_results = []
    for filename in os.listdir(directory):
        if filename.endswith(".txt"):
            filepath = os.path.join(directory, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read()
            except UnicodeDecodeError:
                with open(filepath, "r", encoding="gbk", errors="ignore") as f:
                    content = f.read()
                    
            paragraphs = [p.strip() for p in re.split(r'\n+', content) if len(p.strip()) > 20]
            for p in paragraphs:
                score = sum(1 for w in keywords if w in p)
                if score > 0:
                    book_title = filename.replace('.txt', '').split('_')[0] 
                    scored_results.append((score, f"《{book_title}》中的内容：{p}"))
    scored_results.sort(key=lambda x: x[0], reverse=True)
    return "\n\n".join([text for score, text in scored_results[:3]]) if scored_results else "（书中无直接相关原文）"

# ================= 4. 聊天与自动辩论 =================
if "messages" not in st.session_state:
    st.session_state.messages = load_history(username)

for msg in st.session_state.messages:
    avatar = "🙋‍♂️" if msg["role"] == "user" else ("🧙‍♂️" if "哲人王" in msg["content"] else "🧓")
    with st.chat_message(msg["role"], avatar=avatar):
        st.markdown(msg["content"])

st.markdown("---")
mode = st.radio("下一步行动：", ["🎭 让他们继续争辩 (自动对线)", "🙋‍♂️ 我要表达自己的观点"], horizontal=True)

if mode == "🙋‍♂️ 我要表达自己的观点":
    user_input = st.chat_input("输入你的观点，或者提出新的问题...")
    if user_input:
        save_message(username, "user", user_input)
        st.session_state.messages.append({"role": "user", "content": user_input})
        st.rerun()

elif mode == "🎭 让他们继续争辩 (自动对线)":
    if len(st.session_state.messages) == 0:
        st.info("💡 还没有话题，请先切换模式提出第一个问题！")
    else:
        if st.button("▶️ 点击让它们继续吵！"):
            last_msg = st.session_state.messages[-1]["content"]
            last_speaker = "用户"
            last_content = last_msg
            
            if "哲人王" in last_msg:
                last_speaker, last_content = "哲人王", last_msg.replace("**哲人王**：\n\n", "")
            elif "现实智者" in last_msg:
                last_speaker, last_content = "现实智者", last_msg.replace("**现实智者**：\n\n", "")

            if last_speaker in ["用户", "现实智者"]:
                with st.chat_message("assistant", avatar="🧙‍♂️"):
                    with st.spinner("哲人王正在翻阅书库..."):
                        book_context = search_books(last_content, PHILO_DIR)
                        philo_sys = f"你是一个精神世界的哲人王。参考书籍：{book_context}。刚才对方说：{last_content}。请进行哲学反驳。"
                        resp = client.chat.completions.create(model="deepseek-chat", messages=[{"role": "system", "content": philo_sys}, {"role": "user", "content": "请开始发言。"}])
                        philo_text = resp.choices[0].message.content
                        st.markdown(f"**哲人王**：\n\n{philo_text}")
                save_message(username, "assistant", f"**哲人王**：\n\n{philo_text}")
                st.session_state.messages.append({"role": "assistant", "content": f"**哲人王**：\n\n{philo_text}"})
                st.rerun()

            elif last_speaker == "哲人王":
                with st.chat_message("assistant", avatar="🧓"):
                    with st.spinner("现实智者正在查阅生存法则..."):
                        past_lessons = get_wise_lessons(username)
                        wise_book_context = search_books(last_content, WISE_DIR)
                        wise_sys = f"你是一个现实智者。经验：{past_lessons}。参考书籍：{wise_book_context}。刚才哲人王说：{last_content}。请用世俗经验反驳他。"
                        resp = client.chat.completions.create(model="deepseek-chat", messages=[{"role": "system", "content": wise_sys}, {"role": "user", "content": "请开始反驳。"}])
                        wise_text = resp.choices[0].message.content
                        st.markdown(f"**现实智者**：\n\n{wise_text}")
                save_message(username, "assistant", f"**现实智者**：\n\n{wise_text}")
                st.session_state.messages.append({"role": "assistant", "content": f"**现实智者**：\n\n{wise_text}"})
                st.rerun()