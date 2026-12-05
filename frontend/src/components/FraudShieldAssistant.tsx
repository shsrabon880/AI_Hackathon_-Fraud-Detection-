import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Bot,
  Check,
  Copy,
  Edit3,
  History,
  Maximize2,
  MessageSquarePlus,
  Minimize2,
  RefreshCw,
  Send,
  Sparkles,
  Square,
  Trash2,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useDeviceMode } from "../context/DeviceModeContext";
import { useLanguage } from "../context/LanguageContext";
import { api } from "../services/api";
import { UserAvatar } from "./UserAvatar";

interface SuggestedAction {
  label: string;
  route: string;
}

interface ChatMessage {
  id?: number;
  role: "assistant" | "user";
  content: string;
  topic?: string | null;
  suggested_actions?: SuggestedAction[];
  created_at?: string | null;
}

interface ConversationSummary {
  id: number;
  title: string;
  language: string;
  last_topic?: string | null;
  updated_at?: string | null;
}

const SUGGESTED_QUESTIONS_EN = [
  "Explain the FraudShield Dashboard.",
  "How does Fraud Detection work?",
  "What does Risk Score mean?",
  "How can I upload transaction data?",
  "Explain the Devices section.",
  "Analyze my latest suspicious transaction.",
  "How can I manage my account security?",
];

const SUGGESTED_QUESTIONS_BN = [
  "FraudShield ড্যাশবোর্ড কীভাবে কাজ করে?",
  "জালিয়াতি শনাক্তকরণ ও Risk Score কীভাবে কাজ করে?",
  "কীভাবে CSV বা PDF ট্রানজেকশন ফাইল আপলোড করব?",
  "আমার সর্বশেষ সন্দেহজনক লেনদেনটি বিশ্লেষণ করো।",
  "Devices সেকশনের কাজ কী?",
  "কীভাবে আমার অ্যাকাউন্ট সেটিংস ও নোটিফিকেশন পরিবর্তন করব?",
];

function buildClientFallbackAnswer(
  query: string,
  uiLang: string
): { content: string; suggested_actions: SuggestedAction[] } {
  const q = query.toLowerCase();
  const isBn = /[\u0980-\u09FF]/.test(query) || uiLang === "bn";

  if (q.includes("risk score") || q.includes("fraud detection") || q.includes("রিস্ক স্কোর") || q.includes("জালিয়াতি")) {
    return {
      content: isBn
        ? "### FraudShield-এর জালিয়াতি শনাক্তকরণ ও Risk Score (0–100%) কীভাবে কাজ করে?\n" +
          "প্রতিটি লেনদেন ৩টি ইঞ্জিনের সমন্বয়ে **০ থেকে ১০০** এর মধ্যে একটি **Risk Score** পায়:\n" +
          "- **Explainable ML Score (৪৫% ওয়েট):** টাকার পরিমাণের অস্বাভাবিকতা (Z-Score), ১ ঘণ্টার লেনদেনের গতি, নতুন প্রাপক এবং গভীর রাতের ট্রান্সফার যাচাই করে।\n" +
          "- **Security Rule Score (৩৫% ওয়েট):** ব্লকড/সন্দেহজনক ডিভাইস, VPN/Proxy/Tor IP এবং লোকেশন অমিল যাচাই করে।\n" +
          "- **Graph Network Score (২০% ওয়েট):** NetworkX গ্রাফের মাধ্যমে মানি-মিউল ও শেয়ার্ড ডিভাইস চক্র শনাক্ত করে।\n\n" +
          "#### ২-স্তরের স্বয়ংক্রিয় রিস্ক সিদ্ধান্ত:\n" +
          "1. **০–৭৯% (Normal / Review Risk):** স্বয়ংক্রিয়ভাবে বাতিল হয় না; স্বাভাবিক রিভিউ ও কনফার্মেশন প্রক্রিয়া অনুসরণ করে এবং টপ-বার নোটিফিকেশন দেখায়।\n" +
          "2. **৮০–১০০% (Critical Risk):** লাল **CRITICAL FRAUD ALERT** পপআপ ও অ্যালার্ম দেখায় এবং **৫ সেকেন্ডের কাউন্টডাউন** শেষে ব্যাকএন্ড থেকে স্বয়ংক্রিয়ভাবে বাতিল (`Auto-Rejected`) করে দেয়।"
        : "### How FraudShield Fraud Detection & Risk Score (0–100%) Works\n" +
          "Every transaction is scored on a **0 to 100% scale** by our **Hybrid Risk Engine** (`0.55 × ML + 0.25 × Rule + 0.20 × Graph`):\n" +
          "- **Explainable Behavioral Score (55% weight):** Evaluates amount Z-score deviation, 1-hour transfer velocity, first-time recipient risk, and odd-hour timing.\n" +
          "- **Security Rule Score (25% weight):** Checks device trust status, VPN/Proxy/Tor IP reputation, and high-amount thresholds.\n" +
          "- **Graph Network Score (20% weight):** Uses NetworkX graph topology to detect money-mule hubs and shared devices.\n\n" +
          "#### 2-Level Automated Risk Classification:\n" +
          "1. **0–79% (Normal / Review Risk):** Transaction follows the normal review and confirmation workflow and notifies the account owner.\n" +
          "2. **80–100% (Critical Risk):** Displays a critical red **FraudShield Critical Alert**, runs a **5-second countdown**, and **automatically rejects** the transaction on the backend when the deadline expires.",
      suggested_actions: [
        { label: isBn ? "ফ্রড তদন্ত খুলুন" : "Open Fraud Investigation", route: "/investigation" },
        { label: isBn ? "ড্যাশবোর্ড খুলুন" : "Open Dashboard", route: "/" },
      ],
    };
  }

  if (q.includes("upload") || q.includes("csv") || q.includes("pdf") || q.includes("connector") || q.includes("আপলোড") || q.includes("কানেক্টর")) {
    return {
      content: isBn
        ? "### কীভাবে ব্যাংক/MFS সংযুক্ত করবেন এবং CSV/PDF ফাইল আপলোড করবেন\n" +
          "1. **Connectors (`/connectors`) পেজ থেকে:** বাম সাইডবার থেকে **ব্যাংক ও MFS কানেক্টর** পেজে যান, যেকোনো কার্ডে (bKash, Nagad, Rocket, upay, City Bank, BRAC Bank ইত্যাদি) **Statement** বাটনে ক্লিক করে `.csv` বা `.pdf` ফাইল সিলেক্ট করুন।\n" +
          "2. **Transaction History (`/transactions`) পেজ থেকে:** উপরে ডান পাশে **Import CSV / PDF** বাটনে ক্লিক করে ফাইল আপলোড করুন।\n" +
          "- **নিরাপত্তা নোট:** FraudShield কখনোই আপনার ব্যাংক পাসওয়ার্ড, MFS পিন (PIN), CVV বা ব্যাংকিং OTP চায় না।"
        : "### How to Connect Accounts & Upload Transaction Files (CSV / PDF)\n" +
          "1. **From Connectors (`/connectors`):** Open **Connectors** in the sidebar and click the **Statement** button on any bank or MFS card (bKash, Nagad, Rocket, upay, City Bank, BRAC Bank, DBBL, Islami Bank) to upload a `.csv` or `.pdf` file.\n" +
          "2. **From Transaction History (`/transactions`):** Open **Transaction History** and click **Import CSV / PDF** at the top right.\n" +
          "- **Security Guarantee:** FraudShield never asks for or stores bank passwords, MFS PINs, card CVVs, or banking OTPs.",
      suggested_actions: [
        { label: isBn ? "কানেক্টর পেজ খুলুন" : "Open Connectors", route: "/connectors" },
        { label: isBn ? "লেনদেনের ইতিহাস খুলুন" : "Open Transaction History", route: "/transactions" },
      ],
    };
  }

  if (q.includes("device") || q.includes("ডিভাইস")) {
    return {
      content: isBn
        ? "### ডিভাইস মনিটরিং (`Devices` - `/devices`)\n" +
          "- আপনার অ্যাকাউন্টে লগইন করা প্রতিটি ব্রাউজার ও ডিভাইসের OS, IP অ্যাড্রেস, আনুমানিক লোকেশন এবং ঝুঁকি স্কোর দেখায়।\n" +
          "- আপনি যেকোনো ডিভাইসকে **Trusted**, **Unverified**, **Suspicious** বা **Blocked** হিসেবে সেট করতে পারেন।"
        : "### Device Monitoring (`/devices`)\n" +
          "- Tracks every device and browser accessing your account (OS, browser, IP address, approximate location, session fingerprint, and anomaly score).\n" +
          "- You can set any device to **Trusted**, **Unverified**, **Suspicious**, or **Blocked**.",
      suggested_actions: [{ label: isBn ? "ডিভাইস পেজ খুলুন" : "Open Devices", route: "/devices" }],
    };
  }

  if (q.includes("setting") || q.includes("profile") || q.includes("security") || q.includes("সেটিংস") || q.includes("প্রোফাইল")) {
    return {
      content: isBn
        ? "### অ্যাকাউন্ট সেটিংস, নোটিফিকেশন ও গোপনীয়তা (`/profile` ও `/policies`)\n" +
          "- **Profile & Settings (`/profile`):** আপনার নাম, ফোন, ভাষা (৮টি ভাষা), পাসওয়ার্ড পরিবর্তন, নোটিফিকেশন অন/অফ এবং **Privacy & Permissions** থেকে ঐচ্ছিক অনুমতি পরিবর্তন বা ডেটা এক্সপোর্ট করতে পারবেন।\n" +
          "- **Security Policies (`/policies`):** ২-ফ্যাক্টর অথেনটিকেশন (**TOTP MFA**) এবং লগইন লকআউট পলিসি চালু করতে পারবেন।"
        : "### Managing Account Settings, Notifications & Security (`/profile` & `/policies`)\n" +
          "- **Profile & Settings (`/profile`):** Update your profile, switch between 8 languages, change your password, toggle real-time notification preferences, and manage **Privacy & Permissions** (or export your personal data as JSON).\n" +
          "- **Security Policies (`/policies`):** Enable **TOTP Multi-Factor Authentication (MFA)** and customize login lockout & risk thresholds.",
      suggested_actions: [
        { label: isBn ? "প্রোফাইল ও সেটিংস" : "Open Profile & Settings", route: "/profile" },
        { label: isBn ? "নিরাপত্তা নীতি" : "Open Security Policies", route: "/policies" },
      ],
    };
  }

  return {
    content: isBn
      ? "### FinSphere AI – FraudShield গাইড\n" +
        "**FinSphere AI – FraudShield** রিয়েল-টাইম AI রিস্ক স্কোরিং (০–১০০%), প্রাপক যাচাই (`/recipient-lookup`), ব্যাংক ও MFS কানেক্টর (`/connectors`), ডিভাইস মনিটরিং (`/devices`) এবং ৩-স্তরের ফ্রড অ্যালার্ট সিস্টেমের মাধ্যমে আপনার আর্থিক লেনদেন সুরক্ষিত রাখে।"
      : "### FinSphere AI – FraudShield Overview\n" +
        "**FinSphere AI – FraudShield** protects your bank and MFS transactions in real time using Explainable ML + Rule + Graph scoring (0–100%), Pre-Transaction **Recipient Lookup (`/recipient-lookup`)**, **Connectors (`/connectors`)**, **Device Monitoring (`/devices`)**, and **Fraud Investigation (`/investigation`)**.",
    suggested_actions: [
      { label: isBn ? "ড্যাশবোর্ড খুলুন" : "Open Dashboard", route: "/" },
      { label: isBn ? "প্রাপক যাচাই" : "Open Recipient Lookup", route: "/recipient-lookup" },
    ],
  };
}

/** Clean Markdown-to-JSX renderer supporting headings, bullet points, bold, inline code, and fenced code blocks. */
const MarkdownRenderer: React.FC<{ content: string }> = ({ content }) => {
  const blocks = content.split(/(```[\s\S]*?```)/g);

  const renderInline = (line: string, keyPrefix: string) => {
    const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
    return parts.map((part, i) => {
      if (part.startsWith("**") && part.endsWith("**")) {
        return (
          <strong key={`${keyPrefix}-b-${i}`} className="font-bold text-white">
            {part.slice(2, -2)}
          </strong>
        );
      }
      if (part.startsWith("`") && part.endsWith("`")) {
        return (
          <code
            key={`${keyPrefix}-c-${i}`}
            className="px-1.5 py-0.5 rounded bg-[#090e1c] border border-purple-500/30 text-purple-200 font-mono text-[11px]"
          >
            {part.slice(1, -1)}
          </code>
        );
      }
      return <React.Fragment key={`${keyPrefix}-t-${i}`}>{part}</React.Fragment>;
    });
  };

  return (
    <div className="space-y-2 leading-relaxed">
      {blocks.map((block, bIdx) => {
        if (block.startsWith("```") && block.endsWith("```")) {
          const lines = block.slice(3, -3).trim().split("\n");
          const firstLine = lines[0] || "";
          const codeBody =
            firstLine && !firstLine.includes(" ") && lines.length > 1
              ? lines.slice(1).join("\n")
              : lines.join("\n");
          return (
            <pre
              key={`code-${bIdx}`}
              className="p-3 rounded-xl bg-[#070b15] border border-[#223052] text-[11px] font-mono text-emerald-300 overflow-x-auto"
            >
              <code>{codeBody}</code>
            </pre>
          );
        }

        const lines = block.split("\n");
        return (
          <div key={`blk-${bIdx}`} className="space-y-1.5">
            {lines.map((rawLine, lIdx) => {
              const line = rawLine.trim();
              if (!line) return <div key={`sp-${lIdx}`} className="h-1" />;

              if (line === "---") {
                return <hr key={`hr-${lIdx}`} className="border-[#223052] my-2" />;
              }
              if (line.startsWith("### ")) {
                return (
                  <h3
                    key={`h3-${lIdx}`}
                    className="text-xs sm:text-sm font-extrabold text-purple-200 pt-1"
                  >
                    {renderInline(line.slice(4), `h3-${bIdx}-${lIdx}`)}
                  </h3>
                );
              }
              if (line.startsWith("#### ")) {
                return (
                  <h4
                    key={`h4-${lIdx}`}
                    className="text-xs font-bold text-amber-300 pt-1"
                  >
                    {renderInline(line.slice(5), `h4-${bIdx}-${lIdx}`)}
                  </h4>
                );
              }
              if (line.startsWith("- ") || line.startsWith("• ")) {
                return (
                  <div key={`li-${lIdx}`} className="flex items-start gap-2 ps-1">
                    <span className="text-purple-400 font-bold mt-0.5">•</span>
                    <span className="flex-1">
                      {renderInline(line.slice(2), `li-${bIdx}-${lIdx}`)}
                    </span>
                  </div>
                );
              }
              if (/^\d+\.\s/.test(line) || /^[১-৯]+\.\s/.test(line)) {
                const dotIdx = line.indexOf(".");
                const numLabel = line.slice(0, dotIdx + 1);
                const rest = line.slice(dotIdx + 1).trim();
                return (
                  <div key={`ol-${lIdx}`} className="flex items-start gap-2 ps-1">
                    <span className="text-emerald-400 font-bold shrink-0">{numLabel}</span>
                    <span className="flex-1">
                      {renderInline(rest, `ol-${bIdx}-${lIdx}`)}
                    </span>
                  </div>
                );
              }
              return (
                <p key={`p-${lIdx}`}>
                  {renderInline(rawLine, `p-${bIdx}-${lIdx}`)}
                </p>
              );
            })}
          </div>
        );
      })}
    </div>
  );
};

export const FraudShieldAssistant: React.FC = () => {
  const { user } = useAuth();
  const { isPhoneMode } = useDeviceMode();
  const { t, lang, dir } = useLanguage();
  const navigate = useNavigate();

  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [showHistorySidebar, setShowHistorySidebar] = useState(false);

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  // Streaming typewriter state
  const [streamingMsgIndex, setStreamingMsgIndex] = useState<number | null>(null);
  const [streamedText, setStreamedText] = useState("");
  const streamTimerRef = useRef<number | null>(null);

  // Rename conversation state
  const [renamingId, setRenamingId] = useState<number | null>(null);
  const [renameTitle, setRenameTitle] = useState("");

  // Copy feedback state
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const scrollToLatest = () => {
    window.setTimeout(() => {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }, 60);
  };

  const stopStreaming = () => {
    if (streamTimerRef.current) {
      window.clearInterval(streamTimerRef.current);
      streamTimerRef.current = null;
    }
    if (streamingMsgIndex !== null) {
      setMessages((prev) =>
        prev.map((m, idx) =>
          idx === streamingMsgIndex && streamedText ? { ...m, content: streamedText } : m
        )
      );
      setStreamingMsgIndex(null);
    }
  };

  const startStreamingText = (fullText: string, msgIndex: number) => {
    if (streamTimerRef.current) {
      window.clearInterval(streamTimerRef.current);
    }
    setStreamingMsgIndex(msgIndex);
    setStreamedText("");
    let pos = 0;
    const step = Math.max(8, Math.ceil(fullText.length / 55));
    streamTimerRef.current = window.setInterval(() => {
      pos += step;
      if (pos >= fullText.length) {
        setStreamedText(fullText);
        setStreamingMsgIndex(null);
        if (streamTimerRef.current) {
          window.clearInterval(streamTimerRef.current);
          streamTimerRef.current = null;
        }
        scrollToLatest();
      } else {
        setStreamedText(fullText.slice(0, pos));
      }
    }, 18);
  };

  const loadConversationList = async () => {
    try {
      const list = await api.request<ConversationSummary[]>("/api/v1/assistant/conversations");
      setConversations(list || []);
    } catch {
      // Ignore if offline
    }
  };

  useEffect(() => {
    if (open && user) {
      loadConversationList();
    }
  }, [open, user]);

  useEffect(() => {
    return () => {
      if (streamTimerRef.current) window.clearInterval(streamTimerRef.current);
    };
  }, []);

  const handleStartNewChat = () => {
    stopStreaming();
    setActiveConvId(null);
    setMessages([]);
    setInput("");
  };

  const handleSelectConversation = async (convId: number) => {
    stopStreaming();
    try {
      const detail = await api.request<{
        id: number;
        title: string;
        messages: ChatMessage[];
      }>(`/api/v1/assistant/conversations/${convId}`);
      setActiveConvId(detail.id);
      setMessages(detail.messages || []);
      setShowHistorySidebar(false);
      scrollToLatest();
    } catch {
      // Ignore
    }
  };

  const handleRenameConversation = async (convId: number) => {
    if (!renameTitle.trim()) {
      setRenamingId(null);
      return;
    }
    try {
      await api.request(`/api/v1/assistant/conversations/${convId}`, {
        method: "PATCH",
        body: JSON.stringify({ title: renameTitle.trim() }),
      });
      setRenamingId(null);
      loadConversationList();
    } catch {
      setRenamingId(null);
    }
  };

  const handleDeleteConversation = async (convId: number) => {
    try {
      await api.request(`/api/v1/assistant/conversations/${convId}`, {
        method: "DELETE",
      });
      if (activeConvId === convId) {
        handleStartNewChat();
      }
      loadConversationList();
    } catch {
      // Ignore
    }
  };

  const handleClearAllConversations = async () => {
    try {
      await api.request("/api/v1/assistant/conversations", {
        method: "DELETE",
      });
      handleStartNewChat();
      setConversations([]);
    } catch {
      // Ignore
    }
  };

  const sendMessage = async (textToSend: string, regenerate = false) => {
    const trimmed = textToSend.trim();
    if (!trimmed || sending) return;

    stopStreaming();

    let nextMessages = [...messages];
    if (regenerate && nextMessages.length > 0 && nextMessages[nextMessages.length - 1].role === "assistant") {
      nextMessages = nextMessages.slice(0, -1);
    } else {
      nextMessages.push({ role: "user", content: trimmed });
    }
    setMessages(nextMessages);
    if (!regenerate) setInput("");
    setSending(true);
    scrollToLatest();

    try {
      const res = await api.request<{
        reply: string;
        conversation_id: number;
        conversation_title: string;
        suggested_actions?: SuggestedAction[];
        topic?: string;
      }>("/api/v1/assistant/chat", {
        method: "POST",
        body: JSON.stringify({
          message: trimmed,
          conversation_id: activeConvId,
          language: lang,
          regenerate,
        }),
      });

      const assistantMsg: ChatMessage = {
        role: "assistant",
        content: res.reply,
        topic: res.topic,
        suggested_actions: res.suggested_actions || [],
      };
      const newIndex = nextMessages.length;
      setMessages([...nextMessages, assistantMsg]);
      setActiveConvId(res.conversation_id);
      loadConversationList();
      startStreamingText(res.reply, newIndex);
      scrollToLatest();
    } catch {
      const fallback = buildClientFallbackAnswer(trimmed, lang);
      const newIndex = nextMessages.length;
      setMessages([
        ...nextMessages,
        {
          role: "assistant",
          content: fallback.content,
          suggested_actions: fallback.suggested_actions,
        },
      ]);
      startStreamingText(fallback.content, newIndex);
      scrollToLatest();
    } finally {
      setSending(false);
    }
  };

  const handleRegenerateLast = () => {
    const lastUserMsg = [...messages].reverse().find((m) => m.role === "user");
    if (lastUserMsg) {
      sendMessage(lastUserMsg.content, true);
    }
  };

  const handleCopyMessage = async (text: string, idx: number) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedIdx(idx);
      window.setTimeout(() => setCopiedIdx(null), 1600);
    } catch {
      // Ignore clipboard failure
    }
  };

  const handleNavigateRoute = (route: string) => {
    navigate(route);
    if (!expanded && (isPhoneMode || window.innerWidth < 768)) {
      setOpen(false);
    }
  };

  const suggestedQuestions = lang === "bn" ? SUGGESTED_QUESTIONS_BN : SUGGESTED_QUESTIONS_EN;

  return (
    <div
      dir={dir}
      className={`fixed z-40 flex flex-col items-end ${
        isPhoneMode
          ? "bottom-20 right-[max(0.875rem,calc(50%-202px))]"
          : "bottom-5 right-5"
      }`}
    >
      {open && (
        <div
          className={`mb-3 bg-[#0b1020] border border-[#3a2c70] rounded-2xl shadow-[0_18px_60px_rgba(20,14,45,0.85)] flex flex-col overflow-hidden transition-all duration-200 ${
            isPhoneMode
              ? "w-[min(398px,calc(100vw-1.5rem))] h-[min(540px,calc(100vh-8rem))]"
              : expanded
              ? "w-[94vw] sm:w-[860px] h-[82vh] max-h-[760px]"
              : "w-[92vw] sm:w-[450px] h-[600px] max-h-[80vh]"
          }`}
        >
          {/* Top Bar */}
          <div className="px-4 py-3 bg-[#141029] border-b border-[#29204d] flex items-center justify-between gap-2 shrink-0">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                type="button"
                onClick={() => setShowHistorySidebar((v) => !v)}
                className={`p-1.5 rounded-lg border text-xs transition-colors ${
                  showHistorySidebar
                    ? "bg-[#2e2259] border-purple-400/50 text-white"
                    : "bg-[#1b1538] border-[#31265c] text-purple-200 hover:text-white"
                }`}
                title={t("ai_history")}
              >
                <History className="w-4 h-4" />
              </button>

              <div className="relative w-8 h-8 rounded-lg bg-[#2e2259] border border-[#6d4aff]/50 flex items-center justify-center shrink-0">
                <Bot className="w-4 h-4 text-[#c4b5fd] fs-ai-bot-alive" />
              </div>
              <div className="truncate">
                <div className="text-xs font-bold text-white flex items-center gap-1.5">
                  <span className="truncate">FraudShield AI Assistant</span>
                  <Sparkles className="w-3 h-3 text-amber-300 shrink-0" />
                </div>
                <div className="text-[10px] text-[#a78bfa] truncate">
                  Website Expert &amp; Conversational AI
                </div>
              </div>
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={handleStartNewChat}
                className="px-2.5 py-1.5 rounded-lg bg-[#241b47] hover:bg-[#322663] border border-purple-500/30 text-[11px] font-semibold text-purple-200 inline-flex items-center gap-1 transition-colors"
                title={t("ai_new_chat")}
              >
                <MessageSquarePlus className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">{t("ai_new_chat")}</span>
              </button>

              <button
                type="button"
                onClick={() => setExpanded((v) => !v)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-[#231b45]"
                title={expanded ? "Compact view" : "Expand view"}
              >
                {expanded ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
              </button>

              <button
                type="button"
                onClick={() => setOpen(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-[#231b45]"
                aria-label="Close FraudShield AI Assistant"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Body: Optional History Sidebar + Chat Stream */}
          <div className="flex-1 min-h-0 flex relative overflow-hidden">
            {/* Conversation History Sidebar */}
            {showHistorySidebar && (
              <div
                className={`bg-[#080c18] border-e border-[#1e2946] flex flex-col shrink-0 ${
                  isPhoneMode ? "absolute inset-y-0 left-0 w-64 z-30 shadow-2xl" : "w-64 z-20"
                }`}
              >
                <div className="p-3 border-b border-[#18223a] flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-200 uppercase tracking-wider">
                    {t("ai_history")}
                  </span>
                  {conversations.length > 0 && (
                    <button
                      type="button"
                      onClick={handleClearAllConversations}
                      className="text-[11px] text-red-400 hover:text-red-300 font-semibold"
                    >
                      {t("ai_clear_all")}
                    </button>
                  )}
                </div>

                <div className="flex-1 overflow-y-auto p-2 space-y-1.5 text-xs">
                  {conversations.length === 0 ? (
                    <div className="p-3 text-slate-500 text-center">No saved chats yet.</div>
                  ) : (
                    conversations.map((c) => (
                      <div
                        key={c.id}
                        className={`group rounded-lg p-2 border transition-colors ${
                          activeConvId === c.id
                            ? "bg-[#221a44] border-purple-500/50 text-white"
                            : "bg-[#0d1324] border-[#1a243d] text-slate-300 hover:border-purple-500/30"
                        }`}
                      >
                        {renamingId === c.id ? (
                          <div className="flex items-center gap-1">
                            <input
                              type="text"
                              value={renameTitle}
                              onChange={(e) => setRenameTitle(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") handleRenameConversation(c.id);
                              }}
                              className="w-full px-2 py-1 rounded bg-[#070b14] border border-purple-400 text-white text-xs"
                              autoFocus
                            />
                            <button
                              type="button"
                              onClick={() => handleRenameConversation(c.id)}
                              className="p-1 text-emerald-400"
                            >
                              <Check className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ) : (
                          <div className="flex items-center justify-between gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleSelectConversation(c.id)}
                              className="flex-1 text-start truncate font-medium"
                            >
                              {c.title}
                            </button>
                            <div className="flex items-center gap-1 opacity-75 group-hover:opacity-100 shrink-0">
                              <button
                                type="button"
                                onClick={() => {
                                  setRenamingId(c.id);
                                  setRenameTitle(c.title);
                                }}
                                className="p-1 text-slate-400 hover:text-purple-300"
                                title="Rename"
                              >
                                <Edit3 className="w-3 h-3" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleDeleteConversation(c.id)}
                                className="p-1 text-slate-400 hover:text-red-400"
                                title="Delete"
                              >
                                <Trash2 className="w-3 h-3" />
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}

            {/* Main Chat Messages Area */}
            <div className="flex-1 flex flex-col min-w-0 bg-[#0b1020]">
              <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
                {/* Welcome Card + Suggested Questions */}
                {messages.length === 0 && (
                  <div className="space-y-4">
                    <div className="p-4 rounded-2xl bg-gradient-to-br from-[#171233] via-[#11172b] to-[#0c1222] border border-[#2f255c] space-y-2">
                      <div className="flex items-center gap-2 text-purple-300 font-bold">
                        <Bot className="w-4 h-4 text-emerald-400" />
                        <span>FinSphere AI – FraudShield Assistant</span>
                      </div>
                      <p className="text-slate-200 leading-relaxed">{t("ai_welcome_msg")}</p>
                    </div>

                    <div className="space-y-2">
                      <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
                        Suggested Questions
                      </div>
                      <div className="grid grid-cols-1 gap-1.5">
                        {suggestedQuestions.map((q) => (
                          <button
                            key={q}
                            type="button"
                            onClick={() => sendMessage(q)}
                            className="px-3 py-2 rounded-xl bg-[#11182d] hover:bg-[#1e1842] border border-[#223052] hover:border-purple-500/40 text-start text-slate-200 flex items-center justify-between gap-2 transition-all"
                          >
                            <span>{q}</span>
                            <ArrowRight className="w-3.5 h-3.5 text-purple-400 shrink-0" />
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                )}

                {/* Conversation Thread */}
                {messages.map((m, idx) => {
                  const isUser = m.role === "user";
                  const isStreamingThis = streamingMsgIndex === idx;
                  const displayedContent = isStreamingThis ? streamedText : m.content;

                  return (
                    <div
                      key={idx}
                      className={`flex flex-col ${isUser ? "items-end" : "items-start"}`}
                    >
                      <div className="flex items-start gap-2.5 max-w-[94%]">
                        {!isUser && (
                          <div className="w-7 h-7 rounded-lg bg-[#251b4a] border border-purple-500/40 flex items-center justify-center shrink-0 mt-0.5">
                            <Bot className="w-3.5 h-3.5 text-purple-300" />
                          </div>
                        )}

                        <div
                          className={`rounded-2xl px-3.5 py-3 ${
                            isUser
                              ? "bg-[#4c3599] text-white"
                              : "bg-[#12192e] border border-[#233154] text-slate-200"
                          }`}
                        >
                          {isUser ? (
                            <div className="whitespace-pre-line">{displayedContent}</div>
                          ) : (
                            <MarkdownRenderer content={displayedContent} />
                          )}

                          {/* Verified In-App Navigation Links */}
                          {!isUser &&
                            !isStreamingThis &&
                            m.suggested_actions &&
                            m.suggested_actions.length > 0 && (
                              <div className="mt-3 pt-2.5 border-t border-[#1f2c4d] flex flex-wrap gap-1.5">
                                {m.suggested_actions.map((act) => (
                                  <button
                                    key={act.route}
                                    type="button"
                                    onClick={() => handleNavigateRoute(act.route)}
                                    className="px-2.5 py-1 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-emerald-300 text-[11px] font-semibold inline-flex items-center gap-1 transition-colors"
                                  >
                                    <span>{act.label}</span>
                                    <ArrowRight className="w-3 h-3" />
                                  </button>
                                ))}
                              </div>
                            )}

                          {/* Copy & Regenerate Action Bar for Assistant Messages */}
                          {!isUser && !isStreamingThis && (
                            <div className="mt-2.5 pt-2 border-t border-[#1a2540] flex items-center gap-3 text-[11px] text-slate-400">
                              <button
                                type="button"
                                onClick={() => handleCopyMessage(m.content, idx)}
                                className="inline-flex items-center gap-1 hover:text-white transition-colors"
                              >
                                {copiedIdx === idx ? (
                                  <>
                                    <Check className="w-3 h-3 text-emerald-400" />
                                    <span className="text-emerald-300">{t("ai_copied")}</span>
                                  </>
                                ) : (
                                  <>
                                    <Copy className="w-3 h-3" />
                                    <span>{t("ai_copy")}</span>
                                  </>
                                )}
                              </button>

                              {idx === messages.length - 1 && (
                                <button
                                  type="button"
                                  disabled={sending}
                                  onClick={handleRegenerateLast}
                                  className="inline-flex items-center gap-1 hover:text-purple-300 transition-colors"
                                >
                                  <RefreshCw className="w-3 h-3" />
                                  <span>{t("ai_regenerate")}</span>
                                </button>
                              )}
                            </div>
                          )}
                        </div>

                        {isUser && (
                          <UserAvatar
                            fullName={user?.full_name}
                            email={user?.email}
                            avatarUrl={user?.avatar_url}
                            size="xs"
                            className="mt-0.5"
                          />
                        )}
                      </div>
                    </div>
                  );
                })}

                {/* Typing Indicator */}
                {sending && (
                  <div className="flex items-center gap-2.5 text-xs text-purple-300">
                    <div className="w-7 h-7 rounded-lg bg-[#251b4a] border border-purple-500/40 flex items-center justify-center">
                      <Bot className="w-3.5 h-3.5 text-purple-300 animate-pulse" />
                    </div>
                    <div className="px-3.5 py-2.5 rounded-2xl bg-[#12192e] border border-[#233154] flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-purple-400 animate-bounce" />
                      <span className="w-2 h-2 rounded-full bg-emerald-400 animate-bounce" />
                      <span className="w-2 h-2 rounded-full bg-amber-400 animate-bounce" />
                      <span className="text-[11px] text-slate-300 ms-1">
                        FraudShield AI is thinking...
                      </span>
                    </div>
                  </div>
                )}

                <div ref={messagesEndRef} />
              </div>

              {/* Stop Generating Button when streaming */}
              {streamingMsgIndex !== null && (
                <div className="px-4 py-1.5 bg-[#0d1326] border-t border-[#1b2540] flex justify-center">
                  <button
                    type="button"
                    onClick={stopStreaming}
                    className="px-3 py-1 rounded-lg bg-red-500/15 hover:bg-red-500/25 border border-red-500/40 text-red-300 text-[11px] font-semibold inline-flex items-center gap-1.5"
                  >
                    <Square className="w-3 h-3 fill-current" />
                    <span>{t("ai_stop")}</span>
                  </button>
                </div>
              )}

              {/* Input Composer */}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  sendMessage(input);
                }}
                className="p-3 border-t border-[#1c2540] bg-[#080c17] flex items-center gap-2"
              >
                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder={t("ai_placeholder")}
                  className="flex-1 px-3.5 py-2.5 rounded-xl bg-[#0d1322] border border-[#243052] text-xs text-white focus:outline-none focus:border-purple-500"
                />
                <button
                  type="submit"
                  disabled={sending || !input.trim()}
                  className="p-2.5 rounded-xl bg-[#4c3599] hover:bg-[#5e42bd] disabled:opacity-50 text-white transition-colors"
                  aria-label="Send message"
                >
                  <Send className="w-4 h-4" />
                </button>
              </form>
            </div>
          </div>
        </div>
      )}

      {/* Floating Trigger Button */}
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="group fs-keep-dark flex items-center gap-2.5 pl-2.5 pr-4 py-2 rounded-full bg-gradient-to-r from-[#2e2259] to-[#1b163b] hover:from-[#3d2d75] hover:to-[#271e57] border border-[#7c5cff]/60 text-white shadow-[0_0_26px_rgba(124,92,255,0.48)] transition-all"
        title="Open FraudShield AI Assistant"
      >
        <span className="relative w-8 h-8 rounded-full flex items-center justify-center shrink-0 bg-[#181236]">
          <span
            aria-hidden="true"
            className="fs-ai-halo-spin absolute inset-0 rounded-full"
            style={{
              background:
                "conic-gradient(from 0deg, rgba(196,181,253,0.9), rgba(56,189,248,0.6), rgba(124,92,255,0.15) 65%, transparent)",
              padding: "1.5px",
              WebkitMask:
                "linear-gradient(#fff 0 0) content-box, linear-gradient(#fff 0 0)",
              WebkitMaskComposite: "xor",
              maskComposite: "exclude",
            }}
          />
          <Bot className="relative w-[18px] h-[18px] text-[#c4b5fd] fs-ai-bot-alive drop-shadow-[0_0_6px_rgba(196,181,253,0.65)]" />
          <span className="absolute -top-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-emerald-400 border-2 border-[#1b163b] animate-pulse" />
        </span>
        <span className="text-xs font-semibold tracking-wide">FraudShield AI</span>
      </button>
    </div>
  );
};
