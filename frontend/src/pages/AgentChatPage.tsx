import { useEffect, useRef, useState, type FormEvent } from "react";
import { askAgent } from "../api/agent";
import { apiErrorMessage } from "../api/errors";
import { useToast } from "../components/ToastContext";
import { StatusLine } from "../components/Spinner";

interface Turn {
  prompt: string;
  agent: string;
  response: string;
}

const MAX_INPUT_HEIGHT = 200;

export function AgentChatPage() {
  const { showToast } = useToast();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [prompt, setPrompt] = useState("");
  const [sending, setSending] = useState(false);
  const [pendingPrompt, setPendingPrompt] = useState<string | null>(null);
  const threadRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    threadRef.current?.scrollTo({ top: threadRef.current.scrollHeight, behavior: "smooth" });
  }, [turns, pendingPrompt]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_INPUT_HEIGHT)}px`;
  }, [prompt]);

  async function handleSend(e: FormEvent) {
    e.preventDefault();
    const trimmed = prompt.trim();
    if (!trimmed || sending) return;
    setSending(true);
    setPendingPrompt(trimmed);
    setPrompt("");
    try {
      const result = await askAgent(trimmed);
      setTurns((prev) => [...prev, { prompt: trimmed, agent: result.agent, response: result.response }]);
    } catch (err) {
      showToast(apiErrorMessage(err, "The agent couldn't process that request."), "error");
    } finally {
      setSending(false);
      setPendingPrompt(null);
    }
  }

  return (
    <div className="chat-page">
      <div className="chat-page-header">
        <h1>Agent Chat</h1>
        <p className="text-muted">Ask questions or make changes to your own data in plain language.</p>
      </div>

      <div className="card chat-thread-card" ref={threadRef}>
        {turns.length === 0 && !pendingPrompt ? (
          <div className="empty-state">No messages yet — say hello.</div>
        ) : (
          <div className="chat-thread">
            {turns.map((turn, i) => (
              <div className="chat-turn" key={i}>
                <div className="chat-bubble user">{turn.prompt}</div>
                <div>
                  <span className="badge badge-accent badge-mono" style={{ marginBottom: 6 }}>
                    {turn.agent}
                  </span>
                  <div className="chat-bubble agent">{turn.response}</div>
                </div>
              </div>
            ))}
            {pendingPrompt && (
              <div className="chat-turn">
                <div className="chat-bubble user">{pendingPrompt}</div>
                <div className="chat-bubble agent">
                  <StatusLine text="Thinking..." />
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      <form className="card chat-input-form" onSubmit={handleSend}>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="agent-prompt">Message</label>
          <textarea
            id="agent-prompt"
            ref={textareaRef}
            className="chat-input"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="e.g. What are my open todos?"
            disabled={sending}
            rows={1}
            required
          />
        </div>
        <button type="submit" className="btn btn-primary btn-send" disabled={sending}>
          Send
        </button>
      </form>
    </div>
  );
}
