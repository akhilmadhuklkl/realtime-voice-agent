"use client";

import { GoogleGenAI, type LiveServerMessage, type Session as GeminiSession } from "@google/genai";
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type Session = {
  id: string;
  mode: "mock" | "realtime";
  status: "created" | "active" | "ended" | "failed";
  created_at: string;
  ended_at: string | null;
};

type Slot = { id: string; starts_at: string; ends_at: string };
type Proposal = {
  id: string;
  session_id: string;
  slot: Slot;
  status: "pending" | "confirmed" | "declined";
  booking_id: string | null;
};
type TurnResult = {
  session_id: string;
  user_text: string;
  assistant_text: string;
  tool_events: { name: string; status: string; summary: string }[];
  proposal: Proposal | null;
};
type TranscriptItem = {
  id: string;
  role: "user" | "assistant";
  text: string;
  time: string;
};
type SpeechRecognitionAlternative = { transcript: string };
type SpeechRecognitionResult = ArrayLike<SpeechRecognitionAlternative>;
type SpeechRecognitionEvent = { resultIndex: number; results: ArrayLike<SpeechRecognitionResult> };
type SpeechRecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};
type SpeechRecognitionConstructor = new () => SpeechRecognitionLike;
type SpeechWindow = Window & {
  SpeechRecognition?: SpeechRecognitionConstructor;
  webkitSpeechRecognition?: SpeechRecognitionConstructor;
};

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  const data = (await response.json().catch(() => null)) as
    | (T & { error?: { message?: string } })
    | null;
  if (!response.ok) {
    throw new Error(data?.error?.message ?? `Request failed (${response.status})`);
  }
  return data as T;
}

function Icon({ name, size = 20 }: { name: string; size?: number }) {
  const common = {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.7,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true as const,
  };
  const paths: Record<string, ReactNode> = {
    wave: <><path d="M2 10v4" /><path d="M6 6v12" /><path d="M10 3v18" /><path d="M14 7v10" /><path d="M18 5v14" /><path d="M22 10v4" /></>,
    mic: <><rect x="9" y="2.5" width="6" height="12" rx="3" /><path d="M5 11.5a7 7 0 0 0 14 0M12 18.5v3M9 21.5h6" /></>,
    stop: <><rect x="5" y="5" width="14" height="14" rx="3" /></>,
    calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18" /><path d="m9 15 2 2 4-4" /></>,
    sparkle: <><path d="m12 3 1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2L12 3Z" /><path d="m19 14 1 2.5 2 1-2 1L19 21l-1-2.5-2-1 2-1 1-2.5Z" /></>,
    send: <><path d="m22 2-7 20-4-9-9-4 20-7Z" /><path d="M22 2 11 13" /></>,
    check: <><path d="m5 12 4 4L19 6" /></>,
    shield: <><path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Z" /><path d="m9 12 2 2 4-4" /></>,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    arrow: <><path d="M5 12h14M13 6l6 6-6 6" /></>,
    plus: <><path d="M12 5v14M5 12h14" /></>,
    close: <><path d="m6 6 12 12M18 6 6 18" /></>,
  };
  return <svg {...common}>{paths[name] ?? paths.sparkle}</svg>;
}

function formatSlot(value: string) {
  return new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "UTC",
    timeZoneName: "short",
  }).format(new Date(value));
}

function formatTime(value: string) {
  return new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit" }).format(
    new Date(value),
  );
}

export default function Home() {
  const [selectedMode, setSelectedMode] = useState<"mock" | "realtime">("mock");
  const [session, setSession] = useState<Session | null>(null);
  const [transcript, setTranscript] = useState<TranscriptItem[]>([]);
  const [partialUserText, setPartialUserText] = useState("");
  const [partialAssistantText, setPartialAssistantText] = useState("");
  const [slots, setSlots] = useState<Slot[]>([]);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [toolActivity, setToolActivity] = useState<string[]>([]);
  const [speakReplies, setSpeakReplies] = useState(true);
  const [microphoneMuted, setMicrophoneMuted] = useState(false);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const liveSessionRef = useRef<GeminiSession | null>(null);
  const inputContextRef = useRef<AudioContext | null>(null);
  const outputContextRef = useRef<AudioContext | null>(null);
  const inputNodeRef = useRef<AudioWorkletNode | null>(null);
  const nextPlaybackTimeRef = useRef(0);
  const inputBufferRef = useRef<Float32Array>(new Float32Array(0));
  const playbackSourcesRef = useRef<Set<AudioBufferSourceNode>>(new Set());
  const assistantTranscriptBufferRef = useRef("");
  const handledToolCallsRef = useRef<Set<string>>(new Set());
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);

  const active = session?.status === "active";

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [transcript]);

  useEffect(() => () => recognitionRef.current?.stop(), []);

  async function loadAvailability(sessionId: string) {
    const response = await requestJson<Slot[]>(
      `/api/v1/sessions/${sessionId}/appointments/availability`,
    );
    setSlots(response);
  }

  async function startSession() {
    setBusy(true);
    setError(null);
    setNotice(null);
    setTranscript([]);
    setPartialUserText("");
    setPartialAssistantText("");
    setToolActivity([]);
    setProposal(null);
    handledToolCallsRef.current.clear();
    inputBufferRef.current = new Float32Array(0);
    assistantTranscriptBufferRef.current = "";
    let createdSession: Session | null = null;
    try {
      if (selectedMode === "realtime") {
        inputContextRef.current = new AudioContext();
        outputContextRef.current = new AudioContext({ sampleRate: 24000 });
        void inputContextRef.current.resume();
        void outputContextRef.current.resume();
      }
      const started = await requestJson<Session>("/api/v1/sessions", {
        method: "POST",
        body: JSON.stringify({ mode: selectedMode }),
      });
      createdSession = started;
      setSession(started);
      if (started.mode === "realtime") {
        await connectRealtime(started);
      }
      await loadAvailability(started.id);
      setTranscript([
        {
          id: crypto.randomUUID(),
          role: "assistant",
          text: started.mode === "realtime"
            ? "You’re connected. I can help find a time and prepare a booking for your review. What would you like to schedule?"
            : "Hi there. I can look up available appointments and prepare a booking for your review. Try asking me what times are available.",
          time: new Date().toISOString(),
        },
      ]);
    } catch (caught) {
      closeRealtimeConnection();
      if (createdSession) {
        void requestJson(`/api/v1/sessions/${createdSession.id}`, { method: "DELETE" }).catch(() => undefined);
      }
      setSession(null);
      setError(caught instanceof Error ? caught.message : "Could not start a session.");
    } finally {
      setBusy(false);
    }
  }

  function closeRealtimeConnection() {
    liveSessionRef.current?.close();
    liveSessionRef.current = null;
    for (const source of playbackSourcesRef.current) source.stop();
    playbackSourcesRef.current.clear();
    inputNodeRef.current?.disconnect();
    inputNodeRef.current = null;
    void inputContextRef.current?.close();
    inputContextRef.current = null;
    void outputContextRef.current?.close();
    outputContextRef.current = null;
    nextPlaybackTimeRef.current = 0;
    inputBufferRef.current = new Float32Array(0);
    assistantTranscriptBufferRef.current = "";
    mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    mediaStreamRef.current = null;
    setListening(false);
    setMicrophoneMuted(false);
  }

  async function connectRealtime(started: Session) {
    const credentials = await requestJson<{ token: string; model: string }>(
      `/api/v1/sessions/${started.id}/realtime-credentials`,
      { method: "POST" },
    );
    const ai = new GoogleGenAI({ apiKey: credentials.token, httpOptions: { apiVersion: "v1alpha" } });
    let resolveSetup!: () => void;
    let rejectSetup!: (error: Error) => void;
    let setupComplete = false;
    const setupReady = new Promise<void>((resolve, reject) => {
      resolveSetup = resolve;
      rejectSetup = reject;
    });
    const session = await ai.live.connect({
      model: credentials.model,
      callbacks: {
        onopen: () => setNotice("Gemini Live is completing its session setup…"),
        onmessage: (message) => {
          if (message.setupComplete && !setupComplete) {
            setupComplete = true;
            resolveSetup();
          }
          handleRealtimeEvent(message, started.id);
        },
        onerror: () => {
          const error = new Error("Gemini Live reported a connection error. Try restarting the session.");
          rejectSetup(error);
          setError(error.message);
        },
        onclose: () => {
          setListening(false);
          if (!setupComplete) rejectSetup(new Error("Gemini Live closed before setup completed."));
        },
      },
    });
    liveSessionRef.current = session;
    let setupTimeout = 0;
    try {
      await Promise.race([
        setupReady,
        new Promise<never>((_resolve, reject) => {
          setupTimeout = window.setTimeout(
            () => reject(new Error("Gemini Live session setup timed out. Please try again.")),
            15_000,
          );
        }),
      ]);
    } finally {
      window.clearTimeout(setupTimeout);
    }
    const mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    mediaStreamRef.current = mediaStream;
    const inputContext = inputContextRef.current ?? new AudioContext();
    const outputContext = outputContextRef.current ?? new AudioContext({ sampleRate: 24000 });
    inputContextRef.current = inputContext;
    outputContextRef.current = outputContext;
    await Promise.all([
      inputContext.audioWorklet.addModule("/pcm-capture-processor.js"),
      inputContext.resume(),
      outputContext.resume(),
    ]);
    const source = inputContext.createMediaStreamSource(mediaStream);
    const inputNode = new AudioWorkletNode(inputContext, "pcm-capture-processor");
    inputNodeRef.current = inputNode;
    inputNode.port.onmessage = (event: MessageEvent<Float32Array>) => {
      if (!mediaStream.getAudioTracks()[0]?.enabled || liveSessionRef.current !== session) return;
      const samples = downsampleTo16k(event.data, inputContext.sampleRate);
      const combined = new Float32Array(inputBufferRef.current.length + samples.length);
      combined.set(inputBufferRef.current);
      combined.set(samples, inputBufferRef.current.length);
      let offset = 0;
      while (combined.length - offset >= 1600) {
        session.sendRealtimeInput({
          audio: {
            data: encodePcm16(combined.subarray(offset, offset + 1600)),
            mimeType: "audio/pcm;rate=16000",
          },
        });
        offset += 1600;
      }
      inputBufferRef.current = combined.slice(offset);
    };
    source.connect(inputNode);
    inputNode.connect(inputContext.destination);
    setSession({ ...started, status: "active" });
    setListening(true);
  }

  function downsampleTo16k(samples: Float32Array, sourceRate: number): Float32Array {
    const ratio = sourceRate / 16000;
    const output = new Float32Array(Math.floor(samples.length / ratio));
    for (let index = 0; index < output.length; index += 1) {
      const start = Math.floor(index * ratio);
      const end = Math.min(Math.floor((index + 1) * ratio), samples.length);
      let sum = 0;
      for (let sample = start; sample < end; sample += 1) sum += samples[sample] ?? 0;
      output[index] = end > start ? sum / (end - start) : 0;
    }
    return output;
  }

  function encodePcm16(samples: Float32Array): string {
    const bytes = new Uint8Array(samples.length * 2);
    const view = new DataView(bytes.buffer);
    for (let index = 0; index < samples.length; index += 1) {
      const value = Math.max(-1, Math.min(1, samples[index] ?? 0));
      view.setInt16(index * 2, value < 0 ? value * 32768 : value * 32767, true);
    }
    let binary = "";
    for (const byte of bytes) binary += String.fromCharCode(byte);
    return btoa(binary);
  }

  function playGeminiAudio(encoded: string) {
    const context = outputContextRef.current;
    if (!context) return;
    const binary = atob(encoded);
    const pcm = new Int16Array(binary.length / 2);
    for (let index = 0; index < pcm.length; index += 1) {
      pcm[index] = (binary.charCodeAt(index * 2) | (binary.charCodeAt(index * 2 + 1) << 8)) << 16 >> 16;
    }
    const buffer = context.createBuffer(1, pcm.length, 24000);
    const channel = buffer.getChannelData(0);
    for (let index = 0; index < pcm.length; index += 1) channel[index] = (pcm[index] ?? 0) / 32768;
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(context.destination);
    playbackSourcesRef.current.add(source);
    source.onended = () => playbackSourcesRef.current.delete(source);
    const startAt = Math.max(context.currentTime + 0.02, nextPlaybackTimeRef.current);
    source.start(startAt);
    nextPlaybackTimeRef.current = startAt + buffer.duration;
  }

  function appendRealtimeTranscript(sessionId: string, role: "user" | "assistant", text: string) {
    const clean = text.trim();
    if (!clean) return;
    setTranscript((items) => [...items, {
      id: crypto.randomUUID(),
      role,
      text: clean,
      time: new Date().toISOString(),
    }]);
    void requestJson(`/api/v1/sessions/${sessionId}/events`, {
      method: "POST",
      body: JSON.stringify({ event_type: "transcript", role, text: clean, data: {} }),
    }).catch(() => undefined);
  }

  function handleRealtimeEvent(event: LiveServerMessage, sessionId: string) {
    const content = event.serverContent;
    if (content?.interrupted) {
      for (const source of playbackSourcesRef.current) source.stop();
      playbackSourcesRef.current.clear();
      nextPlaybackTimeRef.current = outputContextRef.current?.currentTime ?? 0;
    }
    if (content?.inputTranscription?.text) {
      setPartialUserText("");
      appendRealtimeTranscript(sessionId, "user", content.inputTranscription.text);
    }
    if (content?.outputTranscription?.text) {
      assistantTranscriptBufferRef.current += content.outputTranscription.text;
      setPartialAssistantText(assistantTranscriptBufferRef.current);
    }
    for (const part of content?.modelTurn?.parts ?? []) {
      if (part.inlineData?.data) playGeminiAudio(part.inlineData.data);
    }
    if (content?.turnComplete && assistantTranscriptBufferRef.current) {
      appendRealtimeTranscript(sessionId, "assistant", assistantTranscriptBufferRef.current);
      assistantTranscriptBufferRef.current = "";
      setPartialAssistantText("");
    }
    if (event.toolCall?.functionCalls?.length) {
      void executeRealtimeTools(sessionId, event.toolCall.functionCalls);
    }
  }

  async function executeRealtimeTools(
    sessionId: string,
    calls: { id?: string; name?: string; args?: Record<string, unknown> }[],
  ) {
    const responses: { id: string; name: string; response: Record<string, unknown> }[] = [];
    for (const call of calls) {
      if (!call.id || !call.name) continue;
      responses.push(await executeRealtimeTool(sessionId, call.id, call.name, call.args ?? {}));
    }
    if (responses.length) liveSessionRef.current?.sendToolResponse({ functionResponses: responses });
  }

  async function executeRealtimeTool(
    sessionId: string,
    callId: string,
    name: string,
    argumentsValue: Record<string, unknown>,
  ): Promise<{ id: string; name: string; response: Record<string, unknown> }> {
    if (handledToolCallsRef.current.has(callId)) {
      return { id: callId, name, response: { status: "already_processed" } };
    }
    handledToolCallsRef.current.add(callId);
    let output: Record<string, unknown>;
    try {
      const result = await requestJson<{
        result: Record<string, unknown>;
        tool_event: { name: string; status: string; summary: string };
      }>(`/api/v1/sessions/${sessionId}/tools`, {
        method: "POST",
        body: JSON.stringify({ name, arguments: argumentsValue }),
      });
      output = result.result;
      setToolActivity((items) => [`${result.tool_event.name} · ${result.tool_event.summary}`, ...items]);
      const pending = result.result.proposal as Proposal | undefined;
      if (pending?.id) {
        setProposal(pending);
        setNotice("Review the exact appointment below. It will only be booked after you confirm.");
      }
      if (name === "list_availability") await loadAvailability(sessionId);
    } catch (caught) {
      output = { error: caught instanceof Error ? caught.message : "Tool request failed." };
      setError(caught instanceof Error ? caught.message : "The appointment tool could not complete that request.");
    }
    return { id: callId, name, response: output };
  }

  async function endSession() {
    if (!session || !active) return;
    recognitionRef.current?.stop();
    closeRealtimeConnection();
    setListening(false);
    setBusy(true);
    setError(null);
    try {
      const ended = await requestJson<Session>(`/api/v1/sessions/${session.id}`, {
        method: "DELETE",
      });
      setSession(ended);
      setNotice("Session ended. Your local demo state will be cleared when the API restarts.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not end the session.");
    } finally {
      setBusy(false);
    }
  }

  async function submitText(text: string) {
    if (!session || !active || !text.trim() || busy) return;
    const cleanText = text.trim();
    setDraft("");
    setBusy(true);
    setError(null);
    setNotice(null);
    setTranscript((items) => [
      ...items,
      { id: crypto.randomUUID(), role: "user", text: cleanText, time: new Date().toISOString() },
    ]);
    if (session.mode === "realtime") {
      const liveSession = liveSessionRef.current;
      if (!liveSession) {
        setError("The Gemini Live session is not ready. Try reconnecting the session.");
        setBusy(false);
        return;
      }
      liveSession.sendRealtimeInput({ text: cleanText });
      setBusy(false);
      return;
    }
    try {
      const turn = await requestJson<TurnResult>(`/api/v1/sessions/${session.id}/turns`, {
        method: "POST",
        body: JSON.stringify({ text: cleanText }),
      });
      setTranscript((items) => [
        ...items,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          text: turn.assistant_text,
          time: new Date().toISOString(),
        },
      ]);
      if (turn.tool_events.length) {
        setToolActivity((items) => [
          ...turn.tool_events.map((event) => `${event.name} · ${event.summary}`),
          ...items,
        ]);
      }
      if (turn.proposal) {
        setProposal(turn.proposal);
        setNotice("Review the exact appointment below. It will only be booked after you confirm.");
      }
      if (session.mode === "mock" && speakReplies && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(new SpeechSynthesisUtterance(turn.assistant_text));
      }
      if (turn.tool_events.some((event) => event.name === "list_availability")) {
        await loadAvailability(session.id);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not send your message.");
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitText(draft);
  }

  function toggleMicrophone() {
    if (!active || busy) return;
    if (session?.mode === "realtime") {
      const nextMuted = !microphoneMuted;
      mediaStreamRef.current?.getAudioTracks().forEach((track) => { track.enabled = !nextMuted; });
      setMicrophoneMuted(nextMuted);
      setListening(!nextMuted);
      return;
    }
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    const speechWindow = window as SpeechWindow;
    const SpeechRecognition = speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setError("Speech recognition is unavailable in this browser. You can still type a message below.");
      return;
    }
    const recognition = new SpeechRecognition();
    recognition.lang = "en-US";
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.onresult = (event) => {
      const result = event.results[event.resultIndex];
      const recognized = result?.[0]?.transcript?.trim();
      if (recognized) void submitText(recognized);
    };
    recognition.onerror = (event) => {
      setError(
        event.error === "not-allowed"
          ? "Microphone permission was denied. Allow microphone access or use the text box."
          : `Speech recognition ended (${event.error}). You can try again or type instead.`,
      );
      setListening(false);
    };
    recognition.onend = () => setListening(false);
    recognitionRef.current = recognition;
    setError(null);
    setListening(true);
    recognition.start();
  }

  async function confirmProposal(confirmed: boolean) {
    if (!session || !proposal || !active || busy) return;
    setBusy(true);
    setError(null);
    try {
      const result = await requestJson<Proposal>(
        `/api/v1/sessions/${session.id}/proposals/${proposal.id}/confirm`,
        { method: "POST", body: JSON.stringify({ confirmed }) },
      );
      setProposal(result);
      setNotice(
        result.status === "confirmed"
          ? `Appointment confirmed. Booking reference ${result.booking_id?.slice(0, 8)}.`
          : "Proposal declined. The appointment time is still available.",
      );
      if (result.status === "confirmed") setToolActivity((items) => ["confirm_booking · Booking confirmed", ...items]);
      await loadAvailability(session.id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update the proposal.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="workspace-shell">
      <a className="skip-link" href="#conversation">Skip to voice conversation</a>
      <aside className="sidebar">
        <a className="brand" href="#home" aria-label="Resonance home">
          <span className="brand-mark"><Icon name="wave" size={21} /></span>
          <span>resonance<span className="brand-period">.</span></span>
        </a>
        <div className="sidebar-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Workspace navigation">
          <a className="nav-link selected" href="#conversation"><Icon name="wave" size={18} /> Live session</a>
          <a className="nav-link muted-link" href="#appointments"><Icon name="calendar" size={18} /> Appointments <span className="soon-tag">MOCK</span></a>
        </nav>
        <div className="sidebar-bottom">
          <div className="local-card">
            <span className="local-icon"><Icon name="shield" size={17} /></span>
            <div><strong>Local app data</strong><span>Session and booking state stays in the local API.</span></div>
          </div>
          <div className="profile-row"><span className="profile-avatar">AM</span><div><strong>Portfolio demo</strong><span>Local workspace</span></div><span className="profile-dots">···</span></div>
        </div>
      </aside>

      <section className="main-column" id="home">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-slash">/</span><strong>Live session</strong></div>
          <div className="topbar-right"><span className="build-badge"><i /> {session?.mode === "realtime" ? "GEMINI LIVE" : "LOCAL MOCK"}</span><span className="topbar-divider" /><button className="help-link" type="button" onClick={() => setNotice("Mock mode uses browser speech services when you use voice input. Realtime mode sends microphone audio directly to Google Gemini Live using a short-lived session token. Your permanent Gemini API key stays on the backend. The app does not persist raw audio.")}>About this demo <span>↗</span></button></div>
        </header>

        <div className="content-area">
          <div className="page-heading">
            <div><div className="eyebrow"><span className="eyebrow-line" /> CONVERSATIONAL SCHEDULING</div><h1>Your time, <em>well spent.</em></h1><p>Talk through your schedule. We’ll find a time that works.</p></div>
            <div className="heading-meta"><span className="secure-dot" /> PRIVATE SESSION <span className="meta-divider">·</span> LOCAL DEMO</div>
          </div>

          <div className="dashboard-grid">
            <section className="conversation-card" id="conversation" aria-label="Voice conversation" tabIndex={-1}>
              <div className="conversation-head">
                <div className="assistant-identity"><div className="assistant-avatar"><Icon name="sparkle" size={19} /></div><div><strong>Your scheduling assistant</strong><span><i className={active ? "status-dot live" : "status-dot"} /> {active ? "Ready when you are" : "Waiting for a session"}</span></div></div>
                <div className="session-chip"><span className={active ? "status-dot live" : "status-dot"} /> {active ? "CONNECTED" : session?.status.toUpperCase() ?? "OFFLINE"}</div>
              </div>

              <div className="conversation-body">
                {!session && (
                  <div className="empty-state">
                    <div className="empty-orbit"><span className="orbit-ring ring-one" /><span className="orbit-ring ring-two" /><span className="orbit-core"><Icon name="wave" size={28} /></span><span className="orbit-spark spark-a">✳</span><span className="orbit-spark spark-b">✦</span></div>
                    <span className="empty-kicker">A BETTER WAY TO BOOK</span><h2>Let’s find your<br />next open moment.</h2><p>Start a session to explore appointment times<br className="desktop-break" /> and try the voice-first experience.</p><div className="mode-picker" role="group" aria-label="Choose voice mode"><button type="button" aria-pressed={selectedMode === "mock"} className={selectedMode === "mock" ? "mode-option selected" : "mode-option"} onClick={() => setSelectedMode("mock")}><Icon name="sparkle" size={15} /><span>Mock</span></button><button type="button" aria-pressed={selectedMode === "realtime"} className={selectedMode === "realtime" ? "mode-option selected" : "mode-option"} onClick={() => setSelectedMode("realtime")}><Icon name="wave" size={15} /><span>Realtime</span></button></div><button className="primary-button start-button" onClick={() => void startSession()} disabled={busy}><Icon name="plus" size={17} /> {busy ? "Starting session…" : selectedMode === "realtime" ? "Connect with AI" : "Start a mock session"}<Icon name="arrow" size={16} /></button><span className="no-key-note"><Icon name="shield" size={14} /> {selectedMode === "realtime" ? "Gemini Live · backend Gemini API key required" : "No API key needed in mock mode"}</span></div>
                )}
                {session && transcript.length === 0 && <div className="waiting-message"><span className="thinking-orb"><Icon name="sparkle" size={17} /></span><span>Getting things ready…</span></div>}
                {transcript.map((item) => <article className={`message-row ${item.role}`} key={item.id}><div className={`message-avatar ${item.role}`}>{item.role === "assistant" ? <Icon name="sparkle" size={15} /> : "A"}</div><div className="message-content"><div className="message-meta"><strong>{item.role === "assistant" ? "Assistant" : "You"}</strong><time>{formatTime(item.time)}</time></div><p>{item.text}</p></div></article>)}
                {partialUserText && <article className="message-row user partial-message" aria-live="polite"><div className="message-avatar user">A</div><div className="message-content"><div className="message-meta"><strong>You · transcribing</strong></div><p>{partialUserText}<i className="partial-caret" /></p></div></article>}
                {partialAssistantText && <article className="message-row assistant partial-message" aria-live="polite"><div className="message-avatar assistant"><Icon name="sparkle" size={15} /></div><div className="message-content"><div className="message-meta"><strong>Assistant · speaking</strong></div><p>{partialAssistantText}<i className="partial-caret" /></p></div></article>}
                {busy && active && <div className="typing-indicator" aria-label="Assistant is responding"><i /><i /><i /> <span>Thinking through that</span></div>}
                <div ref={transcriptEndRef} />
              </div>

              <div className="composer-wrap">
                {error && <div className="inline-alert error-alert" role="alert"><span>!</span>{error}<button onClick={() => setError(null)} aria-label="Dismiss error"><Icon name="close" size={14} /></button></div>}
                {notice && <div className="inline-alert notice-alert" role="status"><Icon name="check" size={15} />{notice}<button onClick={() => setNotice(null)} aria-label="Dismiss notice"><Icon name="close" size={14} /></button></div>}
                {active ? <form className="composer" onSubmit={onSubmit}><button type="button" className={`mic-button ${listening ? "listening" : ""}`} onClick={toggleMicrophone} disabled={busy} aria-label={session?.mode === "realtime" ? microphoneMuted ? "Unmute microphone" : "Mute microphone" : listening ? "Stop listening" : "Start voice input"}><Icon name={listening ? "stop" : "mic"} size={19} /></button><input aria-label="Message the scheduling assistant" placeholder={listening && session?.mode === "mock" ? "Listening…" : session?.mode === "realtime" ? "Speak or type to your live AI assistant…" : "Ask about a time, or type a message…"} value={draft} onChange={(event) => setDraft(event.target.value)} disabled={busy || (listening && session?.mode === "mock")} /><button type="submit" className="send-button" disabled={!draft.trim() || busy} aria-label="Send message"><Icon name="send" size={18} /></button></form> : session ? <div className="ended-bar"><span><Icon name="clock" size={16} /> This session has ended.</span><button onClick={() => void startSession()}>Start another <Icon name="arrow" size={15} /></button></div> : <div className="composer-placeholder"><span><Icon name="mic" size={17} /></span><div><strong>Your conversation starts here</strong><small>Start a session to enable voice and text input</small></div><kbd>↵</kbd></div>}
                <div className="composer-footer"><span><Icon name="shield" size={13} /> {session?.mode === "realtime" ? "Live audio · not stored by app" : "App does not store audio"}</span>{session?.mode !== "realtime" && <label className="speech-toggle"><input type="checkbox" checked={speakReplies} onChange={(event) => setSpeakReplies(event.target.checked)} /><span className="toggle-track" /><span>Read replies aloud</span></label>}<span className="mock-note">{session?.mode === "realtime" ? "GEMINI LIVE · WEBSOCKET" : "MOCK · BROWSER SPEECH SERVICE"}</span></div>
              </div>
            </section>

            <aside className="details-column">
              <section className="detail-card session-card">
                <div className="card-title-row"><div><span className="section-kicker">SESSION</span><h3>Session details</h3></div><span className="detail-icon"><Icon name="wave" size={17} /></span></div>
                <div className="detail-list"><div><span>Status</span><strong className="detail-status"><i className={active ? "status-dot live" : "status-dot"} /> {active ? "Active" : session?.status === "created" ? "Connecting" : session?.status === "failed" ? "Failed" : session?.status === "ended" ? "Ended" : "Not started"}</strong></div><div><span>Mode</span><strong>{(session?.mode ?? selectedMode) === "realtime" ? "Gemini Live" : "Mock voice"}</strong></div><div><span>Session ID</span><strong className="id-value">{session?.id ? `${session.id.slice(0, 8)}…` : "—"}</strong></div><div><span>Audio storage</span><strong>Off by default</strong></div></div>
                {active ? <button className="end-session-button" onClick={() => void endSession()} disabled={busy}><Icon name="stop" size={15} /> End session</button> : <button className="outline-button" onClick={() => void startSession()} disabled={busy}><Icon name="plus" size={16} /> {busy ? "Starting…" : "Start new session"}</button>}
              </section>

              <section className="detail-card appointment-card" id="appointments">
                <div className="card-title-row"><div><span className="section-kicker">YOUR SCHEDULE</span><h3>Open appointments</h3></div><span className="detail-icon lilac"><Icon name="calendar" size={17} /></span></div>
                {!active ? <div className="card-empty"><span className="mini-empty-icon"><Icon name="calendar" size={19} /></span><p>Start a session to explore<br />available times.</p></div> : slots.length === 0 ? <div className="card-empty"><span className="mini-empty-icon"><Icon name="check" size={19} /></span><p>No open times right now.<br />Ask to check availability again.</p></div> : <div className="slot-list">{slots.slice(0, 4).map((slot) => <div className="slot-row" key={slot.id}><span className="slot-date-mark"><span>{new Intl.DateTimeFormat("en-US", { weekday: "short", timeZone: "UTC" }).format(new Date(slot.starts_at))}</span><strong>{new Intl.DateTimeFormat("en-US", { day: "2-digit", timeZone: "UTC" }).format(new Date(slot.starts_at))}</strong></span><div className="slot-info"><strong>{formatSlot(slot.starts_at)}</strong><span>30 minute appointment</span></div><button type="button" className="slot-add" title={`Ask to book ${slot.id}`} onClick={() => void submitText(`Please book ${slot.id}`)} disabled={busy}><Icon name="plus" size={16} /></button></div>)}</div>}
                <div className="availability-foot"><span><i className="availability-dot" /> {active ? `${slots.length} times available` : "Mock availability"}</span><span>LOCAL DATA</span></div>
              </section>

              {proposal && <section className="detail-card proposal-card"><div className="card-title-row"><div><span className="section-kicker">REVIEW REQUIRED</span><h3>Booking proposal</h3></div><span className="proposal-status">{proposal.status}</span></div><div className="proposal-time"><span><Icon name="calendar" size={17} /></span><div><strong>{formatSlot(proposal.slot.starts_at)}</strong><small>30 minutes · Mock appointment</small></div></div>{proposal.status === "pending" && <><p className="confirm-copy">Nothing is booked yet. Confirm this exact time to continue.</p><button className="confirm-button" onClick={() => void confirmProposal(true)} disabled={busy || !active}><Icon name="check" size={16} /> Confirm appointment</button><button className="decline-button" onClick={() => void confirmProposal(false)} disabled={busy || !active}>Decline proposal</button></>}{proposal.status === "confirmed" && <div className="confirmed-banner"><Icon name="check" size={16} /> Confirmed · {proposal.booking_id?.slice(0, 8)}</div>}{proposal.status === "declined" && <div className="declined-banner">Proposal declined. The time remains available.</div>}</section>}

              <section className="activity-card"><div className="activity-heading"><div><span className="section-kicker">BEHIND THE SCENES</span><h3>Tool activity</h3></div><span className="activity-count">{toolActivity.length.toString().padStart(2, "0")}</span></div>{toolActivity.length ? <div className="activity-list">{toolActivity.slice(0, 5).map((activity, index) => <div className="activity-item" key={`${activity}-${index}`}><span className="activity-check"><Icon name="check" size={12} /></span><span>{activity}</span><time>just now</time></div>)}</div> : <p className="activity-empty">Tool calls and booking actions<br />will appear here as they happen.</p>}<div className="safety-caption"><Icon name="shield" size={15} /><span><strong>Confirmation is always yours.</strong><small>Nothing is booked without your approval.</small></span></div></section>
            </aside>
          </div>
          <footer className="page-footer"><span>DESIGNED FOR CONVERSATION <b>·</b> BUILT FOR CLARITY</span><span>LOCAL-FIRST DEMO <i /></span></footer>
        </div>
      </section>
    </main>
  );
}
