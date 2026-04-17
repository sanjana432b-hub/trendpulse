from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import pandas as pd
import io
from collections import Counter
import jwt, datetime

app = FastAPI()

# ---------------- CORS ----------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- AUTH ----------------
SECRET = "trendpulse_secret"
security = HTTPBearer()

users = {}  # temporary storage

def create_token(username):
    return jwt.encode(
        {
            "user": username,
            "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=2)
        },
        SECRET,
        algorithm="HS256"
    )

def verify_token(token):
    try:
        return jwt.decode(token, SECRET, algorithms=["HS256"])["user"]
    except:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

# ---------------- SIGNUP ----------------
@app.post("/signup")
def signup(data: dict):
    if data["username"] in users:
        return {"error": "User already exists"}
    users[data["username"]] = data["password"]
    return {"msg": "User created successfully"}

# ---------------- LOGIN ----------------
@app.post("/login")
def login(data: dict):
    if users.get(data["username"]) != data["password"]:
        return {"error": "Invalid credentials"}
    token = create_token(data["username"])
    return {"token": token}

# ---------------- GLOBAL STORAGE ----------------
latest_data = {}

# ---------------- SENTIMENT ----------------
def sentiment(text):
    text = str(text).lower()

    pos = ["good","best","awesome","great","love","nice","👍","🔥","accha","mast"]
    neg = ["bad","worst","issue","problem","poor","😡","👎","bekar","kharab"]

    score = 0
    for w in pos:
        if w in text: score += 1
    for w in neg:
        if w in text: score -= 1

    if score > 0: return "Positive"
    elif score < 0: return "Negative"
    return "Neutral"

# ---------------- ISSUE ----------------
def detect_issue(text):
    issues = ["battery","delivery","price","quality","screen","performance"]
    text = str(text).lower()
    for i in issues:
        if i in text:
            return i
    return "general"

# ---------------- ANALYZE ----------------
@app.post("/analyze")
async def analyze(
    file: UploadFile = File(...),
    creds: HTTPAuthorizationCredentials = Depends(security)
):
    global latest_data

    verify_token(creds.credentials)

    try:
        content = await file.read()

        try:
            df = pd.read_excel(io.BytesIO(content), engine="openpyxl")
        except:
            df = pd.read_csv(io.BytesIO(content))

        df.columns = [c.lower().strip() for c in df.columns]

        review_col = next((c for c in df.columns if "review" in c), None)
        product_col = next((c for c in df.columns if "product" in c), None)
        date_col = next((c for c in df.columns if "date" in c), None)

        if not review_col:
            return {"error": "Review column missing"}

        if not product_col:
            df["product"] = "General"
            product_col = "product"

        df["review"] = df[review_col].astype(str)
        df["product"] = df[product_col]
        df["date"] = pd.to_datetime(df[date_col], errors="coerce") if date_col else pd.Timestamp.today()

        # SENTIMENT
        df["sentiment"] = df["review"].apply(sentiment)
        df["issue"] = df["review"].apply(detect_issue)

        total = len(df)

        sentiment_counts = df["sentiment"].value_counts()

        positive_pct = round((sentiment_counts.get("Positive",0)/total)*100,1)
        negative_pct = round((sentiment_counts.get("Negative",0)/total)*100,1)
        neutral_pct = round((sentiment_counts.get("Neutral",0)/total)*100,1)

        # PRODUCT STATS
        product_group = df.groupby("product")
        product_stats = {}

        for p, g in product_group:
            pos = (g["sentiment"]=="Positive").sum()
            neg = (g["sentiment"]=="Negative").sum()
            neu = (g["sentiment"]=="Neutral").sum()
            total_p = len(g)

            product_stats[p] = {
                "positive": round((pos/total_p)*100,1),
                "negative": round((neg/total_p)*100,1),
                "neutral": round((neu/total_p)*100,1),
                "total": total_p
            }

        product_score = {p: v["positive"] - v["negative"] for p,v in product_stats.items()}

        best = max(product_score, key=product_score.get)
        worst = min(product_score, key=product_score.get)
        moderate = min(product_score, key=lambda x: abs(product_score[x]))

        # TREND
        trend_df = df.groupby(df["date"].dt.date)["sentiment"].apply(
            lambda x:(x=="Negative").sum()
        ).reset_index()

        trend = {
            "labels": trend_df["date"].astype(str).tolist(),
            "values": trend_df["sentiment"].tolist()
        }

        # COMPARISON
        comparison = {
            "labels": list(product_stats.keys()),
            "values": [v["negative"] for v in product_stats.values()]
        }

        # PIE
        pie = {
            "labels": ["Positive","Negative","Neutral"],
            "values": [positive_pct, negative_pct, neutral_pct]
        }

        # ROOT CAUSE
        root = Counter(df["issue"]).most_common(1)[0][0]

        # SUMMARY
        summary = f"""
        {negative_pct}% negative reviews detected.
        Main issue: {root}.
        Best: {best}, Worst: {worst}.
        """

        # ALERT
        if negative_pct > 50:
            alert = {"level":"RED","color":"#ef4444","msg":"Critical issues"}
        elif negative_pct > 25:
            alert = {"level":"YELLOW","color":"#facc15","msg":"Moderate complaints"}
        else:
            alert = {"level":"BLUE","color":"#38bdf8","msg":"Healthy"}

        latest_data = {"best": best, "worst": worst, "issue": root}

        return {
            "overview":{
                "total": total,
                "positive_pct": positive_pct,
                "negative_pct": negative_pct,
                "neutral_pct": neutral_pct,
                "best_product": best,
                "worst_product": worst,
                "moderate_product": moderate
            },
            "product_stats": product_stats,
            "analytics":{
                "trend": trend,
                "comparison": comparison,
                "pie": pie
            },
            "insights":{
                "root_cause": root,
                "summary": summary
            },
            "alert": alert
        }

    except Exception as e:
        return {"error": str(e)}

# ---------------- CHAT ----------------
@app.post("/chat")
async def chat(
    data: dict,
    creds: HTTPAuthorizationCredentials = Depends(security)
):
    verify_token(creds.credentials)

    msg = data.get("message","").lower()

    if "best" in msg:
        return {"reply": f"Best product is {latest_data.get('best')}"}
    if "worst" in msg:
        return {"reply": f"Worst product is {latest_data.get('worst')}"}
    if "issue" in msg:
        return {"reply": f"Main issue is {latest_data.get('issue')}"}

    return {"reply": "Ask about best, worst or issues"}