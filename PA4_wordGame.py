import json
import re

import pandas as pd
import streamlit as st
from google import genai
from google.genai import types

STUDENT_NAME = "ณัชชา มงคลบายศรี" 
STUDENT_ID = "6940071422"
MODEL = "gemini-3.5-flash"  
MAX_STRIKES = 3
RULE = (
    "The word must START with the LAST LETTER of the previous word, "
    "and must have the SAME NUMBER OF LETTERS or MORE than the previous word."
)


client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])


def ask_gemini(prompt: str):
    """Call Gemini and parse a JSON answer. Returns None on failure."""
    try:
        resp = client.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.2, response_mime_type="application/json"
            ),
        )
        text = re.sub(r"^```(?:json)?|```$", "", resp.text.strip()).strip()
        return json.loads(text)
    except Exception as e:  
        st.session_state.msg = ("error", f"Gemini error: {e}")
        return None


def referee(word, prev, used):
    prompt = f"""You are the strict referee of an English word-chain game.
Reference dictionary: Merriam-Webster / Oxford.
Rule: {RULE}
Previous word: {prev or 'none (this is the first word, any valid word is OK)'}
Words already used: {used}
Player's word: "{word}"

Return ONLY a JSON object with keys:
- valid (bool): a real single English word found in the dictionary; no proper nouns, abbreviations, or phrases
- chain_ok (bool): follows the rule (true if first word)
- repeated (bool): already in the used list
- word (string): normalized spelling
- difficulty (int 1-5): 1 = very common, 5 = very rare
- reason (string): short explanation if rejected, otherwise ""
"""
    return ask_gemini(prompt)


def check_rules(word, prev, used):
    """Return a reason string if the word breaks a rule, else None."""
    w = word.strip().lower()
    if not w.isalpha():
        return "Use letters only (one word, no spaces or numbers)."
    if w in [u.lower() for u in used]:
        return "Word already used."
    if prev:
        if w[0] != prev[-1].lower():
            return f"The word must start with “{prev[-1].upper()}”."
        if len(w) < len(prev):
            return f"The word needs at least {len(prev)} letters (the last word had {len(prev)})."
    return None


def points(word, difficulty):
    return len(word) + (int(difficulty) - 1) * 2 


# ---------- state ----------
def reset_game():
    st.session_state.history = []
    st.session_state.score = 0
    st.session_state.strikes = 0
    st.session_state.last_word = None
    st.session_state.over = False
    st.session_state.new_record = False
    st.session_state.msg = None

def finish_game():
    st.session_state.new_record = (
        st.session_state.score > st.session_state.high
    )
    st.session_state.high = max(st.session_state.high, st.session_state.score)
    st.session_state.over = True

def strike(reason):
    st.session_state.strikes += 1
    st.session_state.msg = ("warning", reason or "Invalid move")
    if st.session_state.strikes >= MAX_STRIKES:
        finish_game()

if "history" not in st.session_state:
    st.session_state.high = 0
    reset_game()



@st.dialog("Game over")
def results_dialog():
    words = [h["word"] for h in st.session_state.history]
    if st.session_state.new_record:
        st.success("🏆 New high score!")
    c1, c2 = st.columns(2)
    c1.metric("Score", st.session_state.score)
    c2.metric("High score", st.session_state.high)
    c3, c4 = st.columns(2)
    c3.metric("Words", len(words))
    c4.metric("Longest word", max(words, key=len) if words else "-")
    #if words:
    #    st.caption("Your chain")
    #    st.write(" → ".join(words))
    if st.button("New game", type="primary", key="new_game_popup"):
        reset_game()
        st.rerun()

# ---------- UI ----------
st.set_page_config(page_title="Word Chain", page_icon="🔗")
# blur the page behind the pop-up (falls back to a plain dim if unsupported)
st.markdown(
    "<style>div[data-testid='stDialog']{backdrop-filter: blur(6px);}</style>",
    unsafe_allow_html=True,
)
st.sidebar.caption(f"Made by {STUDENT_NAME} ID: {STUDENT_ID}")

st.title("🔗 Word Chain Challenge")
c1, c2, c3 = st.columns(3)
c1.metric("Score", st.session_state.score)
c2.metric("High score", st.session_state.high)
c3.metric("Strikes", f"{st.session_state.strikes}/{MAX_STRIKES}")
st.caption(RULE)

if st.session_state.get("msg"):  # show messages that survive st.rerun()
    kind, text = st.session_state.msg
    getattr(st, kind)(text)
    st.session_state.msg = None
    

if not st.session_state.over:
    last = st.session_state.last_word
    if last:
        st.info(
            f"Last word: **{last}** → your word must start with "
            f"**{last[-1].upper()}** and have **{len(last)}+ letters**."
        )
    else:
        st.info("Type any word to start your chain")
    with st.form("play", clear_on_submit=True):
        word = st.text_input("Your word").strip()
        go = st.form_submit_button("Play")

    if go and word:
        used = [h["word"] for h in st.session_state.history]
        broken = check_rules(word, last, used)
        if broken:
            strike(broken)
        else:
            verdict = referee(word, last, used)
            if verdict:
                if verdict["valid"] and verdict["chain_ok"] and not verdict["repeated"]:
                    pts = points(verdict["word"], verdict["difficulty"])
                    st.session_state.score += pts
                    st.session_state.history.append(
                        {"word": verdict["word"], "letters": len(verdict["word"]),
                         "difficulty": verdict["difficulty"], "points": pts}
                    )
                    st.session_state.last_word = verdict["word"]
    
                else:
                    strike(verdict.get("reason") or "Not accepted as a valid move.")
        st.rerun()

if st.session_state.history:
    df = pd.DataFrame(st.session_state.history)
    st.dataframe(df, hide_index=True)
    st.download_button("Download history (CSV)", df.to_csv(index=False).encode("utf-8-sig"),
                       "wordchain_history.csv", "text/csv")

if not st.session_state.over:
    if st.button("End game"):
        finish_game()
        st.rerun()
else:
    results_dialog()
    if st.button("New game", key="new_game_page"):  # still here if the pop-up was closed
        reset_game()
        st.rerun()
