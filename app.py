# app.py
import os
import re
import streamlit as st
import wikipedia
import openai
from dotenv import load_dotenv

# Load .env (if present)
load_dotenv()

# Get API key from environment
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    st.warning("OPENAI_API_KEY not found. Set it in the environment or .env file.")
openai.api_key = OPENAI_API_KEY

# ---- Helper: Safe math evaluator ----
SAFE_MATH_RE = re.compile(r'^[0-9\.\+\-\*\/\%\(\)\s\^]+$')

def is_math_query(text: str) -> bool:
    # If the text contains only math-safe characters and has a digit, consider it math.
    return bool(re.search(r'\d', text)) and SAFE_MATH_RE.fullmatch(text.replace('**','^')) is not None

def safe_eval_math(expr: str):
    """
    Evaluate arithmetic expressions safely.
    Allowed characters: digits, ., +, -, *, /, %, parentheses, ^ (interpreted as **)
    """
    # Normalize caret to python exponent operator
    expr = expr.replace("^", "**")
    # Final safety check
    if not SAFE_MATH_RE.fullmatch(expr.replace("**", "^")):
        raise ValueError("Unsafe characters in expression.")
    # Evaluate in a restricted namespace
    allowed_names = {}
    return eval(expr, {"__builtins__": None}, allowed_names)

# ---- Helper: Wikipedia lookup ----
def wiki_summary(query: str, sentences: int = 2):
    try:
        page = wikipedia.page(query, auto_suggest=True)
        return page.summary[:2000]  # truncate as safety
    except wikipedia.DisambiguationError as e:
        # choose first option
        try:
            first = e.options[0]
            page = wikipedia.page(first)
            return f"Note: disambiguation used -> {first}\n\n" + page.summary[:2000]
        except Exception:
            return "Multiple possible pages found; try a more specific query."
    except wikipedia.PageError:
        return None
    except Exception as e:
        return f"Wikipedia error: {e}"

# ---- Helper: OpenAI chat fallback ----
def openai_chat(prompt: str):
    """
    Uses OpenAI ChatCompletion (classic API). If you have a different client installed,
    this should still work for many local installs. Adjust if your openai package uses different API.
    """
    try:
        # Classic ChatCompletion approach
        resp = openai.ChatCompletion.create(
            model="gpt-4o-mini",  # or "gpt-4o", "gpt-4", "gpt-3.5-turbo" depending on your access
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=800,
        )
        return resp["choices"][0]["message"]["content"].strip()
    except Exception as e:
        # If classic call fails, try a simpler completions fallback
        try:
            resp = openai.Completion.create(
                model="text-davinci-003",
                prompt=prompt,
                temperature=0.2,
                max_tokens=800,
            )
            return resp["choices"][0]["text"].strip()
        except Exception as e2:
            return f"OpenAI API error: {e} / {e2}"

# ---- Streamlit UI ----
st.set_page_config(page_title="Simple Multi-Tool Chatbot", page_icon="🤖")
st.title("Simple Multi-Tool Chatbot")
st.markdown(
    """
    This bot tries to:
    - Evaluate math expressions locally,
    - Fetch short Wikipedia summaries for factual queries,
    - Use OpenAI chat for everything else.
    """
)

if not OPENAI_API_KEY:
    st.error("No OpenAI API key found. Please set OPENAI_API_KEY in your environment or .env before using the chat.")
    st.stop()

if "history" not in st.session_state:
    st.session_state.history = []

query = st.text_input("Ask me something (math, wiki, or general):", key="input_query")

if st.button("Send") and query:
    with st.spinner("Deciding which tool to use..."):
        answer = None
        tool_used = None

        # 1) Math detector
        try:
            if is_math_query(query):
                try:
                    val = safe_eval_math(query)
                    answer = f"**(math)**\nResult: `{val}`"
                    tool_used = "math"
                except Exception as me:
                    answer = f"Math eval error: {me}"
                    tool_used = "math-error"
        except Exception:
            # proceed to other tools if detection fails
            pass

        # 2) Wikipedia (only if not math)
        if answer is None:
            # Heuristic: if the query looks like "Who is", "What is", "Tell me about", try wiki
            lowerq = query.strip().lower()
            if any(lowerq.startswith(prefix) for prefix in ("who", "what", "when", "where", "tell me about", "define", "about")):
                w = wiki_summary(query, sentences=2)
                if w:
                    answer = f"**(wikipedia)**\n{w}"
                    tool_used = "wikipedia"
                else:
                    # no wiki match; fall back to OpenAI
                    answer = None

        # 3) Fallback: OpenAI chat
        if answer is None:
            tool_used = "openai"
            answer = openai_chat(query)

        # Save to history
        st.session_state.history.append({"question": query, "answer": answer, "tool": tool_used})

# Show conversation
for turn in reversed(st.session_state.history[-10:]):
    st.markdown(f"**You:** {turn['question']}")
    st.markdown(f"**Bot ({turn['tool']}):** {turn['answer']}")
    st.write("---")

# Small footer
st.caption("This is a local demo. Be careful with secrets and do not paste private data.")
