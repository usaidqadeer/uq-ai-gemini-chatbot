import { useCallback, useEffect, useRef, useState } from "react";

import {
  FiArrowUp,
  FiCheck,
  FiCopy,
  FiCpu,
  FiMessageSquare,
  FiPlus,
  FiLogOut,
  FiSquare,
  FiTrash2,
  FiUser,
} from "react-icons/fi";
import { onAuthStateChanged, signOut } from "firebase/auth";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { vscDarkPlus } from "react-syntax-highlighter/dist/esm/styles/prism";
import Auth from "./Auth";
import { auth } from "./firebase";
import "./App.css";

const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const DEFAULT_MODEL = "gemini-3.5-flash-lite";

function normalizeModelName(value) {
  const raw = String(value || "").trim();
  const compact = raw.toLowerCase().replace(/[\s:_-]+/g, "");

  if (compact === "gemini35flashlite") return "gemini-3.5-flash-lite";
  if (compact === "gemini35flash") return "gemini-3.5-flash";
  if (compact === "gemini25flashlite") return "gemini-3.5-flash-lite";
  if (compact === "gemini25flash") return "gemini-3.5-flash";
  return raw;
}

function modelLabel(model) {
  if (model === "gemini-3.5-flash-lite") return "Gemini 3.5 Flash-Lite";
  if (model === "gemini-3.5-flash") return "Gemini 3.5 Flash";
  return model;
}

const welcomeMessage = {
  role: "ai",
  content:
    "Assalam-o-Alaikum! Main UQ AI Assistant hoon. Aap Urdu ya English mein kisi bhi topic par sawal kar sakte hain.",
};

function makeSessionId() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID();
  return `chat-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function MarkdownAnswer({ text }) {
  const [copiedCode, setCopiedCode] = useState("");

  const copyCode = async (code) => {
    await navigator.clipboard.writeText(code);
    setCopiedCode(code);
    window.setTimeout(() => setCopiedCode(""), 1500);
  };

  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        code({ inline, className, children, ...props }) {
          const match = /language-(\w+)/.exec(className || "");
          const code = String(children).replace(/\n$/, "");

          if (inline) return <code className={className} {...props}>{children}</code>;

          return (
            <div className="code-block">
              <div className="code-toolbar">
                <span>{match?.[1] || "code"}</span>
                <button type="button" onClick={() => copyCode(code)}>
                  {copiedCode === code ? <FiCheck /> : <FiCopy />}
                  {copiedCode === code ? "Copied" : "Copy"}
                </button>
              </div>
              <SyntaxHighlighter
                style={vscDarkPlus}
                language={match?.[1] || "text"}
                PreTag="div"
                customStyle={{ margin: 0, borderRadius: "0 0 12px 12px" }}
              >
                {code}
              </SyntaxHighlighter>
            </div>
          );
        },
      }}
    >
      {text}
    </ReactMarkdown>
  );
}

function App() {
  const [currentUser, setCurrentUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [sessionId, setSessionId] = useState(makeSessionId);
  const [messages, setMessages] = useState([welcomeMessage]);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [conversations, setConversations] = useState([]);
  const [models, setModels] = useState([DEFAULT_MODEL]);
  const [selectedModel, setSelectedModel] = useState(DEFAULT_MODEL);
  const [copiedMessage, setCopiedMessage] = useState(-1);
  const abortControllerRef = useRef(null);
  const messagesEndRef = useRef(null);

  useEffect(() => {
    const unsubscribe = onAuthStateChanged(auth, (user) => {
      setCurrentUser(user);
      setAuthLoading(false);
    });

    return unsubscribe;
  }, []);

  const getAuthHeaders = useCallback(async (includeJson = false) => {
    const signedInUser = auth.currentUser;
    if (!signedInUser) throw new Error("Please sign in again.");
    const token = await signedInUser.getIdToken(true);
    return {
      ...(includeJson ? { "Content-Type": "application/json" } : {}),
      Authorization: `Bearer ${token}`,
    };
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const loadModels = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/models`);
      if (!response.ok) return;
      const data = await response.json();
      const list = Array.isArray(data) ? data : data.models;
      if (Array.isArray(list) && list.length) {
        const names = list
          .map((item) =>
            normalizeModelName(
              typeof item === "string" ? item : item.id || item.model || item.name
            )
          )
          .filter(Boolean);
        if (names.length) {
          setModels(names);
          setSelectedModel((current) => names.includes(current) ? current : names[0]);
        }
      }
    } catch {
      // Backend offline ho to default model rehne dein.
    }
  }, []);

  const loadConversations = useCallback(async () => {
    if (!currentUser) return;
    try {
      const response = await fetch(`${API_URL}/conversations`, {
        headers: await getAuthHeaders(),
      });
      if (!response.ok) return;
      const data = await response.json();
      setConversations(Array.isArray(data) ? data : data.conversations || []);
    } catch {
      setConversations([]);
    }
  }, [currentUser, getAuthHeaders]);

  useEffect(() => {
    loadModels();
    loadConversations();
  }, [loadModels, loadConversations]);

  const openConversation = async (id) => {
    if (loading) return;
    try {
      const response = await fetch(`${API_URL}/chat/history/${id}`, {
        headers: await getAuthHeaders(),
      });
      if (!response.ok) throw new Error("History load nahi hui");
      const data = await response.json();
      const history = Array.isArray(data) ? data : data.messages || data.history || [];
      setSessionId(id);
      setMessages(history.length ? history : [welcomeMessage]);
    } catch (error) {
      console.error(error);
    }
  };

  const newConversation = () => {
    if (loading) return;
    setSessionId(makeSessionId());
    setMessages([welcomeMessage]);
    setMessage("");
  };

  const deleteConversation = async (event, id) => {
    event.stopPropagation();
    if (loading) return;
    try {
      const response = await fetch(`${API_URL}/conversations/${id}`, {
        method: "DELETE",
        headers: await getAuthHeaders(),
      });
      if (!response.ok && response.status !== 404) throw new Error("Delete failed");
      if (id === sessionId) newConversation();
      await loadConversations();
    } catch (error) {
      console.error(error);
    }
  };

  const stopGenerating = () => abortControllerRef.current?.abort();

  const sendMessage = async (customMessage) => {
    const cleanMessage = (customMessage ?? message).trim();
    if (!cleanMessage || loading) return;

    setMessages((current) => [...current, { role: "user", content: cleanMessage }]);
    setMessage("");
    setLoading(true);
    abortControllerRef.current = new AbortController();

    try {
      const response = await fetch(`${API_URL}/chat/stream`, {
        method: "POST",
        headers: await getAuthHeaders(true),
        signal: abortControllerRef.current.signal,
        body: JSON.stringify({
          message: cleanMessage,
          session_id: sessionId,
          model_name: selectedModel,
        }),
      });

      if (!response.ok) {
        let detail = "Request failed";
        try {
          const body = await response.json();
          detail = body.detail || detail;
        } catch { /* response JSON nahi tha */ }
        throw new Error(detail);
      }
      if (!response.body) throw new Error("Streaming support nahi mili");

      setMessages((current) => [...current, { role: "ai", content: "" }]);
      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let answer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        answer += decoder.decode(value, { stream: true });
        setMessages((current) => {
          const updated = [...current];
          updated[updated.length - 1] = { role: "ai", content: answer };
          return updated;
        });
      }

      answer += decoder.decode();
      setMessages((current) => {
        const updated = [...current];
        updated[updated.length - 1] = { role: "ai", content: answer };
        return updated;
      });
      await loadConversations();
    } catch (error) {
      if (error.name !== "AbortError") {
        setMessages((current) => [
          ...current,
          { role: "error", content: error.message || "Backend se connection nahi ho saka." },
        ]);
      }
    } finally {
      setLoading(false);
      abortControllerRef.current = null;
    }
  };

  const copyMessage = async (text, index) => {
    await navigator.clipboard.writeText(text);
    setCopiedMessage(index);
    window.setTimeout(() => setCopiedMessage(-1), 1500);
  };

  const handleKeyDown = (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  };

  const suggestions = [
    "Generative AI kya hai?",
    "Python function simple explain karo",
    "FastAPI kis liye use hoti hai?",
  ];

  const handleLogout = async () => {
    try {
      await signOut(auth);
    } catch (error) {
      console.error("Logout failed:", error);
    }
  };

  if (authLoading) {
    return (
      <div className="auth-check-screen">
        <div className="auth-check-logo"><FiCpu /></div>
        <div className="auth-check-spinner" />
        <p>UQ AI load ho raha hai...</p>
      </div>
    );
  }

  if (!currentUser) return <Auth />;

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon"><FiCpu /></div>
          <div><h1>UQ AI</h1><p>Gemini AI Assistant</p></div>
        </div>

        <button className="new-chat" onClick={newConversation} disabled={loading}>
          <FiPlus /> New conversation
        </button>

        <div className="sidebar-info">
          <FiMessageSquare />
          <div><strong>AI Workspace</strong><span>Gemini + FastAPI + React</span></div>
        </div>

        <div className="history-heading">
          <span>CHAT HISTORY</span><b>{conversations.length}</b>
        </div>

        <div className="history-list">
          {conversations.length === 0 ? (
            <p className="empty-history">Abhi koi purani chat nahi hai.</p>
          ) : conversations.map((chat) => {
            const id = chat.session_id || chat.id;
            return (
              <button
                type="button"
                className={`history-item ${id === sessionId ? "active" : ""}`}
                key={id}
                onClick={() => openConversation(id)}
              >
                <FiMessageSquare />
                <span>{chat.title || "New conversation"}</span>
                <i onClick={(event) => deleteConversation(event, id)}><FiTrash2 /></i>
              </button>
            );
          })}
        </div>

        <div className="sidebar-user">
          <div className="sidebar-user-avatar">
            {currentUser.photoURL ? (
              <img src={currentUser.photoURL} alt="User" referrerPolicy="no-referrer" />
            ) : (
              <FiUser />
            )}
          </div>
          <div className="sidebar-user-details">
            <strong>{currentUser.displayName || "UQ AI User"}</strong>
            <span>{currentUser.email}</span>
          </div>
          <button type="button" className="logout-icon" onClick={handleLogout} title="Sign out">
            <FiLogOut />
          </button>
        </div>

        <button className="clear-button" onClick={newConversation} disabled={loading}>
          <FiTrash2 /> Clear conversation
        </button>
      </aside>

      <section className="chat-panel">
        <header className="chat-header">
          <div>
            <span className="eyebrow">GEMINI AI ASSISTANT</span>
            <h2>How can I help you today?</h2>
          </div>
          <div className="status-area">
            <label className="model-selector">
              <span>Model</span>
              <select value={selectedModel} onChange={(e) => setSelectedModel(e.target.value)} disabled={loading}>
                {models.map((model) => (
                  <option value={model} key={model}>{modelLabel(model)}</option>
                ))}
              </select>
            </label>
            <div className="status"><span /> Gemini Online</div>
          </div>
        </header>

        <div className="messages">
          {messages.map((item, index) => (
            <article className={`message ${item.role}`} key={`${item.role}-${index}`}>
              <div className="avatar">{item.role === "user" ? <FiUser /> : <FiCpu />}</div>
              <div className="message-content">
                <span>{item.role === "user" ? "You" : "UQ AI Assistant"}</span>
                {item.content ? (
                  <div className="answer-body">
                    {item.role === "user" ? <p>{item.content}</p> : <MarkdownAnswer text={item.content} />}
                  </div>
                ) : (
                  <div className="typing"><i /><i /><i /></div>
                )}
                {item.role !== "user" && item.content && (
                  <button className="copy-answer" type="button" onClick={() => copyMessage(item.content, index)}>
                    {copiedMessage === index ? <FiCheck /> : <FiCopy />}
                    {copiedMessage === index ? "Copied" : "Copy"}
                  </button>
                )}
              </div>
            </article>
          ))}
          <div ref={messagesEndRef} />
        </div>

        <div className="composer-section">
          <div className="suggestions">
            {suggestions.map((suggestion) => (
              <button key={suggestion} onClick={() => sendMessage(suggestion)} disabled={loading}>
                {suggestion}
              </button>
            ))}
          </div>
          <div className="composer">
            <textarea
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask anything..."
              rows="1"
              maxLength={4000}
              disabled={loading}
            />
            <button
              className={`send-button ${loading ? "stop" : ""}`}
              onClick={loading ? stopGenerating : () => sendMessage()}
              disabled={!loading && !message.trim()}
              aria-label={loading ? "Stop generating" : "Send message"}
            >
              {loading ? <FiSquare /> : <FiArrowUp />}
            </button>
          </div>
          <p className="current-model">Using {selectedModel}</p>
          <p className="disclaimer">Powered by Gemini, FastAPI and React</p>
        </div>
      </section>
    </main>
  );
}

export default App;
