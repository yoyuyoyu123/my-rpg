import React, { useMemo, useState } from 'react';
import type { MapNode, PendingLoot, QuestEntry } from '../types/game';

interface Props {
  location: string;
  mapNodes: MapNode[];
  quests: QuestEntry[];
  lootPending?: PendingLoot | null;
  busy: boolean;
  onTravel: (nodeName: string) => void;
  onExploreCurrent: (location: string) => void;
  onAdvanceQuest: (quest: QuestEntry) => void;
  onClaimLoot?: () => void;
}

const DANGER_COLOR: Record<string, string> = {
  '安全': '#5cc88b',
  '警戒': '#e2b866',
  '危险': '#e27878',
};

export const MapPanel: React.FC<Props> = ({
  location,
  mapNodes,
  quests,
  lootPending,
  busy,
  onTravel,
  onExploreCurrent,
  onAdvanceQuest,
  onClaimLoot,
}) => {
  const nodes = useMemo<MapNode[]>(() => {
    if (mapNodes && mapNodes.length > 0) return mapNodes;
    return [
      {
        id: 'cur',
        name: location || '当前区域',
        desc: '你目前身处此地。探索四周或向人打听可解锁相邻区域。',
        danger: '警戒',
        visited: true,
        connected_to: [],
      },
    ];
  }, [mapNodes, location]);

  const [selectedName, setSelectedName] = useState<string>('');
  const selectedNode = useMemo(
    () => nodes.find((n) => n.name === selectedName) || nodes.find((n) => n.name === location) || nodes[0],
    [nodes, selectedName, location],
  );

  // Deterministic radial/ring SVG layout so nodes never overlap
  const layout = useMemo(() => {
    const cx = 140;
    const cy = 96;
    const pos = new Map<string, { x: number; y: number }>();
    nodes.forEach((n, idx) => {
      if (idx === 0) {
        pos.set(n.name, { x: cx, y: cy });
      } else {
        const ring = idx <= 6 ? 1 : 2;
        const r = ring === 1 ? 66 : 94;
        const countInRing = ring === 1 ? Math.min(nodes.length - 1, 6) : Math.max(nodes.length - 7, 1);
        const slot = ring === 1 ? idx - 1 : idx - 7;
        const angle = (slot / countInRing) * Math.PI * 2 - Math.PI / 2;
        pos.set(n.name, {
          x: Math.round(cx + Math.cos(angle) * r * 1.25),
          y: Math.round(cy + Math.sin(angle) * r * 0.85),
        });
      }
    });
    return pos;
  }, [nodes]);

  const edges = useMemo(() => {
    const seen = new Set<string>();
    const list: Array<{ a: string; b: string }> = [];
    for (const n of nodes) {
      for (const target of n.connected_to || []) {
        if (!layout.has(target)) continue;
        const key = [n.name, target].sort().join('||');
        if (!seen.has(key)) {
          seen.add(key);
          list.push({ a: n.name, b: target });
        }
      }
    }
    return list;
  }, [nodes, layout]);

  const activeQuests = quests.filter((q) => q.status === 'active');
  const doneQuests = quests.filter((q) => q.status !== 'active');

  return (
    <>
      {lootPending && (
        <div className="hud-box" style={{ borderColor: 'var(--g)', background: 'rgba(226,184,102,0.12)' }}>
          <h4 style={{ margin: '0 0 4px 0', color: 'var(--g)' }}>🎁 战后战利品：{lootPending.encounter_name}</h4>
          <div style={{ fontSize: 11, color: 'var(--t)', marginBottom: 6 }}>
            +{lootPending.currency_amount} {lootPending.currency_key} · +{lootPending.xp_gain} XP
            {(lootPending.items || []).length > 0 && ` · ${(lootPending.items || []).map((i) => i.name).join('、')}`}
          </div>
          {onClaimLoot && (
            <button type="button" className="btn primary" style={{ width: '100%' }} onClick={onClaimLoot}>
              🎒 一键收入囊中（0额度）
            </button>
          )}
        </div>
      )}
      <div className="hud-box">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
          <h4 style={{ margin: 0 }}>▸ 🗺️ 区域探索图 ({nodes.length})</h4>
          <button
            type="button"
            className="edit-btn"
            disabled={busy}
            onClick={() => onExploreCurrent(location)}
          >
            🧭 侦查周边
          </button>
        </div>

        <svg
          viewBox="0 0 280 192"
          style={{
            width: '100%',
            height: 185,
            background: 'rgba(0,0,0,0.22)',
            border: '1px solid var(--border)',
            borderRadius: 8,
            display: 'block',
            marginBottom: 8,
          }}
        >
          {edges.map((e) => {
            const p1 = layout.get(e.a);
            const p2 = layout.get(e.b);
            if (!p1 || !p2) return null;
            return (
              <line
                key={`${e.a}-${e.b}`}
                x1={p1.x}
                y1={p1.y}
                x2={p2.x}
                y2={p2.y}
                stroke="rgba(200,175,130,0.35)"
                strokeWidth={1.5}
                strokeDasharray="3 3"
              />
            );
          })}

          {nodes.map((n) => {
            const p = layout.get(n.name);
            if (!p) return null;
            const isCur = n.name === location;
            const isSel = selectedNode?.name === n.name;
            const col = DANGER_COLOR[n.danger] || '#e2b866';
            const shortName = n.name.length > 7 ? `${n.name.slice(0, 7)}…` : n.name;
            const isSupply = /集市|补给|安全|营地|客栈|商店|黑市/.test(`${n.name}${n.desc}`);
            const hasQuest = activeQuests.some((q) => (q.next_step || '').includes(n.name) || (q.title || '').includes(n.name));
            return (
              <g
                key={n.id || n.name}
                style={{ cursor: 'pointer' }}
                onClick={() => setSelectedName(n.name)}
              >
                {isCur && (
                  <circle cx={p.x} cy={p.y} r={14} fill="none" stroke="var(--g)" strokeWidth={1.5} opacity={0.75} />
                )}
                <circle
                  cx={p.x}
                  cy={p.y}
                  r={isSel ? 9 : 7}
                  fill={isCur ? 'var(--g)' : n.visited ? col : 'var(--bg)'}
                  stroke={isSel ? '#fff' : col}
                  strokeWidth={2}
                />
                {(hasQuest || isSupply) && (
                  <text x={p.x + 11} y={p.y - 6} fontSize={10} fill="var(--g)">
                    {hasQuest ? '◇' : '🏪'}
                  </text>
                )}
                <text
                  x={p.x}
                  y={p.y + 20}
                  textAnchor="middle"
                  fontSize={10}
                  fill={isCur ? 'var(--g)' : 'var(--t)'}
                  fontWeight={isCur ? 700 : 400}
                >
                  {isCur ? `📍${shortName}` : shortName}
                </text>
              </g>
            );
          })}
        </svg>

        {selectedNode && (
          <div className="item-row" style={{ marginBottom: 0 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong>{selectedNode.name}</strong>
              <span style={{ fontSize: 11, color: DANGER_COLOR[selectedNode.danger] || 'var(--g)' }}>
                {selectedNode.danger} · {selectedNode.visited ? '已踏足' : '未探索'}
              </span>
            </div>
            {selectedNode.desc && (
              <div style={{ color: 'var(--dm)', fontSize: 11, marginTop: 3 }}>{selectedNode.desc}</div>
            )}
            <div className="item-actions">
              {selectedNode.name !== location ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onTravel(selectedNode.name)}
                >
                  🚶 前往此地
                </button>
              ) : (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onExploreCurrent(selectedNode.name)}
                >
                  🔍 深度搜查此地
                </button>
              )}
            </div>
          </div>
        )}

        {nodes.length > 1 && (
          <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 4 }}>
            <div style={{ fontSize: 11, color: 'var(--dm)' }}>快速前往已知区域：</div>
            {nodes.map((n) => {
              const isCur = n.name === location;
              const col = DANGER_COLOR[n.danger] || '#e2b866';
              return (
                <div
                  key={n.id || n.name}
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 6,
                    padding: '4px 7px',
                    borderRadius: 6,
                    border: `1px solid ${isCur ? 'var(--g)' : 'var(--border)'}`,
                    background: isCur ? 'rgba(226,184,102,0.08)' : 'transparent',
                    fontSize: 11,
                  }}
                >
                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    <span style={{ color: col, marginRight: 4 }}>●</span>
                    <strong>{isCur ? `📍${n.name}` : n.name}</strong>
                    <span style={{ color: 'var(--dm)', marginLeft: 4 }}>({n.danger})</span>
                  </span>
                  {!isCur && (
                    <button type="button" className="edit-btn" disabled={busy} onClick={() => onTravel(n.name)}>
                      前往
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="hud-box">
        <h4>▸ ◇ 任务日志 ({activeQuests.length} 进行中)</h4>
        {activeQuests.length === 0 ? (
          <div style={{ fontSize: 12, color: 'var(--dm)' }}>— 暂无明确任务，探索或交谈可触发新线索 —</div>
        ) : (
          activeQuests.map((q) => (
            <div key={q.id || q.title} className="item-row">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <strong>{q.title}</strong>
                <span className="pill" style={{ padding: '1px 6px', fontSize: 10 }}>{q.kind || '主线'}</span>
              </div>
              {q.next_step && (
                <div style={{ color: 'var(--g)', fontSize: 11, marginTop: 3 }}>下一步：{q.next_step}</div>
              )}
              {(q.stages || []).length > 0 && (
                <div style={{ fontSize: 10, color: 'var(--dm)', marginTop: 3 }}>
                  已达成：{q.stages!.join(' → ')}
                </div>
              )}
              <div className="item-actions">
                <button type="button" disabled={busy} onClick={() => onAdvanceQuest(q)}>
                  🎯 推进此任务
                </button>
              </div>
            </div>
          ))
        )}
        {doneQuests.length > 0 && (
          <details style={{ marginTop: 6 }}>
            <summary style={{ fontSize: 11, color: 'var(--dm)', cursor: 'pointer' }}>
              已完成任务 ({doneQuests.length})
            </summary>
            {doneQuests.map((q) => (
              <div key={q.id || q.title} style={{ fontSize: 11, color: 'var(--dm)', textDecoration: 'line-through', marginTop: 4 }}>
                ✓ {q.title}
              </div>
            ))}
          </details>
        )}
      </div>
    </>
  );
};
