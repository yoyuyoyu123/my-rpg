import React from 'react';

interface Props {
  value: string;
  mode: 'action' | 'intent';
  busy: boolean;
  onChange: (val: string) => void;
  onToggleMode: () => void;
  onSend: () => void;
}

export const ActionBar: React.FC<Props> = ({ value, mode, busy, onChange, onToggleMode, onSend }) => {
  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (!busy && value.trim()) onSend();
    }
  };

  return (
    <div className="action-bar">
      <div className="action-inner">
        <button
          type="button"
          className={`mode-btn ${mode === 'intent' ? 'intent' : ''}`}
          onClick={onToggleMode}
          title="切换：照实行动（受世界与背包约束） / 导演意念（微调走向或埋入奇遇）"
        >
          {mode === 'intent' ? '🔮 意念' : '⌨️ 行动'}
        </button>
        <textarea
          className="action-input"
          rows={1}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={
            mode === 'intent'
              ? '导演意念：微调剧情走向、埋入奇遇或纠偏（发送后自动切回行动）'
              : '你想做什么？（Enter 发送，Shift+Enter 换行）'
          }
        />
        <button type="button" className="btn primary" disabled={busy || !value.trim()} onClick={onSend}>
          {busy ? '推演中…' : '发送'}
        </button>
      </div>
    </div>
  );
};
