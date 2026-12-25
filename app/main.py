import streamlit as st
import os
import uuid
from pathlib import Path
from datetime import datetime

from core.extractor import extract_text
from core.speech import create_audio


# ---------------- CONFIGURATION ----------------

st.set_page_config(
    page_title="Audiobook Studio",
    page_icon="🎧",
    layout="wide",
    initial_sidebar_state="expanded"
)

OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)

VOICES = {
    "Guy — American English": "en-US-GuyNeural",
    "Jenny — American English": "en-US-JennyNeural",
    "Ryan — British English": "en-GB-RyanNeural",
    "Sonia — British English": "en-GB-SoniaNeural"
}


# ---------------- CUSTOM DESIGN ----------------

st.markdown("""
<style>

@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
}

.stApp {
    background: #101114;
    color: #F5F5F5;
}

[data-testid="stSidebar"] {
    background: #17181D;
    border-right: 1px solid #292A32;
}

[data-testid="stSidebar"] > div:first-child {
    padding-top: 2rem;
}

h1, h2, h3 {
    color: #F5F5F5 !important;
}

p, label {
    color: #A1A1AA;
}

.hero {
    padding: 30px;
    border: 1px solid #30313B;
    border-radius: 18px;
    background: linear-gradient(135deg, #242033, #17181D 70%);
    margin-bottom: 25px;
}

.hero h1 {
    font-size: 38px;
    margin-bottom: 8px;
}

.hero p {
    font-size: 15px;
}

.card {
    background: #191A20;
    border: 1px solid #30313B;
    border-radius: 14px;
    padding: 22px;
    margin-bottom: 16px;
}

.card-title {
    color: #A1A1AA;
    font-size: 13px;
    margin-bottom: 12px;
}

.card-value {
    color: #F5F5F5;
    font-size: 27px;
    font-weight: 700;
}

.section-title {
    font-size: 22px;
    font-weight: 700;
    margin-top: 30px;
    margin-bottom: 15px;
}

.stButton > button {
    background: #A78BFA;
    color: #15121F;
    border: none;
    border-radius: 9px;
    font-weight: 700;
    padding: 11px 20px;
    width: 100%;
}

.stButton > button:hover {
    background: #B9A5FF;
    color: #15121F;
}

.stTextInput input,
.stSelectbox div[data-baseweb="select"],
.stFileUploader section {
    background: #202127;
    border-color: #353641;
}

div[data-testid="stFileUploader"] {
    background: #191A20;
    border: 1px dashed #55516B;
    border-radius: 14px;
    padding: 15px;
}

hr {
    border-color: #30313B;
}

</style>
""", unsafe_allow_html=True)


# ---------------- SIDEBAR ----------------

with st.sidebar:

    st.markdown("""
    <div style="padding: 10px 0 30px 0;">
        <div style="font-size: 30px;">🎧</div>
        <div style="font-size: 21px; font-weight: 700; color: white;">
            Audiobook Studio
        </div>
        <div style="font-size: 12px; color: #92929D;">
            YOUR PERSONAL AUDIO WORKSPACE
        </div>
    </div>
    """, unsafe_allow_html=True)

    page = st.radio(
        "WORKSPACE",
        [
            "Dashboard",
            "Create Audiobook",
            "My Library",
            "Settings"
        ],
        label_visibility="visible"
    )

    st.markdown("---")

    st.markdown("""
    <div style="color: #777783; font-size: 12px;">
        AUDIOBOOK STUDIO<br>
        Version 0.2.0<br><br>
        Made for book lovers.
    </div>
    """, unsafe_allow_html=True)


# ---------------- HELPERS ----------------

def get_library():

    files = list(OUTPUT_DIR.glob("*.mp3"))

    return sorted(
        files,
        key=lambda file: file.stat().st_mtime,
        reverse=True
    )


def display_header(title, subtitle):

    st.markdown(f"""
    <div class="hero">
        <h1>{title}</h1>
        <p>{subtitle}</p>
    </div>
    """, unsafe_allow_html=True)


# ---------------- DASHBOARD ----------------

if page == "Dashboard":

    display_header(
        "Your Audio Workspace",
        "Transform written stories into immersive listening experiences."
    )

    library = get_library()

    total_books = len(library)

    total_size = sum(
        file.stat().st_size for file in library
    ) / (1024 * 1024)

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown(f"""
        <div class="card">
            <div class="card-title">AUDIOBOOKS CREATED</div>
            <div class="card-value">{total_books}</div>
        </div>
        """, unsafe_allow_html=True)

    with col2:
        st.markdown(f"""
        <div class="card">
            <div class="card-title">STORAGE USED</div>
            <div class="card-value">{total_size:.1f} MB</div>
        </div>
        """, unsafe_allow_html=True)

    with col3:
        st.markdown("""
        <div class="card">
            <div class="card-title">AVAILABLE FORMATS</div>
            <div class="card-value">3</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown('<div class="section-title">Quick Actions</div>',
                unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("""
        <div class="card">
            <h3>🎙️ Create an Audiobook</h3>
            <p>Upload a book and choose your narrator.</p>
        </div>
        """, unsafe_allow_html=True)

        if st.button("Start Creating →"):
            st.session_state["page_override"] = "Create Audiobook"
            st.rerun()

    with col2:
        st.markdown("""
        <div class="card">
            <h3>📚 Your Library</h3>
            <p>Explore your previously generated audiobooks.</p>
        </div>
        """, unsafe_allow_html=True)

        if st.button("Open Library →"):
            st.session_state["page_override"] = "My Library"
            st.rerun()

    st.markdown('<div class="section-title">Recently Created</div>',
                unsafe_allow_html=True)

    if library:

        for file in library[:5]:

            st.markdown(f"""
            <div class="card">
                <b>🎧 {file.stem}</b><br>
                <span style="color:#92929D;font-size:12px;">
                    {datetime.fromtimestamp(file.stat().st_mtime).strftime("%d %b %Y, %I:%M %p")}
                </span>
            </div>
            """, unsafe_allow_html=True)

    else:
        st.info("Your library is empty. Create your first audiobook!")


# ---------------- CREATE AUDIOBOOK ----------------

elif page == "Create Audiobook":

    display_header(
        "Create Audiobook",
        "Bring your favourite books to life with AI-powered narration."
    )

    st.markdown('<div class="section-title">01 — Upload your book</div>',
                unsafe_allow_html=True)

    uploaded_file = st.file_uploader(
        "Choose a document",
        type=["pdf", "epub", "txt"],
        help="Supported formats: PDF, EPUB and TXT."
    )

    st.markdown('<div class="section-title">02 — Choose your narrator</div>',
                unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        narrator_name = st.selectbox(
            "Voice",
            list(VOICES.keys())
        )

    with col2:
        st.selectbox(
            "Output format",
            ["MP3"],
            disabled=True
        )

    voice = VOICES[narrator_name]

    st.markdown('<div class="section-title">03 — Generate</div>',
                unsafe_allow_html=True)

    st.info(
        "Current prototype limit: 50,000 characters per generation."
    )

    if uploaded_file:

        st.success(f"Selected: {uploaded_file.name}")

        if st.button("✨ Generate Audiobook", key="generate"):

            try:

                with st.spinner("Reading your book..."):

                    text = extract_text(uploaded_file)

                if not text or not text.strip():
                    st.error("No readable text was found.")
                    st.stop()

                if len(text) > 50000:
                    st.warning(
                        "Only the first 50,000 characters will be processed."
                    )

                st.write(f"Characters detected: {len(text):,}")

                output_path = OUTPUT_DIR / (
                    f"{uuid.uuid4().hex}.mp3"
                )

                progress = st.progress(0)

                progress.progress(20)

                with st.spinner("Generating narration..."):

                    create_audio(
                        text[:50000],
                        str(output_path),
                        voice
                    )

                progress.progress(100)

                st.success("Your audiobook is ready!")

                st.markdown('<div class="section-title">Your Audiobook</div>',
                            unsafe_allow_html=True)

                st.audio(str(output_path), format="audio/mp3")

                with open(output_path, "rb") as audio:

                    st.download_button(
                        "⬇ Download Audiobook",
                        data=audio,
                        file_name=f"{Path(uploaded_file.name).stem}.mp3",
                        mime="audio/mpeg"
                    )

            except Exception as error:

                st.error(f"Generation failed: {error}")


# ---------------- LIBRARY ----------------

elif page == "My Library":

    display_header(
        "My Library",
        "All your generated audiobooks, in one place."
    )

    library = get_library()

    st.write(f"**{len(library)} audiobooks**")

    if library:

        for file in library:

            with st.container(border=True):

                col1, col2 = st.columns([4, 1])

                with col1:

                    st.markdown(f"### 🎧 {file.stem}")

                    st.caption(
                        f"Created: {datetime.fromtimestamp(file.stat().st_mtime).strftime('%d %B %Y')}"
                    )

                    st.audio(str(file), format="audio/mp3")

                with col2:

                    with open(file, "rb") as audio:

                        st.download_button(
                            "Download",
                            data=audio,
                            file_name=file.name,
                            mime="audio/mpeg",
                            key=file.name
                        )

    else:

        st.info("No audiobooks yet. Your creations will appear here.")


# ---------------- SETTINGS ----------------

elif page == "Settings":

    display_header(
        "Settings",
        "Manage your Audiobook Studio workspace."
    )

    st.markdown("### Application")

    st.write("Version: 0.2.0")
    st.write("Engine: Microsoft Edge TTS")
    st.write("Storage: Local")

    st.markdown("### Supported documents")

    st.write("- PDF")
    st.write("- EPUB")
    st.write("- TXT")

    st.markdown("### Storage")

    st.write(f"Output directory: `{OUTPUT_DIR.resolve()}`")

    st.info(
        "Your audiobooks are currently stored locally on your computer."
    )


# ---------------- PAGE NAVIGATION FIX ----------------

if "page_override" in st.session_state:

    override = st.session_state.pop("page_override")

    st.session_state["_navigation_target"] = override

    st.rerun()