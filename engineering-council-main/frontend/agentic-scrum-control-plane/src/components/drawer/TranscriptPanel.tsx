import React, { useState } from 'react';
import { TranscriptMessage } from '../../types';
import { Search } from 'lucide-react';

interface TranscriptPanelProps {
  transcript: TranscriptMessage[];
}

export const TranscriptPanel: React.FC<TranscriptPanelProps> = ({ transcript }) => {
  const [query, setQuery] = useState('');

  const filtered = transcript.filter(
    (m) =>
      m.content.toLowerCase().includes(query.toLowerCase()) ||
      m.speakerName.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div className="w-full h-full min-h-0 flex flex-col py-1">
      <div className="flex flex-wrap gap-2 items-center justify-between pb-3 border-b border-[#E7E6DF]">
        <div className="flex items-center gap-3">
          <span className="text-xs font-semibold text-[#161616]">
            Meeting transcript
          </span>
          <span className="text-xs text-[#8E8E8E]">·</span>
          <span className="text-xs text-[#5B5B5B] font-mono">
            {transcript.length} logged entries
          </span>
        </div>

        {/* Search */}
        <div className="flex items-center gap-2 px-2.5 py-1 rounded-lg bg-[#F4F3EE] border border-[#E7E6DF] w-56">
          <Search className="w-3 h-3 text-[#8E8E8E]" />
          <input
            type="text"
            placeholder="Search transcript..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full bg-transparent border-0 text-xs focus:outline-none text-[#161616]"
          />
        </div>
      </div>

      <div className="min-h-0 flex-1 space-y-2.5 my-2 overflow-y-auto pr-2">
        {filtered.length === 0 && <p className="py-4 text-sm text-[#5B5B5B]">No matching messages.</p>}
        {filtered.map((msg) => (
          <div
            key={msg.meetId + "/" + msg.id}
            className="p-3 rounded-lg bg-white border border-[#E7E6DF] text-sm [overflow-wrap:anywhere]"
          >
            <div className="flex flex-wrap items-center justify-between mb-1">
              <div className="flex items-center gap-2">
                <span
                  className="w-2 h-2 rounded-full"
                  style={{ backgroundColor: msg.avatarColor }}
                />
                <span className="font-semibold text-[#161616]">{msg.speakerName}</span>
                <span className="text-xs text-[#61615D]">{msg.speakerRole}</span>
              </div>
              <span className="text-xs font-mono text-[#61615D]">{msg.timestamp}</span>
            </div>
            <p className="whitespace-pre-wrap text-[#242421] leading-6">{msg.content}</p>
          </div>
        ))}
      </div>

    </div>
  );
};
