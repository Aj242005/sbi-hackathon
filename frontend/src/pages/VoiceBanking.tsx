import React, { useState, useEffect, useRef } from 'react';
import { Mic, MicOff, Send, Volume2, VolumeX, CheckCircle, XCircle, Info, RefreshCw, Languages, HelpCircle } from 'lucide-react';
import { API_URL } from '../lib/api';

interface Message {
  id: string;
  sender: 'bot' | 'user';
  text: string;
  isStreaming?: boolean;
}

interface ActionPayload {
  action_id: string;
  action_type: 'create_fd' | 'transfer_funds';
  amount: number;
  tenure_months?: number;
  to_account?: string;
  narration?: string;
}

// Typing definitions for Web Speech API to bypass TypeScript compilation issues
type SpeechRecognitionType = any;
const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

const VoiceBanking = () => {
  const [messages, setMessages] = useState<Message[]>([
    { id: '1', sender: 'bot', text: 'Namaste! I am your SANJOG voice assistant. How can I help you today?' }
  ]);
  const [inputText, setInputText] = useState('');
  const [isRecording, setIsRecording] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [language, setLanguage] = useState('en');
  const [isSimplify, setIsSimplify] = useState(false);

  // Session state
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [customerId, setCustomerId] = useState<number | null>(null);
  const [pendingAction, setPendingAction] = useState<ActionPayload | null>(null);

  // Refs for auto-scroll and Speech Recognition
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const recognitionRef = useRef<SpeechRecognitionType | null>(null);
  const currentUtteranceRef = useRef<SpeechSynthesisUtterance | null>(null);

  const token = localStorage.getItem('access_token');

  // Initialize Speech Recognition
  useEffect(() => {
    if (SpeechRecognition) {
      const recognition = new SpeechRecognition();
      recognition.continuous = false;
      recognition.interimResults = false;
      recognition.lang = language === 'hi' ? 'hi-IN' : 'en-US';

      recognition.onstart = () => {
        setIsRecording(true);
      };

      recognition.onend = () => {
        setIsRecording(false);
      };

      recognition.onresult = (event: any) => {
        const transcript = event.results[0][0].transcript;
        setInputText(transcript);
        handleSendMessage(transcript);
      };

      recognition.onerror = (err: any) => {
        console.error('Speech Recognition Error:', err);
        setIsRecording(false);
      };

      recognitionRef.current = recognition;
    }
  }, [language]);

  // Handle Speech Recognition Language setting updates
  useEffect(() => {
    if (recognitionRef.current) {
      recognitionRef.current.lang = language === 'hi' ? 'hi-IN' : 'en-US';
    }
  }, [language]);

  // Create voice session on start
  const startNewSession = async (cId: number) => {
    try {
      const res = await fetch(`${API_URL}/voice/session`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          customer_id: cId,
          simplify: isSimplify,
          language: language
        })
      });

      if (!res.ok) throw new Error('Session initiation failed');
      const data = await res.json();
      setSessionId(data.session_id);
      setMessages([
        { id: Math.random().toString(), sender: 'bot', text: data.message || 'Assistant initialized.' }
      ]);
      speakText(data.message || 'Assistant initialized.');
    } catch (err: any) {
      console.error(err);
      setMessages([
        { id: '1', sender: 'bot', text: 'Error starting banking session. Please make sure the backend is active.' }
      ]);
    }
  };

  useEffect(() => {
    const initProfileAndSession = async () => {
      if (!token) return;
      try {
        const res = await fetch(`${API_URL}/auth/me`, {
          headers: {
            'Authorization': `Bearer ${token}`
          }
        });
        if (!res.ok) throw new Error('Failed to fetch profile');
        const data = await res.json();
        setCustomerId(data.id);
        await startNewSession(data.id);
      } catch (err) {
        console.error('Failed to init voice banking profile:', err);
        setMessages([
          { id: '1', sender: 'bot', text: 'Failed to authenticate user profile. Please log in again.' }
        ]);
      }
    };

    initProfileAndSession();

    return () => {
      // Cancel speech synthesis on unmount
      if (window.speechSynthesis) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  // Handle auto-scroll on new messages
  useEffect(() => {
    if (messagesContainerRef.current) {
      messagesContainerRef.current.scrollTo({
        top: messagesContainerRef.current.scrollHeight,
        behavior: 'smooth'
      });
    }
  }, [messages]);

  // Voice output (TTS)
  const speakText = (text: string) => {
    if (isMuted || !window.speechSynthesis) return;

    // Stop current audio
    window.speechSynthesis.cancel();

    // Remove speech markup formatting
    const cleanedText = text.replace(/[*_#`~[\]]/g, '');

    const utterance = new SpeechSynthesisUtterance(cleanedText);
    utterance.lang = language === 'hi' ? 'hi-IN' : 'en-US';

    // Try to find a fitting voice based on language
    const voices = window.speechSynthesis.getVoices();
    const targetVoice = voices.find(voice => 
      language === 'hi' ? voice.lang.includes('hi') : voice.lang.includes('en')
    );
    if (targetVoice) utterance.voice = targetVoice;

    currentUtteranceRef.current = utterance;
    window.speechSynthesis.speak(utterance);
  };

  // Toggle speech recording (STT)
  const toggleRecording = () => {
    if (!SpeechRecognition) {
      alert('Speech Recognition API not supported in this browser. Please use Chrome/Edge.');
      return;
    }

    if (isRecording) {
      recognitionRef.current?.stop();
    } else {
      setInputText('');
      recognitionRef.current?.start();
    }
  };

  // Send message to assistant
  const handleSendMessage = async (textToSend: string) => {
    const text = textToSend.trim();
    if (!text || !sessionId || !customerId) return;

    setInputText('');

    // Append user message
    const userMsgId = Math.random().toString();
    setMessages(prev => [...prev, { id: userMsgId, sender: 'user', text }]);

    // Append a streaming bot message placeholder
    const botMsgId = Math.random().toString();
    setMessages(prev => [...prev, { id: botMsgId, sender: 'bot', text: '', isStreaming: true }]);

    try {
      const response = await fetch(`${API_URL}/voice/message`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          session_id: sessionId,
          customer_id: customerId,
          message: text,
          simplify: isSimplify
        })
      });

      if (!response.ok) throw new Error('Streaming failed');

      const reader = response.body?.getReader();
      const decoder = new TextDecoder();
      let accumulatedText = '';

      if (!reader) throw new Error('Failed to parse read stream');

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        const rawChunk = decoder.decode(value);
        // Process Server-Sent Events line formatting
        const lines = rawChunk.split('\n');
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const dataStr = line.replace('data: ', '').trim();
            if (!dataStr) continue;

            try {
              const parsed = JSON.parse(dataStr);
              
              if ((parsed.type === 'chunk' || parsed.type === 'text') && parsed.content) {
                accumulatedText += parsed.content;
                setMessages(prev => prev.map(m => m.id === botMsgId ? { ...m, text: accumulatedText } : m));
              } else if (parsed.type === 'action_required' && parsed.action) {
                setPendingAction(parsed.action);
              } else if (parsed.type === 'complete' || parsed.type === 'done') {
                // Finalize streaming
                setMessages(prev => prev.map(m => m.id === botMsgId ? { ...m, isStreaming: false } : m));
                speakText(accumulatedText);
              } else if (parsed.type === 'error') {
                setMessages(prev => prev.map(m => m.id === botMsgId ? { ...m, text: 'Sorry, I encountered an issue. Let me reset.', isStreaming: false } : m));
              }
            } catch (err) {
              // Ignore partial chunk parse failures
            }
          }
        }
      }
    } catch (err: any) {
      console.error(err);
      setMessages(prev => prev.map(m => m.id === botMsgId ? { ...m, text: 'Connection lost. Please make sure the backend is active.', isStreaming: false } : m));
    }
  };

  // Confirm or cancel transaction
  const handleConfirmAction = async (confirmed: boolean) => {
    if (!pendingAction || !sessionId) return;

    const actionId = pendingAction.action_id;
    setPendingAction(null);

    // Append confirm feedback placeholder
    const feedbackId = Math.random().toString();
    setMessages(prev => [...prev, { id: feedbackId, sender: 'bot', text: 'Processing your request...', isStreaming: true }]);

    try {
      const res = await fetch(`${API_URL}/voice/confirm-action`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          session_id: sessionId,
          customer_id: customerId,
          action_id: actionId,
          confirmed: confirmed
        })
      });

      if (!res.ok) throw new Error('Action confirmation error');
      const data = await res.json();
      
      setMessages(prev => prev.map(m => m.id === feedbackId ? { ...m, text: data.message || 'Action executed successfully.', isStreaming: false } : m));
      speakText(data.message || 'Action completed.');
    } catch (err: any) {
      setMessages(prev => prev.map(m => m.id === feedbackId ? { ...m, text: `Failed to confirm action: ${err.message}`, isStreaming: false } : m));
    }
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      handleSendMessage(inputText);
    }
  };

  return (
    <div className="max-w-4xl mx-auto flex flex-col h-full animate-in fade-in duration-500 relative z-10">
      
      {/* Settings Row */}
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6 bg-white/5 border border-white/10 rounded-2xl p-4">
        <div className="flex items-center gap-2">
          <Languages className="w-4 h-4 text-blue-400" />
          <select 
            value={language} 
            onChange={(e) => setLanguage(e.target.value)}
            className="bg-black/30 border border-white/5 rounded-xl px-3 py-1.5 text-xs text-gray-300 focus:outline-none focus:border-blue-500 font-semibold"
          >
            <option value="en">English (default)</option>
            <option value="hi">हिन्दी (Hindi)</option>
          </select>
        </div>

        <div className="flex items-center gap-6">
          <label className="flex items-center gap-2 cursor-pointer">
            <input 
              type="checkbox" 
              checked={isSimplify}
              onChange={(e) => setIsSimplify(e.target.checked)}
              className="accent-blue-500 rounded border-white/10"
            />
            <span className="text-xs text-gray-300 font-semibold flex items-center gap-1.5">
              Simplified Accessibility Mode
              <span title="Uses simpler words and structures for high ease of understanding">
                <HelpCircle className="w-3.5 h-3.5 text-gray-500 hover:text-gray-300" />
              </span>
            </span>
          </label>

          <button 
            onClick={() => setIsMuted(!isMuted)}
            className={`p-2 rounded-xl transition-all duration-300 ${isMuted ? 'text-red-400 bg-red-500/10 border border-red-500/20' : 'text-emerald-400 bg-emerald-500/10 border border-emerald-500/20'}`}
          >
            {isMuted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
          </button>

          <button 
            onClick={() => customerId && startNewSession(customerId)}
            className="p-2 rounded-xl text-gray-400 hover:text-white border border-white/10 hover:bg-white/5 transition-all duration-300"
            title="Reset Chat Session"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Main Chat Interface */}
      <div className="flex-1 bg-white/5 border border-white/10 rounded-3xl p-6 flex flex-col min-h-0 relative shadow-[0_8px_32px_rgba(0,0,0,0.36)] overflow-hidden">
        
        {/* Messages Body */}
        <div ref={messagesContainerRef} className="flex-1 overflow-y-auto space-y-4 mb-6 pr-2">
          {messages.map((msg) => (
            <div 
              key={msg.id} 
              className={`flex ${msg.sender === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div 
                className={`max-w-[75%] rounded-2xl px-5 py-3.5 text-sm font-medium leading-relaxed ${msg.sender === 'user' ? 'bg-gradient-to-r from-blue-600 to-indigo-600 text-white rounded-br-none shadow-[0_4px_12px_rgba(37,99,235,0.25)]' : 'bg-white/5 border border-white/5 text-gray-200 rounded-bl-none'}`}
              >
                {msg.text || (
                  <span className="flex items-center gap-1">
                    <span className="h-1.5 w-1.5 bg-gray-400 rounded-full animate-bounce"></span>
                    <span className="h-1.5 w-1.5 bg-gray-400 rounded-full animate-bounce [animation-delay:0.2s]"></span>
                    <span className="h-1.5 w-1.5 bg-gray-400 rounded-full animate-bounce [animation-delay:0.4s]"></span>
                  </span>
                )}
              </div>
            </div>
          ))}

          {/* Pending Confirmations Modal / Block */}
          {pendingAction && (
            <div className="p-5 rounded-2xl bg-gradient-to-br from-amber-500/10 to-orange-500/5 border border-amber-500/30 space-y-4 animate-in slide-in-from-bottom-2 duration-300">
              <div className="flex items-start gap-3">
                <div className="p-2 rounded-xl bg-amber-500/10 text-amber-400"><Info className="w-5 h-5" /></div>
                <div>
                  <h4 className="font-bold text-gray-200">Confirmation Required</h4>
                  <p className="text-xs text-gray-400 mt-1">Please confirm the details of the financial request before execution.</p>
                </div>
              </div>

              <div className="bg-black/30 border border-white/5 rounded-xl p-4 text-xs font-mono space-y-2">
                <div>Type: <span className="font-bold uppercase text-amber-400">{pendingAction.action_type.replace('_', ' ')}</span></div>
                <div>Amount: <span className="font-bold text-white">₹{(pendingAction.amount || 0).toLocaleString()}</span></div>
                {pendingAction.tenure_months && <div>Tenure: <span className="font-bold text-white">{pendingAction.tenure_months} months</span></div>}
                {pendingAction.to_account && <div>Recipient Account: <span className="font-bold text-white">{pendingAction.to_account}</span></div>}
                {pendingAction.narration && <div>Narration: <span className="font-bold text-white">"{pendingAction.narration}"</span></div>}
              </div>

              <div className="flex items-center gap-3">
                <button
                  onClick={() => handleConfirmAction(false)}
                  className="flex-1 py-2.5 rounded-xl border border-red-500/20 bg-red-500/10 hover:bg-red-500/20 text-red-400 font-bold text-xs transition-colors duration-300 flex items-center justify-center gap-1.5"
                >
                  <XCircle className="w-4 h-4" /> Reject Request
                </button>
                <button
                  onClick={() => handleConfirmAction(true)}
                  className="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:shadow-[0_0_15px_rgba(16,185,129,0.3)] text-white font-bold text-xs transition-all duration-300 flex items-center justify-center gap-1.5"
                >
                  <CheckCircle className="w-4 h-4" /> Confirm & Execute
                </button>
              </div>
            </div>
          )}


        </div>

        {/* Floating audio wave if recording */}
        {isRecording && (
          <div className="flex items-center justify-center gap-1.5 py-2 mb-4 animate-pulse">
            <span className="h-6 w-1 bg-blue-500 rounded-full animate-bounce [animation-duration:0.6s]"></span>
            <span className="h-10 w-1 bg-indigo-500 rounded-full animate-bounce [animation-duration:0.8s] [animation-delay:0.1s]"></span>
            <span className="h-8 w-1 bg-purple-500 rounded-full animate-bounce [animation-duration:0.7s] [animation-delay:0.2s]"></span>
            <span className="h-12 w-1 bg-pink-500 rounded-full animate-bounce [animation-duration:0.9s] [animation-delay:0.3s]"></span>
            <span className="h-7 w-1 bg-indigo-500 rounded-full animate-bounce [animation-duration:0.5s] [animation-delay:0.4s]"></span>
            <span className="text-xs text-gray-400 font-bold ml-2">Listening out loud...</span>
          </div>
        )}

        {/* Input Bar */}
        <div className="flex items-center gap-3 bg-black/40 border border-white/10 rounded-2xl p-2 focus-within:border-blue-500/50 transition-colors">
          <button 
            type="button"
            onClick={toggleRecording}
            className={`p-3.5 rounded-xl transition-all duration-300 ${isRecording ? 'bg-red-500 text-white animate-pulse' : 'bg-white/5 text-gray-400 hover:text-white hover:bg-white/10'}`}
            title="Speech Recognition"
          >
            {isRecording ? <MicOff className="w-5 h-5" /> : <Mic className="w-5 h-5" />}
          </button>
          
          <input 
            type="text" 
            placeholder={isRecording ? 'Transcribing speech...' : 'Type your transaction request...'} 
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onKeyDown={handleKeyPress}
            disabled={isRecording}
            className="flex-1 bg-transparent border-0 px-2 py-3 text-sm text-white placeholder-gray-500 focus:outline-none"
          />
          
          <button 
            type="button"
            onClick={() => handleSendMessage(inputText)}
            disabled={!inputText.trim()}
            className="p-3.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 text-white transition-all duration-300 disabled:opacity-40 disabled:cursor-not-allowed hover:shadow-[0_0_12px_rgba(37,99,235,0.4)]"
          >
            <Send className="w-5 h-5" />
          </button>
        </div>
      </div>
    </div>
  );
};

export default VoiceBanking;
