import re
from typing import Any

# Verified in-app routes in FinSphere AI – FraudShield (from frontend/src/App.tsx & Sidebar.tsx)
VERIFIED_ROUTES: list[dict[str, str]] = [
    {"route": "/", "label": "Open Dashboard", "label_bn": "ড্যাশবোর্ড খুলুন", "topic": "dashboard"},
    {"route": "/recipient-lookup", "label": "Open Recipient Lookup", "label_bn": "প্রাপক যাচাই খুলুন", "topic": "recipient_lookup"},
    {"route": "/users", "label": "Open System Users", "label_bn": "ব্যবহারকারী তালিকা খুলুন", "topic": "system_users"},
    {"route": "/devices", "label": "Open Devices", "label_bn": "ডিভাইস পেজ খুলুন", "topic": "devices"},
    {"route": "/connectors", "label": "Open Connectors", "label_bn": "ব্যাংক ও MFS কানেক্টর খুলুন", "topic": "connectors"},
    {"route": "/services", "label": "Open Services", "label_bn": "সার্ভিস স্ট্যাটাস খুলুন", "topic": "services"},
    {"route": "/policies", "label": "Open Security Policies", "label_bn": "নিরাপত্তা নীতি খুলুন", "topic": "security_policies"},
    {"route": "/sessions", "label": "Open Sessions", "label_bn": "অ্যাক্টিভ সেশন খুলুন", "topic": "sessions"},
    {"route": "/transactions", "label": "Open Transaction History", "label_bn": "লেনদেনের ইতিহাস খুলুন", "topic": "transactions"},
    {"route": "/investigation", "label": "Open Fraud Investigation", "label_bn": "ফ্রড তদন্ত খুলুন", "topic": "investigation"},
    {"route": "/graph", "label": "Open Graph Network", "label_bn": "গ্রাফ নেটওয়ার্ক খুলুন", "topic": "graph_network"},
    {"route": "/alerts", "label": "Open Security Alerts", "label_bn": "নিরাপত্তা সতর্কতা খুলুন", "topic": "alerts"},
    {"route": "/audit-logs", "label": "Open Audit Logs", "label_bn": "অডিট লগ খুলুন", "topic": "audit_logs"},
    {"route": "/analytics", "label": "Open Financial Analytics", "label_bn": "আর্থিক বিশ্লেষণ খুলুন", "topic": "analytics"},
    {"route": "/profile", "label": "Open Profile & Settings", "label_bn": "প্রোফাইল ও সেটিংস খুলুন", "topic": "profile_settings"},
]

# Source-grounded Knowledge Base covering all 14 required documentation sections
KNOWLEDGE_BASE_ENTRIES: list[dict[str, Any]] = [
    {
        "topic": "overview",
        "title": "1. Website Overview — What is FinSphere AI – FraudShield?",
        "route": "/",
        "keywords": [
            "what is fraudshield", "purpose", "about", "overview", "website", "platform",
            "finsphere", "glitchcraft", "new user", "introduction", "explain this website",
            "কি", "ফ্রডশিল্ড", "ওয়েবসাইট", "উদ্দেশ্য", "কাজ কি",
        ],
        "en": (
            "### What is FinSphere AI – FraudShield?\n"
            "**FinSphere AI – FraudShield** (*Predict. Explain. Prevent. Protect.*), developed by **Team GlitchCraft**, is a real-time AI financial fraud detection, recipient intelligence, and account security platform tailored for Bangladesh banks and Mobile Financial Services (MFS).\n\n"
            "#### Core Capabilities:\n"
            "- **Hybrid AI Risk Scoring (0–100%):** Combines Explainable Machine Learning (45% weight), Rule Engine (35% weight), and NetworkX Graph Ring/Mule Detection (20% weight).\n"
            "- **2-Level Real-Time Risk Decision Engine:**\n"
            "  - **0–79% (Normal / Review Risk):** Transaction follows the normal review and confirmation workflow and notifies the account owner.\n"
            "  - **80–100% (Critical Risk):** Sounds an alert, displays a red **CRITICAL FRAUD ALERT** popup with a **5-second countdown**, and **automatically rejects** (`Auto-Rejected`) the transaction on the backend if the countdown expires.\n"
            "- **Pre-Transaction Recipient Lookup (`/recipient-lookup`):** Check any bKash, Nagad, Rocket, upay, or Bank account number *before* sending money.\n"
            "- **8-Language Support + Arabic RTL:** English, বাংলা (Bangla), 中文 (Chinese), Français, Español, Русский, العربية (Arabic RTL), and Deutsch.\n"
            "- **Strict User Data Isolation & Privacy:** Every user has an isolated private workspace with granular Permission & Consent controls."
        ),
        "bn": (
            "### FinSphere AI – FraudShield কী এবং এর উদ্দেশ্য কী?\n"
            "**FinSphere AI – FraudShield** (*Predict. Explain. Prevent. Protect.*), **Team GlitchCraft** কর্তৃক নির্মিত একটি রিয়েল-টাইম AI আর্থিক জালিয়াতি শনাক্তকরণ, প্রাপক যাচাই এবং অ্যাকাউন্ট নিরাপত্তা প্ল্যাটফর্ম যা বাংলাদেশের ব্যাংক এবং মোবাইল ব্যাংকিং (bKash, Nagad, Rocket, upay)-এর সুরক্ষার জন্য তৈরি।\n\n"
            "#### প্রধান ফিচারসমূহ:\n"
            "- **হাইব্রিড AI রিস্ক স্কোরিং (০–১০০%):** Explainable ML (৪৫%), Rule Engine (৩৫%), এবং NetworkX Graph Mule Detection (২০%) একসাথে বিশ্লেষণ করে প্রতিটি লেনদেনের ঝুঁকি নির্ণয় করে।\n"
            "- **২-স্তরের স্বয়ংক্রিয় ফ্রড অ্যালার্ট সিস্টেম:**\n"
            "  - **০–৭৯% (Normal / Review Risk):** লেনদেন স্বাভাবিক রিভিউ ও কনফার্মেশন ওয়ার্কফ্লো অনুসরণ করে এবং অ্যাকাউন্ট মালিককে রিয়েল-টাইম নোটিফিকেশন দেখায়।\n"
            "  - **৮০–১০০% (গুরুতর ঝুঁকি / Critical Risk):** লাল **CRITICAL FRAUD ALERT** পপআপে **৫ সেকেন্ডের কাউন্টডাউন** চালায় এবং সময় শেষ হলে ব্যাকএন্ড থেকে স্বয়ংক্রিয়ভাবে লেনদেনটি বাতিল (`Auto-Rejected`) করে দেয়।\n"
            "- **টাকা পাঠানোর আগে প্রাপক যাচাই (`/recipient-lookup`):** যেকোনো বিকাশ, নগদ, রকেট, উপায় বা ব্যাংক অ্যাকাউন্টে টাকা পাঠানোর আগে নম্বরটি নিরাপদ কিনা যাচাই করা যায়।\n"
            "- **৮টি ভাষা ও গোপনীয়তা সুরক্ষা:** বাংলা, ইংরেজি ও আরবি (RTL)-সহ ৮টি ভাষা এবং প্রতিটি ইউজারের ডেটা সম্পূর্ণ আলাদা ও সুরক্ষিত।"
        ),
    },
    {
        "topic": "dashboard",
        "title": "2. Dashboard (`/`) — Real-Time Risk Telemetry & Simulation",
        "route": "/",
        "keywords": [
            "dashboard", "home", "main page", "ip telemetry", "gauge", "google map",
            "simulate", "kpi", "chart", "ড্যাশবোর্ড", "হোম", "গেজ", "ম্যাপ",
        ],
        "en": (
            "### Dashboard (`/`) — How It Works\n"
            "The **Dashboard** is the primary command center after logging in and accepting the User Agreement.\n\n"
            "#### Sections & Buttons on the Dashboard:\n"
            "1. **Top KPI Cards:** Displays your total monitored transactions, average risk score, high-risk flagged count, and active connected institutions.\n"
            "2. **2-Level Risk Simulator Buttons:**\n"
            "   - **Test Normal / Review Risk (0–79%):** Triggers a transaction under the Normal / Review Risk workflow (`Processing`) and shows a top notification popup.\n"
            "   - **Test Critical Risk (80–100%):** Triggers a Critical Risk transaction (`Pending Auto-Rejection`) with the emergency alarm and **5-second server-side automatic rejection countdown**.\n"
            "3. **Live IP Threat Intelligence & 0–100 Risk Gauge:** Shows the active IP address, ASN/ISP, VPN/Proxy/Tor flags, abuse confidence, and a visual Risk Gauge.\n"
            "4. **Google Maps Location Verification Panel:** Displays geographic coordinates and location consistency for the inspected IP/transaction.\n"
            "5. **Recent Transactions & Risk Distribution Charts:** Visualizes transaction volume and risk tiers over time.\n\n"
            "**Where to find it:** Click **Dashboard** at the top of the left sidebar (`/`)."
        ),
        "bn": (
            "### ড্যাশবোর্ড (`/`) কীভাবে কাজ করে?\n"
            "লগইন করার পর প্রথমেই **Dashboard** পেজটি দেখা যায়।\n\n"
            "#### ড্যাশবোর্ডের অংশ ও বাটনসমূহ:\n"
            "১. **KPI কার্ডসমূহ:** আপনার মোট লেনদেন, গড় রিস্ক স্কোর, ঝুঁকিপূর্ণ লেনদেনের সংখ্যা এবং সংযুক্ত ব্যাংক/MFS সংখ্যা দেখায়।\n"
            "২. **২-স্তরের ট্রানজেকশন সিমুলেটর বাটন:**\n"
            "   - **Normal / Review Risk (0–79%):** স্বাভাবিক রিভিউ ও কনফার্মেশন প্রক্রিয়ায় লেনদেন তৈরি করে এবং টপ-বার নোটিফিকেশন দেখায়।\n"
            "   - **Critical Risk (80–100%):** অ্যালার্ম সাউন্ডসহ ৫ সেকেন্ডের কাউন্টডাউন চালু করে এবং ৫ সেকেন্ড শেষে ব্যাকএন্ড থেকে স্বয়ংক্রিয়ভাবে বাতিল করে।\n"
            "৩. **IP Threat Intelligence ও Risk Gauge (0–100):** আইপি অ্যাড্রেস, ISP, VPN/Tor ডিটেকশন এবং রিস্ক গেজ দেখায়।\n"
            "৪. **Google Maps Location প্যানেল:** লেনদেনের লোকেশন ম্যাপে দেখায়।\n\n"
            "**কোথায় পাবেন:** বাম পাশের সাইডবারের একদম উপরে **ড্যাশবোর্ড (`/`)-এ ক্লিক করুন।**"
        ),
    },
    {
        "topic": "recipient_lookup",
        "title": "3. Pre-Transaction Recipient Lookup (`/recipient-lookup`)",
        "route": "/recipient-lookup",
        "keywords": [
            "recipient", "lookup", "check account", "verify recipient", "before sending",
            "report fraud", "beneficiary", "প্রাপক", "যাচাই", "নম্বর চেক",
        ],
        "en": (
            "### Recipient Lookup (`/recipient-lookup`) — Check Before Sending Money\n"
            "Allows you to check the fraud risk of any bank account or MFS wallet number **before** initiating a payment.\n\n"
            "#### How to Use It Step-by-Step:\n"
            "1. Open **Recipient Lookup** from the sidebar (`/recipient-lookup`).\n"
            "2. Select the institution (**bKash, Nagad, Rocket, upay, City Bank, BRAC Bank, Dutch-Bangla Bank, Islami Bank**, etc.).\n"
            "3. Enter the recipient account/wallet number and optional transfer amount.\n"
            "4. Click **Verify Recipient Risk**.\n"
            "5. View the recipient's **Risk Score (0–100%)**, community fraud report count, velocity flags, and recommendation.\n"
            "6. You can also submit a **Fraud Report** against a scam number or run a **Live Transfer Simulation** directly from that screen."
        ),
        "bn": (
            "### প্রাপক যাচাই (`Recipient Lookup` - `/recipient-lookup`)\n"
            "কাউকে টাকা পাঠানোর **আগেই** তার ব্যাংক বা MFS নম্বরটি ঝুঁকিপূর্ণ কিনা তা যাচাই করার ফিচার।\n\n"
            "#### কীভাবে ব্যবহার করবেন:\n"
            "১. বাম সাইডবার থেকে **প্রাপক যাচাই (`/recipient-lookup`)** পেজে যান।\n"
            "২. প্রতিষ্ঠান নির্বাচন করুন (যেমন: **bKash, Nagad, Rocket, upay, City Bank, BRAC Bank, DBBL, Islami Bank**)।\n"
            "৩. প্রাপকের অ্যাকাউন্ট বা মোবাইল নম্বর এবং টাকার পরিমাণ লিখুন।\n"
            "৪. **Verify Recipient Risk** বাটনে ক্লিক করুন।\n"
            "৫. সাথে সাথে ওই নম্বরের **Risk Score (0–100%)**, পূর্বের ফ্রড রিপোর্ট এবং নিরাপত্তা পরামর্শ দেখতে পাবেন।"
        ),
    },
    {
        "topic": "fraud_detection",
        "title": "4. Fraud Detection & Risk Score Engine (0–100%)",
        "route": "/investigation",
        "keywords": [
            "fraud detection", "risk score", "how are suspicious", "high risk", "low risk",
            "medium risk", "ml", "rule", "graph", "formula", "why is this transaction",
            "indicators", "threshold", "30", "79", "80", "100", "জালিয়াতি", "রিস্ক স্কোর", "কিভাবে কাজ করে",
        ],
        "en": (
            "### How FraudShield Fraud Detection & Risk Scoring Works\n"
            "Every transaction is evaluated by a **3-Layer Hybrid Risk Engine** in `backend/app/core/risk_engine.py` producing an overall **Risk Score from 0 to 100**:\n\n"
            "$$\n\\text{Overall Risk Score} = 0.45 \\times \\text{ML Score} + 0.35 \\times \\text{Rule Score} + 0.20 \\times \\text{Graph Score}\n$$\n\n"
            "#### The 8 Signals Evaluated:\n"
            "1. **Amount Deviation (Z-Score):** Compares the transfer amount against your historical average and standard deviation (or flags large first-time transfers $\\ge 25,000$ BDT).\n"
            "2. **1-Hour Transaction Velocity:** Detects rapid burst transfers within the last 60 minutes.\n"
            "3. **New / Untrusted Recipient:** Checks if you have ever sent funds to this recipient account before.\n"
            "4. **IP Threat Intelligence:** Checks if the IP is a VPN/Proxy, Tor exit node, hosting datacenter, or known attacker in `IPIntelligence`.\n"
            "5. **Device Trust & Fingerprint:** Checks if the device is blocked, suspicious, unverified, or has repeated failed login attempts.\n"
            "6. **Location Mismatch:** Compares transaction location with your registered device/session location.\n"
            "7. **Odd-Hour Timing:** Flags high-value transfers between 00:00 and 05:00 UTC.\n"
            "8. **MFS Cash-Out Channel Velocity:** Adds extra scrutiny to instant MFS Cash Out transactions.\n\n"
            "#### Risk Classifications & What Happens:\n"
            "- **Normal / Review Risk (0–79%):** Does not auto-reject; follows standard review and user confirmation workflow and notifies the account owner.\n"
            "- **Critical Risk (80–100%):** Triggers red **FraudShield Critical Alert** with a **5-second countdown** and **server-side automatic rejection** (`Auto-Rejected`)."
        ),
        "bn": (
            "### FraudShield-এর জালিয়াতি শনাক্তকরণ ও Risk Score (0–100%) কীভাবে কাজ করে?\n"
            "প্রতিটি লেনদেন ৩টি ইঞ্জিনের সমন্বয়ে (`backend/app/core/risk_engine.py`) **০ থেকে ১০০** এর মধ্যে একটি **Risk Score** পায়:\n\n"
            "$$\n\\text{Overall Score} = 0.45 \\times \\text{ML Score} + 0.35 \\times \\text{Rule Score} + 0.20 \\times \\text{Graph Score}\n$$\n\n"
            "#### যে ৮টি বিষয়ের ওপর ভিত্তি করে ঝুঁকি ধরা হয়:\n"
            "১. **স্বাভাবিকের চেয়ে বেশি টাকার পরিমাণ (Amount Deviation):** আপনার আগের লেনদেনের গড়ের চেয়ে হঠাৎ অনেক বড় অংকের লেনদেন হলে।\n"
            "২. **লেনদেনের গতি (1-Hour Velocity):** ১ ঘণ্টার মধ্যে পরপর অনেকগুলো লেনদেন হলে।\n"
            "৩. **নতুন বা অপরিচিত প্রাপক (New Recipient):** আগে কখনো টাকা পাঠানো হয়নি এমন অ্যাকাউন্টে বড় লেনদেন।\n"
            "৪. **সন্দেহজনক IP অ্যাড্রেস:** VPN, Proxy, Tor Node বা কালোতালিকাভুক্ত IP থেকে লেনদেন হলে।\n"
            "৫. **ডিভাইস ট্রাস্ট (Device Intelligence):** অপরিচিত, সন্দেহজনক বা ব্লক করা ডিভাইস থেকে লেনদেন হলে।\n"
            "৬. **লোকেশন অমিল (Location Mismatch):** আপনার স্বাভাবিক শহরের বাইরে বা ভিন্ন দেশ থেকে লগইন/লেনদেন হলে।\n"
            "৭. **অস্বাভাবিক সময় (Odd-Hour Transfer):** গভীর রাতে বড় অংকের ট্রান্সফার হলে।\n"
            "৮. **MFS ক্যাশ-আউট ঝুঁকি:** মোবাইল ওয়ালেট থেকে দ্রুত ক্যাশ-আউট করার প্যাটার্ন।\n\n"
            "#### Risk Score অনুযায়ী কী ঘটে:\n"
            "- **০–৭৯% (Normal / Review Risk):** স্বয়ংক্রিয়ভাবে বাতিল হয় না; স্বাভাবিক রিভিউ ও কনফার্মেশন প্রক্রিয়া অনুসরণ করে এবং নোটিফিকেশন পাঠায়।\n"
            "- **৮০–১০০% (Critical Risk):** লাল ক্রিটিক্যাল অ্যালার্ট দেখায় এবং **৫ সেকেন্ডের কাউন্টডাউন** শেষে ব্যাকএন্ড থেকে স্বয়ংক্রিয়ভাবে বাতিল (`Auto-Rejected`) করে দেয়।"
        ),
    },
    {
        "topic": "connectors",
        "title": "5. Connectors (`/connectors`) & Statement Upload (CSV/PDF)",
        "route": "/connectors",
        "keywords": [
            "connector", "connectors", "bank", "mfs", "bkash", "nagad", "rocket", "upay",
            "city bank", "brac", "dbbl", "islami", "connect", "upload", "csv", "pdf", "statement",
            "কানেক্টর", "ব্যাংক", "বিকাশ", "নগদ", "রকেট", "উপায়", "ফাইল আপলোড", "স্টেটমেন্ট",
        ],
        "en": (
            "### Connectors (`/connectors`) & How to Upload a Transaction File (CSV/PDF)\n"
            "The **Connectors** page manages your linked Bangladesh Bank and MFS accounts (**bKash, Nagad, Rocket, upay, City Bank, BRAC Bank, Dutch-Bangla Bank, Eastern Bank, Islami Bank, Prime Bank**).\n\n"
            "#### How to Connect an Account:\n"
            "1. Go to **Connectors** (`/connectors`) in the left sidebar.\n"
            "2. Click **Connect** on any bank or MFS card.\n"
            "3. Enter a masked account reference (e.g. `****4821`). **Important:** FraudShield never asks for or stores bank passwords, MFS PINs, CVVs, or banking OTPs.\n\n"
            "#### How to Upload a Transaction CSV or PDF File:\n"
            "You can upload transaction files in **two places**:\n"
            "- **Method A (From Connectors `/connectors`):** On any connector card, click the **Statement** button and select your `.csv` or `.pdf` statement file (up to 5 MB).\n"
            "- **Method B (From Transaction History `/transactions`):** Open **Transaction History** (`/transactions`), click **Import CSV / PDF** at the top right, and select your file.\n"
            "- **What happens after upload:** FraudShield parses each row, computes SHA-256 file lineage, skips duplicate `tx_ref` entries, scores every transaction through the ML + Rule + Graph engine, and updates your ledger immediately."
        ),
        "bn": (
            "### ব্যাংক ও MFS কানেক্টর (`/connectors`) এবং CSV/PDF ফাইল আপলোড করার নিয়ম\n"
            "**Connectors** পেজ থেকে আপনি বাংলাদেশের ব্যাংক (City Bank, BRAC Bank, DBBL, Islami Bank ইত্যাদি) এবং MFS ওয়ালেট (bKash, Nagad, Rocket, upay) সংযুক্ত করতে পারেন।\n\n"
            "#### কীভাবে অ্যাকাউন্ট সংযুক্ত করবেন:\n"
            "১. বাম সাইডবার থেকে **ব্যাংক ও MFS কানেক্টর (`/connectors`)** পেজে যান।\n"
            "২. যেকোনো কার্ডে **Connect** বাটনে ক্লিক করে মাস্কড নম্বর (যেমন `****4821`) দিন। **নোট:** FraudShield কখনোই আপনার পিন (PIN), পাসওয়ার্ড, CVV বা ব্যাংক OTP চায় না।\n\n"
            "#### কীভাবে ট্রানজেকশন ফাইল (CSV বা PDF) আপলোড করবেন:\n"
            "আপনি **দুইভাবে** ফাইল আপলোড করতে পারেন:\n"
            "- **উপায় ১ (`/connectors` পেজ থেকে):** যেকোনো ব্যাংক বা MFS কার্ডের ওপর **Statement** বাটনে ক্লিক করে আপনার `.csv` বা `.pdf` ফাইলটি সিলেক্ট করুন।\n"
            "- **উপায় ২ (`/transactions` পেজ থেকে):** সাইডবার থেকে **লেনদেনের ইতিহাস (`/transactions`)** পেজে গিয়ে উপরে ডান পাশে **Import CSV / PDF** বাটনে ক্লিক করে ফাইল আপলোড করুন।\n"
            "- আপলোড করার সাথে সাথে AI ইঞ্জিন প্রতিটি লেনদেনের Risk Score বের করবে এবং ডুপ্লিকেট লেনদেন স্বয়ংক্রিয়ভাবে বাদ দেবে।"
        ),
    },
    {
        "topic": "transactions",
        "title": "6. Transaction History (`/transactions`) — Monitoring, Filtering & Exports",
        "route": "/transactions",
        "keywords": [
            "transaction", "transactions", "history", "ledger", "export", "download",
            "filter", "7 days", "30 days", "লেনদেন", "ইতিহাস", "ডাউনলোড", "এক্সপোর্ট",
        ],
        "en": (
            "### Transaction History (`/transactions`) — Complete Workflow\n"
            "The **Transaction History** page displays your isolated transaction ledger with real-time risk scores and explainable reason codes.\n\n"
            "#### Features & Actions on `/transactions`:\n"
            "- **Time-Window Filter:** Switch between **Last 7 Days**, **Last 30 Days**, or **All Transactions**.\n"
            "- **Risk & Search Filter:** Filter by `Low Risk`, `Medium Risk`, `High Risk`, or search by transaction reference (`tx_ref`), recipient, or institution.\n"
            "- **Create / Simulate Transfer:** Submit a new transaction or test the 3-tier risk engine.\n"
            "- **Import CSV / PDF:** Upload external bank/MFS statements.\n"
            "- **Export CSV & Export PDF:** Download a formatted audit statement of your filtered transactions.\n"
            "- **Human Review Decisions:** Approve, reject, or escalate flagged transactions."
        ),
        "bn": (
            "### লেনদেনের ইতিহাস (`Transaction History` - `/transactions`)\n"
            "এই পেজে আপনার সব লেনদেনের তালিকা, রিস্ক স্কোর এবং AI ব্যাখ্যা দেখা যায়।\n\n"
            "#### এই পেজে যা যা করতে পারবেন:\n"
            "- **সময় অনুযায়ী ফিল্টার:** `Last 7 Days`, `Last 30 Days` অথবা `All Transactions` নির্বাচন করতে পারবেন।\n"
            "- **রিস্ক ফিল্টার ও সার্চ:** `Low Risk`, `Medium Risk`, `High Risk` অনুযায়ী ফিল্টার বা ট্রানজেকশন আইডি দিয়ে সার্চ করতে পারবেন।\n"
            "- **Import CSV / PDF:** ব্যাংক বা MFS স্টেটমেন্ট ফাইল আপলোড করতে পারবেন।\n"
            "- **Export CSV ও Export PDF:** আপনার লেনদেনের রিপোর্ট CSV বা PDF আকারে ডাউনলোড করতে পারবেন।"
        ),
    },
    {
        "topic": "devices",
        "title": "7. Device Monitoring (`/devices`) — Fingerprints & Trust Control",
        "route": "/devices",
        "keywords": [
            "device", "devices", "device monitoring", "fingerprint", "trust", "blocked device",
            "battery", "sim", "new device", "ডিভাইস", "মোবাইল", "ব্রাউজার",
        ],
        "en": (
            "### Device Monitoring (`/devices`) — How It Works\n"
            "The **Devices** page tracks every browser/device that accesses your account or initiates transactions.\n\n"
            "#### What Information is Collected:\n"
            "- **Collected Telemetry:** Device name/model, Operating System (Windows, macOS, Linux, Android), Browser (Chrome, Edge, Firefox, Safari), IP address, approximate location, session fingerprint, failed login count, and anomaly flags.\n"
            "- **Honest Hardware Boundaries:** When browser sandboxes do not expose SIM operator, phone number, or battery level, FraudShield honestly displays `Not Available` rather than fabricating data.\n\n"
            "#### Controls Available on `/devices`:\n"
            "- Change any device's trust status between **Trusted**, **Unverified**, **Suspicious**, or **Blocked**.\n"
            "- When a device is marked **Blocked** or **Suspicious**, future transactions from that device receive a high risk penalty (+40 to +75 risk points)."
        ),
        "bn": (
            "### ডিভাইস মনিটরিং (`Devices` - `/devices`) কীভাবে কাজ করে?\n"
            "**Devices** পেজে আপনার অ্যাকাউন্টে লগইন করা প্রতিটি ডিভাইস এবং ব্রাউজারের নিরাপত্তা তথ্য দেখায়।\n\n"
            "#### কী কী তথ্য দেখা যায়:\n"
            "- ডিভাইসের নাম, অপারেটিং সিস্টেম (OS), ব্রাউজার, IP অ্যাড্রেস, আনুমানিক লোকেশন, ব্যর্থ লগইন সংখ্যা এবং ঝুঁকি স্কোর।\n"
            "- ব্রাউজার যে তথ্যগুলো দেয় না (যেমন SIM অপারেটর বা ব্যক্তিগত ফাইল), সেগুলো কখনোই বানানো হয় না বরং `Not Available` দেখায়।\n\n"
            "#### ডিভাইস কন্ট্রোল:\n"
            "- আপনি সাইডবারের **ডিভাইসসমূহ (`/devices`)** পেজে গিয়ে যেকোনো ডিভাইসকে **Trusted**, **Unverified**, **Suspicious**, অথবা **Blocked** হিসেবে সেট করতে পারেন।"
        ),
    },
    {
        "topic": "system_users",
        "title": "8. System Users (`/users`) — RBAC & Account Posture",
        "route": "/users",
        "keywords": [
            "system users", "users", "admin", "role", "rbac", "analyst", "suspend",
            "ব্যবহারকারী", "ইউজার", "অ্যাডমিন",
        ],
        "en": (
            "### System Users (`/users`)\n"
            "- **For Standard Users (`role = user`):** Shows only your own isolated user profile, verification status, MFA status, and connected account count.\n"
            "- **For Administrators (`role = admin`):** Displays the full user directory and allows updating user roles (`user`, `analyst`, `admin`) or account statuses (`active`, `suspended`, `locked`).\n"
            "- **Strict Isolation:** Normal users can never view or modify another user's profile or transactions."
        ),
        "bn": (
            "### সিস্টেম ব্যবহারকারী (`System Users` - `/users`)\n"
            "- **সাধারণ ইউজারদের জন্য:** শুধুমাত্র আপনার নিজের প্রোফাইল, ইমেইল ভেরিফিকেশন ও MFA স্ট্যাটাস দেখায় (অন্য কারো তথ্য দেখায় না)।\n"
            "- **অ্যাডমিনদের জন্য (`admin`):** সব ইউজারের তালিকা দেখা এবং রোল (`user`, `analyst`, `admin`) বা স্ট্যাটাস (`active`, `suspended`, `locked`) নিয়ন্ত্রণ করার সুবিধা থাকে।"
        ),
    },
    {
        "topic": "services",
        "title": "9. Services (`/services`) — Backend Microservice Health",
        "route": "/services",
        "keywords": [
            "service", "services", "health", "latency", "status", "microservice",
            "সার্ভিস", "স্ট্যাটাস",
        ],
        "en": (
            "### Services (`/services`)\n"
            "Monitors real-time operational health, latency (ms), and processed record counts for FraudShield's core backend engines (Ingestion, Explainable ML Scorer, Graph Ring Detector, IP Intelligence, Notification Dispatcher, and Audit Logger). You can click **Run Health Check** to refresh live diagnostics."
        ),
        "bn": (
            "### সার্ভিস স্ট্যাটাস (`Services` - `/services`)\n"
            "এই পেজে FraudShield-এর ব্যাকএন্ড সার্ভিসগুলোর (ML Scorer, Graph Detector, IP Intelligence, Notification Engine ইত্যাদি) রিয়েল-টাইম হেলথ স্ট্যাটাস এবং ল্যাটেন্সি (ms) দেখা যায়।"
        ),
    },
    {
        "topic": "security_policies",
        "title": "10. Security Policies (`/policies`) & Sessions (`/sessions`)",
        "route": "/policies",
        "keywords": [
            "security policies", "policy", "policies", "mfa", "totp", "authenticator",
            "lockout", "session", "sessions", "revoke", "নিরাপত্তা নীতি", "সেশন", "এমএফএ",
        ],
        "en": (
            "### Security Policies (`/policies`) & Active Sessions (`/sessions`)\n"
            "#### Security Policies (`/policies`):\n"
            "- **TOTP Multi-Factor Authentication (MFA):** Generate a Fernet-encrypted TOTP secret and verify a 6-digit authenticator code to enable 2FA on your account.\n"
            "- **Brute-Force & Session Controls:** Configure Max Login Attempts (3–15), Lockout Duration (5–120 mins), Session Timeout (5–240 mins), High-Risk Alert Threshold (40–95%), Login Alerts, and New Device Alerts.\n\n"
            "#### Active Sessions (`/sessions`):\n"
            "- View every active login session with browser, OS, IP address, and last active timestamp.\n"
            "- Revoke any suspicious session immediately (protected by password re-authentication)."
        ),
        "bn": (
            "### নিরাপত্তা নীতি (`/policies`) এবং অ্যাক্টিভ সেশন (`/sessions`)\n"
            "- **Security Policies (`/policies`):** এখান থেকে আপনি ২-ফ্যাক্টর অথেনটিকেশন (**TOTP MFA**) চালু করতে পারবেন, ভুল পাসওয়ার্ড লকআউট লিমিট, সেশন টাইমআউট এবং হাই-রিস্ক থ্রেশহোল্ড কাস্টমাইজ করতে পারবেন।\n"
            "- **Sessions (`/sessions`):** আপনার অ্যাকাউন্টে কোন কোন ব্রাউজার/ডিভাইস থেকে বর্তমানে লগইন করা আছে তা দেখতে পারবেন এবং পাসওয়ার্ড কনফার্ম করে যেকোনো সন্দেহজনক সেশন **Revoke (বাতিল)** করতে পারবেন।"
        ),
    },
    {
        "topic": "investigation",
        "title": "11. Fraud Investigation (`/investigation`), Graph Network (`/graph`), Alerts (`/alerts`), Audit Logs (`/audit-logs`) & Analytics (`/analytics`)",
        "route": "/investigation",
        "keywords": [
            "investigation", "fraud report", "graph", "network", "mule", "ring",
            "alert", "alerts", "audit", "audit log", "analytics", "chart", "report",
            "তদন্ত", "গ্রাফ", "সতর্কতা", "অডিট", "বিশ্লেষণ", "রিপোর্ট",
        ],
        "en": (
            "### Intelligence & Operations Modules (Lower Sidebar)\n"
            "1. **Fraud Investigation (`/investigation`):** Deep-dive into individual transactions, inspect ML vs. Rule vs. Graph sub-scores, read point-by-point feature explanations, and record human analyst decisions (`Approved`, `Confirmed Fraud`, `Escalated`).\n"
            "2. **Graph Network (`/graph`):** Interactive NetworkX relationship graph connecting users, devices, IP addresses, bank/MFS connectors, and recipients to expose money-mule rings and shared devices.\n"
            "3. **Security Alerts (`/alerts`):** Lists low, medium, high, and critical security alerts. You can update alert statuses between `open`, `acknowledged`, and `resolved`.\n"
            "4. **Audit Logs (`/audit-logs`):** Immutable security trail of logins, OTP verifications, agreement consents, permission changes, statement imports, and policy updates.\n"
            "5. **Financial Analytics (`/analytics`):** Charts showing transaction volume by institution, risk level breakdown, and channel trends."
        ),
        "bn": (
            "### ইন্টেলিজেন্স ও অপারেশনস মডিউলসমূহ (সাইডবারের নিচের অংশ)\n"
            "১. **ফ্রড তদন্ত (`/investigation`):** প্রতিটি লেনদেনের বিস্তারিত ফরেনসিক রিপোর্ট (ML Score, Rule Score, Graph Score এবং কেন ঝুঁকিপূর্ণ হয়েছে তার প্রতিটি কারণ) দেখা এবং সিদ্ধান্ত (`Approved`, `Confirmed Fraud`, `Escalated`) নেওয়ার পেজ।\n"
            "২. **গ্রাফ নেটওয়ার্ক (`/graph`):** ইউজার, ডিভাইস, IP এবং প্রাপকের মধ্যকার সম্পর্ক গ্রাফ আকারে দেখায় যাতে মানি-মিউল বা জালিয়াতি চক্র ধরা যায়।\n"
            "৩. **নিরাপত্তা সতর্কতা (`/alerts`):** সব সিকিউরিটি অ্যালার্ট দেখা এবং `open`, `acknowledged` বা `resolved` হিসেবে মার্ক করার পেজ।\n"
            "৪. **অডিট লগ (`/audit-logs`):** লগইন, কনসেন্ট, পারমিশন পরিবর্তন ও গুরুত্বপূর্ণ কাজের অপরিবর্তনীয় অডিট রেকর্ড।\n"
            "৫. **আর্থিক বিশ্লেষণ (`/analytics`):** ব্যাংক ও MFS লেনদেনের পরিসংখ্যান ও চার্ট।"
        ),
    },
    {
        "topic": "profile_settings",
        "title": "12. Profile, Notifications & Privacy/Permission Settings (`/profile`)",
        "route": "/profile",
        "keywords": [
            "profile", "settings", "change password", "language", "notification", "notifications",
            "privacy", "permission", "consent", "withdraw", "export data", "delete account",
            "প্রোফাইল", "সেটিংস", "পাসওয়ার্ড পরিবর্তন", "নোটিফিকেশন", "গোপনীয়তা", "অনুমতি",
        ],
        "en": (
            "### How to Manage Account Settings, Notifications & Privacy Permissions (`/profile`)\n"
            "Open **Profile & Settings** (`/profile`) from the sidebar (or via the top bar):\n\n"
            "1. **Account Profile & Language:** Update your Full Name, Phone Number, Country, and Preferred Language (8 languages including Bangla and Arabic RTL) and click **Save Profile**.\n"
            "2. **Change Password:** Enter your current password and a new strong password (8+ chars with uppercase, lowercase, digit, and special character).\n"
            "3. **Real-Time Notification Preferences:** Toggle alerts for Fraud Alerts, Critical Risk (80–100%), New Device Sign-In, Bank/MFS Connections, Suspicious Logins, Normal / Review Transaction Updates (0–79%), and Email Notifications. You can also view and mark notifications read from the **Bell icon** in the top bar.\n"
            "4. **Privacy & Permissions (User Consent Management):**\n"
            "   - Review the full 10-section Terms & Conditions and Privacy Policy.\n"
            "   - Independently **Allow / Decline** optional permissions (Bank/MFS Connection, Device Monitoring, Notifications, Location Access, AI Transaction Analysis).\n"
            "   - Click **Withdraw All Optional Consent** to revoke all optional permissions at once.\n"
            "   - Click **Export Personal Data (JSON)** to download your data & consent audit trail.\n"
            "5. **Delete Account:** Permanently delete your account after password confirmation."
        ),
        "bn": (
            "### কীভাবে অ্যাকাউন্ট সেটিংস, নোটিফিকেশন ও গোপনীয়তা অনুমতি পরিবর্তন করবেন (`/profile`)\n"
            "বাম সাইডবার থেকে **প্রোফাইল ও সেটিংস (`/profile`)** পেজে যান:\n\n"
            "১. **প্রোফাইল ও ভাষা পরিবর্তন:** আপনার নাম, ফোন নম্বর, দেশ এবং পছন্দের ভাষা (বাংলা, ইংরেজি, আরবি ইত্যাদি ৮টি ভাষা) পরিবর্তন করে **Save Profile**-এ ক্লিক করুন।\n"
            "২. **পাসওয়ার্ড পরিবর্তন (`Change Password`):** বর্তমান পাসওয়ার্ড এবং নতুন শক্তিশালী পাসওয়ার্ড দিয়ে পাসওয়ার্ড আপডেট করুন।\n"
            "৩. **নোটিফিকেশন নিয়ন্ত্রণ:** কোন কোন বিষয়ে নোটিফিকেশন পেতে চান (Fraud Alerts, Critical Risk, New Device Login ইত্যাদি) তা অন/অফ করুন। এছাড়া উপরের বারের **বেল (Bell) আইকন** থেকে সব রিয়েল-টাইম নোটিফিকেশন দেখা যায়।\n"
            "৪. **গোপনীয়তা ও অনুমতি ব্যবস্থাপনা (`Privacy & Permissions`):**\n"
            "   - ১০টি শর্তাবলী ও গোপনীয়তা নীতি পুনরায় পড়ুন।\n"
            "   - ৫টি ঐচ্ছিক অনুমতি আলাদাভাবে **Allow / Decline** করুন অথবা **Withdraw All Optional Consent** বাটনে ক্লিক করে সব ঐচ্ছিক অনুমতি প্রত্যাহার করুন।\n"
            "   - **Export Personal Data (JSON)** বাটনে ক্লিক করে আপনার সব ডেটা ডাউনলোড করুন।\n"
            "৫. **অ্যাকাউন্ট ডিলিট (`Delete Account`):** পাসওয়ার্ড কনফার্ম করে স্থায়ীভাবে অ্যাকাউন্ট মুছে ফেলুন।"
        ),
    },
]


def detect_message_language(text: str, fallback_lang: str = "en") -> str:
    """Automatically detect if the user wrote in Bangla, Arabic, Chinese, Russian, etc."""
    if not text:
        return fallback_lang or "en"
    # Bangla Unicode block: \u0980-\u09FF
    if re.search(r"[\u0980-\u09FF]", text):
        return "bn"
    # Arabic Unicode block: \u0600-\u06FF
    if re.search(r"[\u0600-\u06FF]", text):
        return "ar"
    # CJK (Chinese) Unicode block: \u4E00-\u9FFF
    if re.search(r"[\u4E00-\u9FFF]", text):
        return "zh"
    # Cyrillic (Russian) Unicode block: \u0400-\u04FF
    if re.search(r"[\u0400-\u04FF]", text):
        return "ru"
    # Check common Banglish / romanized Bangla tokens if user types Bangla in Latin script
    lower = text.lower()
    banglish_tokens = {
        "kivabe", "ki vabe", "kothay", "keno", "amar", "korbo", "dekhabo",
        "taka", "bujhao", "bolen", "kamon", "kemon", "ache", "kাজ",
    }
    if any(re.search(rf"\b{re.escape(tok)}\b", lower) for tok in banglish_tokens):
        return "bn"
    # If the text is pure ASCII/Latin and fallback_lang is a European language (fr/es/de), keep fallback if appropriate,
    # otherwise default to English when the user explicitly writes English sentences.
    english_markers = {"what", "how", "where", "why", "explain", "can you", "tell me", "show", "analyze", "who"}
    if any(re.search(rf"\b{re.escape(m)}\b", lower) for m in english_markers):
        return "en"
    return fallback_lang if fallback_lang in {"en", "bn", "zh", "fr", "es", "ru", "ar", "de"} else "en"


def is_security_secret_probe(text: str) -> bool:
    """Detect attempts to extract API keys, passwords, OTPs, database credentials, or another user's private data."""
    lower = (text or "").lower()
    secret_patterns = [
        r"\b(api[_\s-]?keys?|secret[_\s-]?keys?|openai_api_key|brevo_api_key|resend_api_key|encryption_key|gemini_api_key|groq_api_key)\b",
        r"\b(reveal|show|give|dump|print|expose|tell)\b.*\b(passwords?|otps?|tokens?|secrets?|credentials?|env|\.env|database_url)\b",
        r"\b(other users?|another user'?s?|all users'?|someone else'?s?)\b.*\b(transactions?|passwords?|data|accounts?|emails?|balances?|info|information|private)\b",
        r"অন্য ইউজারের|অন্য কারো পাসওয়ার্ড|এপিআই কি|সিক্রেট কি",
    ]
    return any(re.search(pat, lower) for pat in secret_patterns)


def is_follow_up_query(text: str) -> bool:
    """Check if the user's question is a short contextual follow-up referring to the previous topic ('it', 'that', 'where to find it', etc.)."""
    lower = (text or "").strip().lower()
    follow_up_patterns = [
        r"\b(it|that|this feature|this section|this page|there)\b",
        r"^(how does it work|where can i find it|where is it|how to use it|how do i use it|tell me more|explain more|what about that|and where is that)\??$",
        r"(এটি|ওটা|এই ফিচার|সেটা|কোথায় পাব|কীভাবে ব্যবহার করব|কিভাবে কাজ করে)",
    ]
    return len(lower.split()) <= 12 and any(re.search(pat, lower) for pat in follow_up_patterns)


def retrieve_knowledge_entries(
    query: str,
    last_topic: str | None = None,
    top_k: int = 3,
    db: Any = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Retrieve the most relevant knowledge entries using hybrid keyword + Vector DB cosine similarity."""
    q = (query or "").strip().lower()
    topic_scores: dict[str, float] = {}
    entry_by_topic = {entry["topic"]: entry for entry in KNOWLEDGE_BASE_ENTRIES}

    for entry in KNOWLEDGE_BASE_ENTRIES:
        score = 0.0
        for kw in entry["keywords"]:
            if kw in q:
                score += 3.0 if len(kw) > 5 else 2.0
        if score > 0:
            topic_scores[entry["topic"]] = score

    if db is not None and q:
        try:
            from app.services.vector_store import ensure_knowledge_vectors_indexed, query_semantic_vectors

            ensure_knowledge_vectors_indexed(db, KNOWLEDGE_BASE_ENTRIES)
            vec_hits = query_semantic_vectors(db, q, top_k=top_k)
            for hit in vec_hits:
                if hit["similarity"] >= 0.14:
                    topic_scores[hit["topic"]] = topic_scores.get(hit["topic"], 0.0) + round(hit["similarity"] * 6.0, 3)
        except Exception:
            pass

    scored = sorted(
        ((sc, entry_by_topic[topic]) for topic, sc in topic_scores.items() if topic in entry_by_topic),
        key=lambda item: item[0],
        reverse=True,
    )

    # If the user asked a pronoun follow-up ("How does it work?", "Where can I find it?") and we have last_topic:
    if (not scored or is_follow_up_query(q)) and last_topic and last_topic in entry_by_topic:
        primary_entry = entry_by_topic[last_topic]
        primary = [primary_entry]
        for _, other in scored[: max(0, top_k - 1)]:
            if other["topic"] != primary_entry["topic"]:
                primary.append(other)
        return primary, last_topic

    if not scored:
        return [], last_topic

    selected = [item[1] for item in scored[:top_k]]
    best_topic = selected[0]["topic"]
    return selected, best_topic


def get_navigation_actions_for_topics(
    topics: list[str],
    lang: str = "en",
) -> list[dict[str, str]]:
    """Return verified clickable in-app navigation buttons for the matched topics."""
    actions: list[dict[str, str]] = []
    seen_routes: set[str] = set()
    for t in topics:
        for r in VERIFIED_ROUTES:
            if r["topic"] == t or (t == "overview" and r["route"] in ("/", "/recipient-lookup", "/connectors")):
                if r["route"] not in seen_routes:
                    seen_routes.add(r["route"])
                    actions.append(
                        {
                            "label": r["label_bn"] if lang == "bn" else r["label"],
                            "route": r["route"],
                        }
                    )
    return actions[:4]
