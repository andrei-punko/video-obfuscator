---
marp: true
paginate: true
size: 16:9
lang: ru
title: "video-obfuscator — локальная анонимизация видео интервью"
description: "Презентация по репозиторию video-obfuscator: визуальный обзор, как скрыть лица и персональные данные, сохранив код и текст"
footer: "video-obfuscator · Andrei Punko"
---

<style>
:root {
  --bg: #0b1220;
  --panel: #111c2e;
  --panel-2: #0f172a;
  --line: rgba(148, 163, 184, 0.2);
  --line-2: rgba(148, 163, 184, 0.32);
  --ink: #f8fafc;
  --text: #e2e8f0;
  --muted: #94a3b8;
  --dim: #64748b;
  --teal: #2dd4bf;
  --teal-l: #5eead4;
  --teal-d: #0f766e;
  --amber: #fbbf24;
  --orange: #f97316;
  --coral: #fb7185;
  --rose: #f43f5e;
  --code: "Cascadia Mono", "Consolas", "SFMono-Regular", monospace;
  --sans: "Segoe UI", "Aptos", "Noto Sans", Arial, sans-serif;
}

section {
  font-family: var(--sans);
  background:
    radial-gradient(900px 480px at 90% -12%, rgba(20, 184, 166, 0.15), transparent 60%),
    radial-gradient(700px 420px at -4% 112%, rgba(249, 115, 22, 0.1), transparent 60%),
    var(--bg);
  color: var(--ink);
  padding: 42px 64px 56px;
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  overflow: hidden;
  letter-spacing: 0.05px;
}

section::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 5px;
  background: linear-gradient(90deg, #14b8a6 0%, #2dd4bf 50%, #f97316 100%);
}

section > * {
  flex-shrink: 0;
}

footer {
  position: absolute;
  left: 64px;
  bottom: 20px;
  font-size: 12px;
  letter-spacing: 0.25px;
  color: #64748b;
}

section::after {
  color: #64748b;
  font-size: 12px;
}

section h1 {
  margin: 0;
  padding: 0;
  border: 0;
  font-size: 44px;
  line-height: 1.08;
  font-weight: 700;
  letter-spacing: -0.7px;
  color: var(--ink);
}

h1 .hl {
  color: var(--teal-l);
}

.kicker {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
  font-size: 12.5px;
  font-weight: 800;
  letter-spacing: 1.9px;
  text-transform: uppercase;
  color: var(--teal-l);
}

.kicker::before {
  content: "";
  width: 26px;
  height: 3px;
  border-radius: 2px;
  background: var(--orange);
}

.stage {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 0;
  padding-top: 14px;
}

.pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  border-radius: 999px;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.2;
  white-space: nowrap;
}

.pill.teal { color: #99f6e4; background: rgba(45, 212, 191, 0.1); border: 1px solid rgba(94, 234, 212, 0.3); }
.pill.mint { color: #a7f3d0; background: rgba(52, 211, 153, 0.1); border: 1px solid rgba(110, 231, 183, 0.28); }
.pill.coral { color: #fecdd3; background: rgba(251, 113, 133, 0.1); border: 1px solid rgba(251, 113, 133, 0.32); }
.pill.amber { color: #fde68a; background: rgba(251, 191, 36, 0.1); border: 1px solid rgba(251, 191, 36, 0.3); }
.pill.muted { color: var(--muted); background: rgba(148, 163, 184, 0.08); border: 1px solid rgba(148, 163, 184, 0.2); }

.mono { font-family: var(--code); }

/* ============ 1 · COVER ============ */

section.cover {
  padding: 34px 64px 30px;
  justify-content: center;
}

.cover-grid {
  display: grid;
  grid-template-columns: 1fr 410px;
  gap: 46px;
  align-items: center;
}

.eyebrow {
  margin-bottom: 12px;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 2.2px;
  text-transform: uppercase;
  color: var(--teal-l);
}

section.cover h1 {
  margin: 0 0 14px;
  font-size: 78px;
  line-height: 1.02;
  letter-spacing: -2.5px;
  color: #ffffff;
}

section.cover h1 span {
  color: var(--teal-l);
}

.tagline {
  max-width: 650px;
  margin: 0 0 22px;
  font-size: 22px;
  line-height: 1.4;
  color: #cbd5e1;
}

.tagline b {
  color: #ffffff;
  font-weight: 600;
}

.cover-author {
  margin: 0 0 16px;
  font-size: 30px;
  line-height: 1.1;
  font-weight: 700;
  letter-spacing: -0.4px;
  color: #ffffff;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chips span {
  padding: 4px 12px;
  font-size: 12.5px;
  color: #dbeafe;
  background: rgba(15, 23, 42, 0.5);
  border: 1px solid rgba(148, 163, 184, 0.35);
  border-radius: 999px;
}

.cover-compare {
  display: flex;
  flex-direction: column;
  gap: 11px;
}

.compare-panel {
  position: relative;
  overflow: hidden;
  background: #1b1f27;
  border: 1px solid rgba(148, 163, 184, 0.3);
  border-radius: 18px;
  box-shadow: 0 18px 44px rgba(0, 0, 0, 0.36);
}

.compare-panel img {
  display: block;
  width: 100%;
  height: auto;
  margin: 0;
}

.compare-label {
  position: absolute;
  top: 10px;
  left: 10px;
  padding: 4px 10px;
  font-size: 11px;
  line-height: 1;
  font-weight: 800;
  letter-spacing: 1.3px;
  text-transform: uppercase;
  background: rgba(11, 18, 32, 0.86);
  border: 1px solid rgba(148, 163, 184, 0.35);
  border-radius: 999px;
}

.compare-label.before { color: var(--amber); border-color: rgba(251, 191, 36, 0.4); }
.compare-label.after { color: var(--teal-l); border-color: rgba(94, 234, 212, 0.4); }

.compare-note {
  margin-top: 1px;
  font-size: 12.8px;
  line-height: 1.38;
  color: var(--muted);
  text-align: center;
}

.compare-note b { color: var(--text); font-weight: 600; }

/* ============ 2 · FRAME / MARKERS ============ */

.frame-col {
  display: flex;
  flex-direction: column;
  gap: 10px;
  flex-shrink: 0;
}

.frame-wrap {
  position: relative;
  width: 710px;
  overflow: hidden;
  background: #1b1f27;
  border: 1px solid rgba(148, 163, 184, 0.28);
  border-radius: 18px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.42);
}

.frame-wrap img {
  display: block;
  width: 100%;
  height: auto;
  margin: 0;
}

.frame-caption {
  font-size: 12.5px;
  color: var(--dim);
  padding-left: 4px;
}

.marker {
  position: absolute;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  font-size: 18px;
  font-weight: 800;
  color: #0b1220;
  border-radius: 50%;
  box-shadow: 0 0 0 4px rgba(11, 18, 32, 0.62), 0 6px 18px rgba(0, 0, 0, 0.35);
  transform: translate(-50%, -50%);
}

.marker.coral { background: var(--coral); }
.marker.mint { background: var(--teal-l); }
.marker.m-url { left: 45.8%; top: 9.2%; }
.marker.m-name { left: 68.0%; top: 42.2%; }
.marker.m-face { left: 85.0%; top: 27.0%; }
.marker.m-code { left: 33.0%; top: 58.0%; }

.legend {
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 360px;
  margin-left: 40px;
}

.legend-group {
  padding: 20px 24px 21px;
  background: rgba(17, 28, 46, 0.72);
  border: 1px solid var(--line);
  border-radius: 20px;
}

.legend-group.coral { border-color: rgba(251, 113, 133, 0.28); }
.legend-group.mint { border-color: rgba(94, 234, 212, 0.28); }

.legend-title {
  margin-bottom: 14px;
  font-size: 12.5px;
  font-weight: 800;
  letter-spacing: 1.8px;
  text-transform: uppercase;
}

.legend-group.coral .legend-title { color: var(--coral); }
.legend-group.mint .legend-title { color: var(--teal-l); }

.legend-item {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 12px;
  font-size: 27px;
  line-height: 1.1;
  font-weight: 700;
  color: #ffffff;
}

.legend-item:last-child { margin-bottom: 0; }

.num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  font-size: 17px;
  font-weight: 800;
  color: #0b1220;
  border-radius: 50%;
}

.num.coral { background: var(--coral); }
.num.mint { background: var(--teal-l); }

/* ============ 3 · RULE ============ */

.rule-grid {
  display: grid;
  grid-template-columns: 1.03fr 0.97fr;
  gap: 22px;
  width: 100%;
}

.rule-card {
  display: flex;
  flex-direction: column;
  min-height: 440px;
  padding: 24px 28px 26px;
  border: 1px solid;
  border-radius: 24px;
}

.rule-card.hide {
  background: linear-gradient(155deg, rgba(251, 113, 133, 0.14), rgba(17, 28, 46, 0.72) 56%);
  border-color: rgba(251, 113, 133, 0.32);
}

.rule-card.keep {
  background: linear-gradient(155deg, rgba(94, 234, 212, 0.13), rgba(17, 28, 46, 0.72) 56%);
  border-color: rgba(94, 234, 212, 0.3);
}

.rule-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.rule-word {
  font-size: 34px;
  line-height: 1;
  font-weight: 800;
  letter-spacing: -0.4px;
}

.hide .rule-word { color: #fda4af; }
.keep .rule-word { color: var(--teal-l); }

.rule-mark {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 42px;
  font-size: 22px;
  font-weight: 800;
  border-radius: 13px;
}

.hide .rule-mark { color: #3b0716; background: var(--coral); }
.keep .rule-mark { color: #042f2e; background: var(--teal-l); }

.rule-items {
  display: flex;
  flex: 1;
  flex-direction: column;
  justify-content: center;
  gap: 10px;
}

.rule-item {
  display: flex;
  align-items: baseline;
  gap: 14px;
  padding: 10px 16px;
  background: rgba(11, 18, 32, 0.5);
  border: 1px solid rgba(148, 163, 184, 0.14);
  border-radius: 14px;
}

.rule-item b {
  font-size: 28px;
  line-height: 1.15;
  font-weight: 700;
  color: #ffffff;
}

.rule-item small {
  margin-left: auto;
  font-size: 14.5px;
  color: var(--muted);
  white-space: nowrap;
}

.keep .rule-item b { font-size: 30px; }

/* ============ 4 · PIPELINE ============ */

.pipe-wrap {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 100%;
  gap: 18px;
}

.pipe {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  width: 100%;
}

.node {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 250px;
  min-height: 205px;
  padding: 18px 16px;
  text-align: center;
  background: rgba(17, 28, 46, 0.86);
  border: 1px solid var(--line);
  border-radius: 22px;
  box-shadow: 0 18px 44px rgba(0, 0, 0, 0.22);
}

.node.plan {
  border-color: rgba(94, 234, 212, 0.55);
  background: linear-gradient(160deg, rgba(20, 184, 166, 0.2), rgba(17, 28, 46, 0.92));
  box-shadow: 0 0 0 2px rgba(45, 212, 191, 0.12), 0 18px 54px rgba(13, 148, 136, 0.24);
}

.node-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 52px;
  height: 52px;
  margin-bottom: 12px;
  font-size: 23px;
  font-weight: 800;
  color: #0b1220;
  border-radius: 15px;
}

.node-icon.n1 { background: var(--teal-l); }
.node-icon.n2 { font-family: var(--code); font-size: 20px; background: #f8fafc; }
.node-icon.n3 { background: var(--amber); }
.node-icon.n4 { background: var(--coral); }

.node-name {
  margin-bottom: 6px;
  font-family: var(--code);
  font-size: 23px;
  line-height: 1.1;
  font-weight: 700;
  color: #ffffff;
}

.node.plan .node-name {
  font-family: var(--sans);
  font-size: 24px;
  letter-spacing: -0.2px;
}

.node-sub {
  font-size: 14px;
  line-height: 1.3;
  color: var(--muted);
}

.arrow-h {
  width: 30px;
  font-size: 26px;
  font-weight: 700;
  color: #475569;
  text-align: center;
}

.loop-bar {
  padding: 11px 22px;
  font-size: 16.5px;
  font-weight: 600;
  color: #fde68a;
  background: rgba(251, 191, 36, 0.08);
  border: 1px dashed rgba(251, 191, 36, 0.4);
  border-radius: 14px;
}

.pipe-note {
  margin-top: -4px;
  font-size: 13.5px;
  color: var(--dim);
}

/* ============ 5 · PLAN HUB ============ */

.hub {
  display: grid;
  grid-template-columns: 286px 34px 380px 34px 286px;
  align-items: center;
  justify-content: center;
  column-gap: 8px;
  width: 100%;
}

.hub-col {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.hub-arrow {
  font-size: 28px;
  font-weight: 700;
  color: #475569;
  text-align: center;
}

.sat {
  padding: 17px 19px 18px;
  background: rgba(17, 28, 46, 0.8);
  border: 1px solid var(--line);
  border-radius: 18px;
}

.sat-k {
  margin-bottom: 5px;
  font-size: 11.5px;
  font-weight: 800;
  letter-spacing: 1.5px;
  text-transform: uppercase;
  color: var(--muted);
}

.sat-name {
  margin-bottom: 4px;
  font-family: var(--code);
  font-size: 18px;
  font-weight: 700;
  color: #ffffff;
}

.sat-desc {
  font-size: 14px;
  line-height: 1.32;
  color: var(--muted);
}

.plan-file {
  position: relative;
  padding: 26px 28px 24px;
  text-align: center;
  background: linear-gradient(160deg, rgba(20, 184, 166, 0.2), rgba(17, 28, 46, 0.95) 60%);
  border: 1px solid rgba(94, 234, 212, 0.55);
  border-radius: 24px;
  box-shadow: 0 0 0 2px rgba(45, 212, 191, 0.1), 0 24px 60px rgba(13, 148, 136, 0.22);
}

.braces {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 70px;
  height: 70px;
  margin-bottom: 10px;
  font-family: var(--code);
  font-size: 30px;
  font-weight: 700;
  color: #042f2e;
  background: var(--teal-l);
  border-radius: 20px;
}

.plan-title {
  margin-bottom: 2px;
  font-size: 30px;
  line-height: 1.1;
  font-weight: 700;
  color: #ffffff;
}

.plan-sub {
  margin-bottom: 14px;
  font-family: var(--code);
  font-size: 13.5px;
  color: var(--muted);
}

.plan-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.plan-key {
  padding: 7px 10px;
  font-family: var(--code);
  font-size: 15px;
  color: #ccfbf1;
  background: rgba(8, 51, 48, 0.55);
  border: 1px solid rgba(94, 234, 212, 0.2);
  border-radius: 10px;
}

.hub-say {
  padding: 18px 20px;
  font-size: 23px;
  line-height: 1.25;
  font-weight: 700;
  color: #fef3c7;
  background: rgba(251, 191, 36, 0.09);
  border: 1px solid rgba(251, 191, 36, 0.3);
  border-radius: 18px;
}

.hub-say span { color: var(--amber); }

/* ============ 6 · FACE TILES ============ */

.faces-grid {
  display: grid;
  grid-template-columns: 1.12fr 0.88fr;
  gap: 46px;
  align-items: center;
  width: 100%;
}

.tiles-frame {
  position: relative;
  overflow: hidden;
  background: #1b1f27;
  border: 1px solid rgba(148, 163, 184, 0.28);
  border-radius: 20px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.42);
}

.tiles-frame img {
  display: block;
  width: 100%;
  height: auto;
  margin: 0;
  filter: brightness(0.78) saturate(0.9);
}

.tile-grid {
  position: absolute;
  inset: 0;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  grid-template-rows: repeat(3, 1fr);
}

.tile-cell {
  border: 1px dashed rgba(94, 234, 212, 0.55);
}

.tile-cell.on {
  background: rgba(45, 212, 191, 0.12);
  border: 2px solid var(--teal-l);
  box-shadow: inset 0 0 0 1px rgba(8, 51, 48, 0.4);
}

.tiles-caption {
  margin-top: 10px;
  font-size: 13.5px;
  color: var(--dim);
  text-align: center;
}

.face-stats {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 20px;
}

.stat-line {
  display: flex;
  align-items: baseline;
  gap: 16px;
}

.stat-big {
  font-size: 72px;
  line-height: 1;
  font-weight: 800;
  letter-spacing: -2px;
  color: var(--teal-l);
}

.stat-big.amber { color: var(--amber); }

.stat-txt {
  font-size: 20px;
  line-height: 1.25;
  font-weight: 600;
  color: #cbd5e1;
}

.stat-hint {
  margin-top: -8px;
  font-size: 14px;
  color: var(--muted);
}

/* ============ 7 · STABILITY + SHAPES ============ */

.stab-grid {
  display: grid;
  grid-template-columns: 1.12fr 0.88fr;
  gap: 44px;
  align-items: center;
  width: 100%;
}

.metrics {
  display: flex;
  flex-direction: column;
}

.metric-row {
  display: grid;
  grid-template-columns: 158px 1fr;
  gap: 18px;
  align-items: center;
  padding: 15px 0;
  border-bottom: 1px solid rgba(148, 163, 184, 0.14);
}

.metric-row:first-child { padding-top: 0; }
.metric-row:last-child { padding-bottom: 0; border-bottom: 0; }

.metric-val {
  font-size: 51px;
  line-height: 1;
  font-weight: 800;
  letter-spacing: -1.5px;
  color: var(--teal-l);
}

.metric-desc b {
  display: block;
  margin-bottom: 3px;
  font-size: 21px;
  line-height: 1.2;
  font-weight: 600;
  color: #ffffff;
}

.metric-desc span {
  font-size: 14.5px;
  line-height: 1.3;
  color: var(--muted);
}

.shapes {
  display: flex;
  justify-content: center;
  gap: 16px;
}

.shape-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  width: 188px;
  padding: 20px 14px 16px;
  background: rgba(17, 28, 46, 0.82);
  border: 1px solid var(--line);
  border-radius: 21px;
}

.shape-face {
  margin-bottom: 8px;
  background-image: url("assets/pixel-face.png");
  background-size: cover;
  background-position: center;
  border: 3px solid rgba(45, 212, 191, 0.8);
  box-shadow: 0 0 0 4px rgba(45, 212, 191, 0.1);
}

.shape-face.capsule { width: 106px; height: 146px; border-radius: 53px; }
.shape-face.disc { width: 126px; height: 126px; border-radius: 50%; }

.shape-name {
  font-size: 18px;
  font-weight: 700;
  color: #ffffff;
}

.shape-sub {
  font-size: 12.5px;
  color: var(--muted);
}

/* ============ 8 · OCR CARDS ============ */

.ocr-stage {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 18px;
  width: 100%;
}

.ocr-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 15px;
  width: 100%;
}

.ocr-card {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  min-height: 322px;
  padding: 18px 18px 17px;
  background: rgba(17, 28, 46, 0.84);
  border: 1px solid var(--line);
  border-radius: 20px;
}

.ocr-kind {
  margin-bottom: 18px;
  font-size: 11.5px;
  font-weight: 800;
  letter-spacing: 1.5px;
  text-transform: uppercase;
  color: var(--coral);
}

.ocr-sample {
  display: flex;
  flex: 1;
  align-items: center;
  min-height: 82px;
  margin-bottom: 12px;
  padding: 10px 12px;
  font-family: var(--code);
  font-size: 18px;
  line-height: 1.35;
  color: #ffffff;
  background: rgba(11, 18, 32, 0.6);
  border: 1px solid rgba(148, 163, 184, 0.16);
  border-radius: 12px;
}

.ocr-arrow {
  margin-bottom: 8px;
  font-size: 18px;
  line-height: 1;
  color: var(--dim);
  text-align: center;
}

.ocr-bar {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 40px;
  font-size: 11.5px;
  font-weight: 800;
  letter-spacing: 1.5px;
  color: var(--teal-l);
  background: #2b2e36;
  border: 1px solid rgba(94, 234, 212, 0.3);
  border-radius: 10px;
}

.ocr-foot {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
}

/* ============ 9 · CODE + CHAT ============ */

.keep-grid {
  display: grid;
  grid-template-columns: 1.08fr 0.92fr;
  gap: 24px;
  align-items: stretch;
  width: 100%;
}

.win {
  position: relative;
  overflow: hidden;
  background: #171b23;
  border: 1px solid rgba(148, 163, 184, 0.24);
  border-radius: 20px;
  box-shadow: 0 22px 54px rgba(0, 0, 0, 0.35);
}

.win-bar {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 12px 16px;
  font-size: 13px;
  color: var(--muted);
  background: #1f2530;
  border-bottom: 1px solid rgba(148, 163, 184, 0.14);
}

.win-bar i {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.win-bar .r { background: #fb7185; }
.win-bar .y { background: #fbbf24; }
.win-bar .g { background: #34d399; }
.win-bar span { margin-left: 8px; font-family: var(--code); font-size: 12.5px; }

.code-body {
  padding: 16px 22px 20px;
  font-family: var(--code);
  font-size: 17.5px;
  line-height: 1.6;
  color: #d7dce6;
}

.code-line {
  min-height: 28px;
  white-space: pre;
}

.c-anno { color: #fbbf24; }
.c-kw { color: #c4b5fd; }
.c-type { color: #7dd3fc; }
.c-method { color: #fde68a; }
.c-cm { color: #94a3b8; }

.chat-win {
  display: flex;
  flex-direction: column;
  background: #171b23;
}

.chat-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  justify-content: center;
  gap: 14px;
  padding: 20px 20px 22px;
}

.chat-head { color: #e2e8f0; font-weight: 700; }

.chat-sender {
  display: flex;
  align-items: center;
  gap: 12px;
}

.chat-avatar {
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border-radius: 50%;
  background: linear-gradient(135deg, #b45309, #f59e0b);
}

.chat-namebar {
  width: 150px;
  height: 24px;
  background: #2b2e36;
  border: 1px solid rgba(94, 234, 212, 0.25);
  border-radius: 7px;
}

.chat-name-hint {
  margin-left: 4px;
  font-size: 12px;
  color: var(--dim);
}

.bubble {
  max-width: 88%;
  padding: 13px 16px;
  font-size: 19px;
  line-height: 1.35;
  color: #f1f5f9;
  background: #263244;
  border-radius: 16px 16px 16px 5px;
}

.bubble.me {
  align-self: flex-end;
  color: #d1fae5;
  background: #134e4a;
  border-radius: 16px 16px 5px 16px;
}

.chat-time {
  margin-top: 2px;
  font-size: 12px;
  color: var(--dim);
}

.keep-mark {
  position: absolute;
  top: 10px;
  right: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  font-size: 17px;
  font-weight: 800;
  color: #042f2e;
  background: var(--teal-l);
  border-radius: 50%;
  box-shadow: 0 0 0 4px rgba(11, 18, 32, 0.45);
}

/* ============ 10 · RENDER ============ */

.render-stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18px;
  width: 100%;
}

.render-flow {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  width: 100%;
}

.flow-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 300px;
  min-height: 220px;
  padding: 20px 18px;
  text-align: center;
  background: rgba(17, 28, 46, 0.84);
  border: 1px solid var(--line);
  border-radius: 22px;
}

.flow-card.ffmpeg {
  border-color: rgba(251, 191, 36, 0.35);
  background: linear-gradient(160deg, rgba(251, 191, 36, 0.1), rgba(17, 28, 46, 0.9));
}

.flow-icon {
  margin-bottom: 12px;
  font-size: 44px;
  line-height: 1;
}

.flow-title {
  margin-bottom: 6px;
  font-size: 25px;
  line-height: 1.15;
  font-weight: 700;
  color: #ffffff;
}

.flow-card.ffmpeg .flow-title {
  font-family: var(--code);
  color: #fde68a;
}

.flow-sub {
  font-size: 14px;
  line-height: 1.35;
  color: var(--muted);
}

.flow-arrow {
  font-size: 30px;
  font-weight: 700;
  color: #475569;
}

.render-tags {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
}

.enc-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
}

.enc-chip {
  padding: 8px 15px;
  font-size: 14.5px;
  color: #cbd5e1;
  background: rgba(15, 23, 42, 0.55);
  border: 1px solid rgba(148, 163, 184, 0.2);
  border-radius: 999px;
}

.enc-chip b { color: var(--teal-l); font-family: var(--code); font-size: 13.5px; font-weight: 700; }
.enc-chip.primary { border-color: rgba(94, 234, 212, 0.35); background: rgba(45, 212, 191, 0.08); }

/* ============ 11 · AUDIO ============ */

.audio-stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20px;
  width: 100%;
}

.audio-top {
  display: flex;
  justify-content: center;
  gap: 18px;
  width: 100%;
}

.audio-big {
  width: 430px;
  padding: 22px 28px 20px;
  text-align: center;
  background: rgba(17, 28, 46, 0.82);
  border: 1px solid var(--line);
  border-radius: 22px;
}

.audio-big.peak { border-color: rgba(251, 191, 36, 0.3); background: linear-gradient(160deg, rgba(251, 191, 36, 0.09), rgba(17, 28, 46, 0.86)); }

.audio-val {
  font-size: 62px;
  line-height: 1;
  font-weight: 800;
  letter-spacing: -2px;
  color: var(--teal-l);
}

.audio-big.peak .audio-val { color: var(--amber); }

.audio-lab {
  margin-top: 8px;
  font-size: 17px;
  color: #cbd5e1;
}

.meter-wrap {
  width: 100%;
  max-width: 920px;
  padding: 0 6px;
}

.meter-labels {
  display: flex;
  justify-content: space-between;
  margin-bottom: 7px;
  font-size: 13px;
  color: var(--dim);
}

.meter {
  position: relative;
  height: 16px;
  background: linear-gradient(90deg, #0f766e 0%, #14b8a6 38%, #fbbf24 72%, #fb7185 100%);
  border-radius: 999px;
}

.meter-pin {
  position: absolute;
  top: 50%;
  left: 58%;
  width: 26px;
  height: 26px;
  background: #ffffff;
  border: 5px solid #0b1220;
  border-radius: 50%;
  box-shadow: 0 0 0 3px rgba(255, 255, 255, 0.85);
  transform: translate(-50%, -50%);
}

/* ============ 12 · AUDIT ============ */

.audit-grid {
  display: grid;
  grid-template-columns: 1.04fr 0.96fr;
  gap: 44px;
  align-items: center;
  width: 100%;
}

.scan-frame {
  position: relative;
  overflow: hidden;
  background: #171b23;
  border: 1px solid rgba(251, 113, 133, 0.3);
  border-radius: 22px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.4);
}

.scan-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  font-family: var(--code);
  font-size: 12.5px;
  color: var(--muted);
  background: #1f2530;
  border-bottom: 1px solid rgba(148, 163, 184, 0.14);
}

.scan-dot {
  width: 9px;
  height: 9px;
  background: var(--coral);
  border-radius: 50%;
  box-shadow: 0 0 10px rgba(251, 113, 133, 0.7);
}

.scan-body {
  position: relative;
  overflow: hidden;
}

.scan-body img {
  display: block;
  width: 100%;
  height: auto;
  margin: 0;
  filter: brightness(0.8) saturate(0.9);
}

.scan-line {
  position: absolute;
  top: 44%;
  left: 0;
  right: 0;
  height: 2px;
  background: var(--teal-l);
  box-shadow: 0 0 14px rgba(94, 234, 212, 0.85);
}

.target-box {
  position: absolute;
  top: 17%;
  left: 31%;
  width: 40%;
  height: 61%;
  border: 3px solid var(--coral);
  border-radius: 12px;
  box-shadow: 0 0 0 4px rgba(251, 113, 133, 0.14), 0 0 24px rgba(251, 113, 133, 0.22);
}

.target-tag {
  position: absolute;
  top: -14px;
  left: 8px;
  padding: 3px 9px;
  font-size: 10.5px;
  font-weight: 800;
  letter-spacing: 1.2px;
  text-transform: uppercase;
  color: #3b0716;
  background: var(--coral);
  border-radius: 999px;
}

.audit-metrics {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 15px;
}

.audit-metric {
  display: grid;
  grid-template-columns: 160px 1fr;
  align-items: center;
  gap: 16px;
  width: 100%;
  padding: 13px 18px;
  background: rgba(17, 28, 46, 0.78);
  border: 1px solid var(--line);
  border-radius: 16px;
}

.audit-big {
  font-family: var(--code);
  font-size: 27px;
  line-height: 1.1;
  font-weight: 700;
  color: var(--teal-l);
}

.audit-big.coral { color: #fecdd3; }
.audit-metric span { font-size: 15.5px; line-height: 1.3; color: var(--muted); }

/* ============ 13 · REVIEW ============ */

.review-stage {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 20px;
  width: 100%;
}

.review-flow {
  display: flex;
  align-items: stretch;
  justify-content: center;
  gap: 10px;
  width: 100%;
}

.review-card {
  position: relative;
  width: 342px;
  min-height: 310px;
  padding: 24px 25px 22px;
  background: rgba(17, 28, 46, 0.84);
  border: 1px solid var(--line);
  border-radius: 22px;
}

.review-card.one { border-top: 4px solid var(--amber); }
.review-card.two { border-top: 4px solid var(--coral); }
.review-card.three { border-top: 4px solid var(--teal-l); }

.review-num {
  margin-bottom: 18px;
  font-size: 46px;
  line-height: 1;
  font-weight: 800;
  letter-spacing: -1px;
  color: rgba(148, 163, 184, 0.45);
}

.review-when {
  margin-bottom: 9px;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 1.5px;
  text-transform: uppercase;
  color: var(--muted);
}

.review-title {
  margin-bottom: 9px;
  font-size: 28px;
  line-height: 1.15;
  font-weight: 700;
  color: #ffffff;
}

.review-desc {
  font-size: 16px;
  line-height: 1.4;
  color: var(--muted);
}

.review-arrow {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  font-size: 26px;
  font-weight: 700;
  color: #475569;
}

.review-callout {
  padding: 13px 22px;
  font-size: 18px;
  line-height: 1.3;
  font-weight: 600;
  color: #fef3c7;
  text-align: center;
  background: rgba(251, 191, 36, 0.08);
  border: 1px solid rgba(251, 191, 36, 0.28);
  border-radius: 15px;
}

.review-callout b { color: var(--amber); }

/* ============ 14 · LIMITS ============ */

.limits-stage {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 15px;
  width: 100%;
}

.limits-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  width: 100%;
}

.limit-card {
  display: flex;
  align-items: center;
  gap: 18px;
  min-height: 132px;
  padding: 18px 22px;
  background: rgba(17, 28, 46, 0.82);
  border: 1px solid rgba(251, 113, 133, 0.22);
  border-radius: 18px;
}

.limit-bang {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 46px;
  height: 46px;
  flex-shrink: 0;
  font-size: 24px;
  font-weight: 800;
  color: #3b0716;
  background: var(--coral);
  border-radius: 14px;
}

.limit-card b {
  display: block;
  margin-bottom: 4px;
  font-size: 23px;
  line-height: 1.15;
  font-weight: 700;
  color: #ffffff;
}

.limit-card span {
  display: block;
  font-size: 15.5px;
  line-height: 1.32;
  color: var(--muted);
}

.limits-final {
  padding: 14px 22px;
  font-size: 19px;
  line-height: 1.3;
  font-weight: 700;
  color: #ffe4e6;
  text-align: center;
  background: rgba(244, 63, 94, 0.13);
  border: 1px solid rgba(251, 113, 133, 0.4);
  border-radius: 15px;
}

/* ============ 15 · CLI ============ */

.cli-stage {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 18px;
  width: 100%;
}

.cli-flow {
  display: flex;
  align-items: stretch;
  justify-content: center;
  gap: 8px;
  width: 100%;
}

.cli-card {
  width: 262px;
  min-height: 212px;
  padding: 18px 18px 17px;
  background: rgba(17, 28, 46, 0.84);
  border: 1px solid var(--line);
  border-radius: 20px;
}

.cli-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
}

.cli-num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  font-size: 14px;
  font-weight: 800;
  color: #0b1220;
  background: var(--teal-l);
  border-radius: 9px;
}

.cli-out {
  font-size: 11.5px;
  font-weight: 800;
  letter-spacing: 1.2px;
  text-transform: uppercase;
  color: var(--dim);
}

.cli-cmd {
  margin-bottom: 8px;
  font-family: var(--code);
  font-size: 23px;
  line-height: 1.15;
  font-weight: 700;
  color: #ffffff;
}

.cli-cmd::before {
  content: "$ ";
  color: var(--teal-l);
}

.cli-desc {
  font-size: 14.5px;
  line-height: 1.34;
  color: var(--muted);
}

.cli-arrow {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  font-size: 23px;
  font-weight: 700;
  color: #475569;
}

.cli-pills {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
}

/* ============ 16 · FINAL ============ */

section.final {
  justify-content: center;
  align-items: center;
  text-align: center;
  padding: 40px 64px;
}

.final .kicker { margin-bottom: 22px; }
.final .kicker::before { display: none; }

.final-line {
  max-width: 1050px;
  font-size: 68px;
  line-height: 1.12;
  font-weight: 800;
  letter-spacing: -1.8px;
  color: #ffffff;
}

.final-line .t { color: var(--teal-l); }
.final-line .a { color: var(--amber); }

.final-sep {
  width: 88px;
  height: 4px;
  margin: 34px 0 26px;
  background: linear-gradient(90deg, var(--teal-l), var(--orange));
  border-radius: 3px;
}

.final-author {
  font-size: 25px;
  font-weight: 700;
  color: #ffffff;
}

.final-repo {
  margin-top: 7px;
  font-family: var(--code);
  font-size: 15px;
  color: var(--muted);
}
</style>

<!-- ========== 1 · COVER ========== -->

<!-- _class: cover -->
<!-- _paginate: false -->
<!-- _footer: "" -->

<div class="cover-grid">
  <div class="cover-main">
    <div class="eyebrow">Презентация по репозиторию · 5–8 минут</div>
    <h1>video-<span>obfuscator</span></h1>
    <div class="tagline">Локальная анонимизация записей интервью: <b>лица и персональные данные скрыты</b>, <b>код и текст — читаемы</b>.</div>
    <div class="cover-author">Andrei Punko</div>
    <div class="chips">
      <span>Python 3.12</span>
      <span>YOLOv8-face</span>
      <span>RapidOCR PP-OCRv5</span>
      <span>FFmpeg</span>
      <span>Windows · Linux</span>
    </div>
  </div>
  <div class="cover-compare">
    <div class="compare-panel">
      <div class="compare-label before">До</div>
      <img src="assets/example-before.png" alt="До обработки: портрет участника и подпись Anna Petrova видны">
    </div>
    <div class="compare-panel">
      <div class="compare-label after">После</div>
      <img src="assets/example-after.png" alt="После обработки: лицо закрыто пиксельной мозаикой, подпись замаскирована заливкой">
    </div>
    <div class="compare-note"><b>До:</b> лицо и подпись видны. <b>После:</b> лицо — мозаика, подпись — заливка.</div>
  </div>
</div>

<!--
[0:00–0:20] Здравствуйте! Меня зовут Andrei Punko, я автор video-obfuscator. Это локальный инструмент для публикации записей интервью. Справа — пример: сверху исходный портрет с подписью, снизу — тот же кадр после обработки: лицо закрыто мозаикой, подпись — заливкой. Дальше — как это устроено и где границы.
-->

---

<!-- ========== 2 · FRAME ========== -->

<div class="kicker">01 · Взгляд на кадр</div>

# Один кадр — <span class="hl">разные данные</span>

<div class="stage">
  <div class="frame-col">
    <div class="frame-wrap">
      <img src="assets/frame-original.png" alt="Синтетический кадр интервью до обработки: код, две веб-камеры, чат и адресная строка">
      <div class="marker coral m-url">3</div>
      <div class="marker coral m-name">2</div>
      <div class="marker coral m-face">1</div>
      <div class="marker mint m-code">4</div>
    </div>
    <div class="frame-caption">Синтетический кадр · до обработки</div>
  </div>
  <div class="legend">
    <div class="legend-group coral">
      <div class="legend-title">Скрыть</div>
      <div class="legend-item"><span class="num coral">1</span>Лицо</div>
      <div class="legend-item"><span class="num coral">2</span>Имя</div>
      <div class="legend-item"><span class="num coral">3</span>URL</div>
    </div>
    <div class="legend-group mint">
      <div class="legend-title">Оставить</div>
      <div class="legend-item"><span class="num mint">4</span>Код и чат</div>
    </div>
  </div>
</div>

<!--
[0:20–0:50] Посмотрите на типичный кадр технического интервью. В нём одновременно есть лицо участника, подпись, адрес страницы в браузере — и код с сообщениями чата. Задача не «размыть всё», а разделить данные: лица, имена и URL скрыть, а рабочий контент оставить читаемым. Вокруг этого разделения построен весь инструмент.
-->

---

<!-- ========== 3 · RULE ========== -->

<div class="kicker">02 · Правило</div>

# Скрыть личное — <span class="hl">сохранить полезное</span>

<div class="stage">
  <div class="rule-grid">
    <div class="rule-card hide">
      <div class="rule-head">
        <div class="rule-word">СКРЫТЬ</div>
        <div class="rule-mark">×</div>
      </div>
      <div class="rule-items">
        <div class="rule-item"><b>Лица</b><small>живые и портреты</small></div>
        <div class="rule-item"><b>Имена</b><small>подписи участников</small></div>
        <div class="rule-item"><b>Контакты</b><small>телефон и e-mail</small></div>
        <div class="rule-item"><b>URL</b><small>адресная строка и слаги</small></div>
      </div>
    </div>
    <div class="rule-card keep">
      <div class="rule-head">
        <div class="rule-word">ОСТАВИТЬ</div>
        <div class="rule-mark">✓</div>
      </div>
      <div class="rule-items">
        <div class="rule-item"><b>Код</b></div>
        <div class="rule-item"><b>Условие задачи</b></div>
        <div class="rule-item"><b>Сообщения чата</b></div>
      </div>
    </div>
  </div>
</div>

<!--
[0:50–1:20] Правило простое. Скрываются все лица — живые и статичные портреты, подписи с именем или фамилией, телефон и e-mail в любом месте кадра, URL в адресной строке и его идентификаторы вроде слага комнаты. Код, условие задачи, документы и сообщения чата остаются. Инициалы и подписи интерфейса не трогаем. Речь и голос не анонимизируются.
-->

---

<!-- ========== 4 · PIPELINE ========== -->

<div class="kicker">03 · Как это работает</div>

# Три шага и один план

<div class="stage">
  <div class="pipe-wrap">
    <div class="pipe">
      <div class="node">
        <div class="node-icon n1">1</div>
        <div class="node-name">analyze</div>
        <div class="node-sub">YOLO + OCR находят лица и текст</div>
      </div>
      <div class="arrow-h">→</div>
      <div class="node plan">
        <div class="node-icon n2">{ }</div>
        <div class="node-name">JSON-план</div>
        <div class="node-sub">правим вручную — без переанализа</div>
      </div>
      <div class="arrow-h">→</div>
      <div class="node">
        <div class="node-icon n3">2</div>
        <div class="node-name">render</div>
        <div class="node-sub">маски + FFmpeg за один проход</div>
      </div>
      <div class="arrow-h">→</div>
      <div class="node">
        <div class="node-icon n4">3</div>
        <div class="node-name">audit</div>
        <div class="node-sub">независимо проверяет лица и громкость</div>
      </div>
    </div>
    <div class="loop-bar">находка → правим план → повторяем render + audit</div>
    <div class="pipe-note">audit не запускается автоматически из render / run / batch</div>
  </div>
</div>

<!--
[1:20–1:55] Весь процесс — три шага. Analyze находит лица и текст и собирает JSON-план. Render читает план, накладывает маски и кодирует видео. Audit независимо проверяет готовый файл. План — центр системы: его можно посмотреть в превью и поправить вручную, и следующий рендер подхватит правки без переанализа. Если аудит нашёл проблему, цикл повторяется. Важно: audit не запускается автоматически из render, run или batch.
-->

---

<!-- ========== 5 · PLAN HUB ========== -->

<div class="kicker">04 · План</div>

# План — <span class="hl">центр управления</span>

<div class="stage">
  <div class="hub">
    <div class="hub-col">
      <div class="sat">
        <div class="sat-k">Смотреть</div>
        <div class="sat-name">preview</div>
        <div class="sat-desc">листы «оригинал | маска»</div>
      </div>
      <div class="sat">
        <div class="sat-k">Править вручную</div>
        <div class="sat-name">mask-region · allow-box</div>
        <div class="sat-desc">добавить область или снять ложную маску</div>
      </div>
    </div>
    <div class="hub-arrow">→</div>
    <div class="plan-file">
      <div class="braces">{ }</div>
      <div class="plan-title">plan.json</div>
      <div class="plan-sub">work/plans/…json</div>
      <div class="plan-list">
        <div class="plan-key">face_tracks</div>
        <div class="plan-key">text_masks</div>
        <div class="plan-key">region_masks</div>
      </div>
    </div>
    <div class="hub-arrow">←</div>
    <div class="hub-col">
      <div class="sat">
        <div class="sat-k">Читают план</div>
        <div class="sat-name">render + audit</div>
        <div class="sat-desc">рендер и проверка используют только его</div>
      </div>
      <div class="hub-say">Правим <span>план</span> —<br>не видео.</div>
    </div>
  </div>
</div>

<!--
[1:55–2:20] План — обычный JSON: треки лиц, текстовые маски, ручные регионы. Preview строит по нему листы «оригинал | маска», а mask-region и allow-box меняют сам план. Render и audit тоже читают только план. Главная идея: правим план, а не видео — правки попадают в следующий рендер без повторного анализа.
-->

---

<!-- ========== 6 · FACE TILES ========== -->

<div class="kicker">05 · Лица</div>

# Находим мелкие и частично скрытые

<div class="stage">
  <div class="faces-grid">
    <div>
      <div class="tiles-frame">
        <img src="assets/frame-original.png" alt="Кадр интервью, разбитый на тайлы 3 на 3">
        <div class="tile-grid">
          <div class="tile-cell"></div>
          <div class="tile-cell"></div>
          <div class="tile-cell on"></div>
          <div class="tile-cell"></div>
          <div class="tile-cell"></div>
          <div class="tile-cell"></div>
          <div class="tile-cell"></div>
          <div class="tile-cell"></div>
          <div class="tile-cell"></div>
        </div>
      </div>
      <div class="tiles-caption">Кадр делится на 3×3 тайла с перекрытием</div>
    </div>
    <div class="face-stats">
      <div>
        <div class="stat-line"><span class="stat-big">3 к/с</span><span class="stat-txt">детектор лиц</span></div>
      </div>
      <div>
        <div class="stat-line"><span class="stat-big amber">3×3</span><span class="stat-txt">тайлы с перекрытием</span></div>
        <div class="stat-hint">каждый 3-й сэмпл и все OCR-кадры</div>
      </div>
      <div class="pill teal">YOLOv8-face · NMS</div>
    </div>
  </div>
</div>

<!--
[2:20–2:50] Как ищутся лица. Детектор YOLOv8-face запускается три раза в секунду. Каждый третий сэмпл и кадры с OCR дополнительно проходят по тайлам три на три с перекрытием — так ловятся мелкие, повёрнутые и частично скрытые лица. Результаты объединяются через NMS, а гигантские ложные боксы отсекаются.
-->

---

<!-- ========== 7 · STABILITY + SHAPES ========== -->

<div class="kicker">05 · Лица</div>

# Маска не дрожит и не открывает лицо

<div class="stage">
  <div class="stab-grid">
    <div class="metrics">
      <div class="metric-row">
        <div class="metric-val">0,8 с</div>
        <div class="metric-desc"><b>Держим маску</b><span>до первой и после последней детекции</span></div>
      </div>
      <div class="metric-row">
        <div class="metric-val">1,5 с</div>
        <div class="metric-desc"><b>Сшиваем разрыв</b><span>интерполяция между соседними детекциями</span></div>
      </div>
      <div class="metric-row">
        <div class="metric-val">0,9 с</div>
        <div class="metric-desc"><b>Сглаживаем центр</b><span>рост мгновенный, сжатие ≤ 0,35/с</span></div>
      </div>
    </div>
    <div class="shapes">
      <div class="shape-card">
        <div class="shape-face capsule"></div>
        <div class="shape-name">Капсула</div>
        <div class="shape-sub">живое лицо</div>
      </div>
      <div class="shape-card">
        <div class="shape-face disc"></div>
        <div class="shape-name">Диск</div>
        <div class="shape-sub">портрет и аватар</div>
      </div>
    </div>
  </div>
</div>

<!--
[2:50–3:20] Маска должна быть стабильной. Детекции связываются в треки: маска удерживается 0,8 секунды до и после обнаружения, разрывы до 1,5 секунды интерполируются. Центр сглаживается по окну 0,9 секунды: растёт маска мгновенно, сжимается медленно, поэтому не «дышит». Живое лицо закрывается капсулой, статичный портрет — диском.
-->

---

<!-- ========== 8 · OCR ========== -->

<div class="kicker">06 · Текст и данные</div>

# OCR читает всё — <span class="hl">скрываем четыре типа</span>

<div class="stage">
  <div class="ocr-stage">
    <div class="ocr-grid">
      <div class="ocr-card">
        <div class="ocr-kind">Имя</div>
        <div class="ocr-sample">Анна Петрова</div>
        <div class="ocr-arrow">↓</div>
        <div class="ocr-bar">ЗАКРЫТО</div>
      </div>
      <div class="ocr-card">
        <div class="ocr-kind">Телефон</div>
        <div class="ocr-sample">+7 900 123-45-67</div>
        <div class="ocr-arrow">↓</div>
        <div class="ocr-bar">ЗАКРЫТО</div>
      </div>
      <div class="ocr-card">
        <div class="ocr-kind">URL</div>
        <div class="ocr-sample">portal.example.com/<br>room</div>
        <div class="ocr-arrow">↓</div>
        <div class="ocr-bar">ЗАКРЫТО</div>
      </div>
      <div class="ocr-card">
        <div class="ocr-kind">Слаг из URL</div>
        <div class="ocr-sample">room-42</div>
        <div class="ocr-arrow">↓</div>
        <div class="ocr-bar">ЗАКРЫТО</div>
      </div>
    </div>
    <div class="ocr-foot">
      <div class="pill teal">Память имён: имя остаётся закрытым, даже если лицо пропало</div>
      <div class="pill muted">Инициалы и UI-подписи — не трогаем</div>
    </div>
  </div>
</div>

<!--
[3:20–3:55] Вторая половина анализа — текст. RapidOCR PP-OCRv5 читает полный кадр раз в секунду и дополнительно увеличенные области вокруг лиц. Маскируются четыре типа сигналов: имена и фамилии, телефоны и e-mail в любом месте кадра, URL в адресной строке и слаги из пути URL. Имя с прошлых кадров остаётся закрытым, даже если лицо пропало. Инициалы и UI-подписи не трогаем; от мигания — перекрывающиеся окна и склейка разрывов до трёх секунд.
-->

---

<!-- ========== 9 · CODE + CHAT ========== -->

<div class="kicker">06 · Текст и данные</div>

# Код и чат остаются читаемыми

<div class="stage">
  <div class="keep-grid">
    <div class="win code-win">
      <div class="win-bar"><i class="r"></i><i class="y"></i><i class="g"></i><span>DemoService.java</span></div>
      <div class="code-body">
        <div class="code-line"><span class="c-anno">@Service</span></div>
        <div class="code-line"><span class="c-anno">@RequiredArgsConstructor</span></div>
        <div class="code-line"><span class="c-kw">public class</span> <span class="c-type">DemoService</span> {</div>
        <div class="code-line">&nbsp;</div>
        <div class="code-line">  <span class="c-kw">private final</span> <span class="c-type">ReportRepository</span> repository;</div>
        <div class="code-line">  <span class="c-kw">private final</span> <span class="c-type">Clock</span> clock;</div>
        <div class="code-line">&nbsp;</div>
        <div class="code-line">  <span class="c-cm">/** Builds a report for the current user. */</span></div>
        <div class="code-line">  <span class="c-kw">public</span> <span class="c-type">Report</span> <span class="c-method">buildReport</span>(<span class="c-type">String</span> userId) {</div>
      </div>
      <div class="keep-mark">✓</div>
    </div>
    <div class="win chat-win">
      <div class="win-bar"><i class="r"></i><i class="y"></i><i class="g"></i><span>Чат</span></div>
      <div class="chat-body">
        <div class="chat-head">Чат</div>
        <div class="chat-sender">
          <div class="chat-avatar"></div>
          <div class="chat-namebar"></div>
          <div class="chat-name-hint">имя скрыто</div>
        </div>
        <div class="bubble">Can you share the report link?</div>
        <div class="bubble me">Sure, sending it now.</div>
        <div class="chat-time">10:42</div>
      </div>
      <div class="keep-mark">✓</div>
    </div>
  </div>
</div>

<!--
[3:55–4:20] А теперь главное. Код, условие задачи, документы и сообщения чата не маскируются. На слайде тот же пример: строки DemoService читаются, сообщения чата на месте. Если в чате встретится телефон или e-mail, сработает общее правило контактов, а имя отправителя закроется как подпись. Сам полезный текст остаётся нетронутым.
-->

---

<!-- ========== 10 · RENDER ========== -->

<div class="kicker">07 · Рендер</div>

# Один проход — <span class="hl">готовый H.264</span>

<div class="stage">
  <div class="render-stage">
    <div class="render-flow">
      <div class="flow-card">
        <div class="flow-icon">▣</div>
        <div class="flow-title">Кадры + маски</div>
        <div class="flow-sub">из JSON-плана</div>
      </div>
      <div class="flow-arrow">→</div>
      <div class="flow-card ffmpeg">
        <div class="flow-icon">⚙</div>
        <div class="flow-title">FFmpeg</div>
        <div class="flow-sub">H.264 · yuv420p · +faststart<br>без метаданных, глав и субтитров</div>
      </div>
      <div class="flow-arrow">→</div>
      <div class="flow-card">
        <div class="flow-icon">▶</div>
        <div class="flow-title">MP4</div>
        <div class="flow-sub">output/…_anonymized.mp4</div>
      </div>
    </div>
    <div class="render-tags">
      <div class="pill teal">Лица → мозаика 32 px</div>
      <div class="pill amber">Текст и регионы → заливка</div>
      <div class="pill muted">Число кадров = длительность × fps</div>
    </div>
    <div class="enc-row">
      <div class="enc-chip primary"><b>NVENC</b> · основной · 220–300 fps</div>
      <div class="enc-chip"><b>QSV</b> · параллельный рендер</div>
      <div class="enc-chip"><b>x264</b> · CPU-резерв</div>
    </div>
  </div>
</div>

<!--
[4:20–4:50] Рендер идёт в один проход: кадры с масками идут в ffmpeg и кодируются в H.264 с faststart, без метаданных и субтитров. Лица закрываются мозаикой — блок 32 пикселя при 1080p, сетка привязана к кадру; текст и регионы — заливкой. Есть режим solid. Основной энкодер — NVENC: 220–300 кадров в секунду. QSV — для параллельного рендера, libx264 — резерв.
-->

---

<!-- ========== 11 · AUDIO ========== -->

<div class="kicker">07 · Звук</div>

# Звук сразу готов к YouTube

<div class="stage">
  <div class="audio-stage">
    <div class="audio-top">
      <div class="audio-big">
        <div class="audio-val">−14 LUFS</div>
        <div class="audio-lab">цель громкости</div>
      </div>
      <div class="audio-big peak">
        <div class="audio-val">−1.5 dBTP</div>
        <div class="audio-lab">потолок пика</div>
      </div>
    </div>
    <div class="meter-wrap">
      <div class="meter-labels"><span>тише</span><span>цель</span><span>громче</span></div>
      <div class="meter"><div class="meter-pin"></div></div>
    </div>
    <div class="render-tags">
      <div class="pill teal">AAC-LC</div>
      <div class="pill teal">48 кГц</div>
      <div class="pill teal">стерео</div>
      <div class="pill teal">384 kbit/s</div>
    </div>
    <div class="render-tags">
      <div class="pill muted">2 прохода loudnorm</div>
      <div class="pill muted">--audio copy — без изменений</div>
    </div>
  </div>
</div>

<!--
[4:50–5:15] Звук по умолчанию сразу готовится под YouTube: два прохода loudnorm выравнивают громкость к минус 14 LUFS и ограничивают пик на минус 1,5 dBTP. На выходе AAC-LC 48 кГц, стерео, 384k. После рендера громкость проверяется; при выходе из допуска аудио пересобирается без перекодирования видео. Флаг --audio copy оставляет дорожку как есть.
-->

---

<!-- ========== 12 · AUDIT ========== -->

<div class="kicker">08 · Проверка</div>

# Аудит ищет то, <span class="hl">что осталось</span>

<div class="stage">
  <div class="audit-grid">
    <div class="scan-frame">
      <div class="scan-bar"><span class="scan-dot"></span>audit · output.mp4 · кадр 01:42</div>
      <div class="scan-body">
        <img src="assets/example-before.png" alt="Пример кадра, на котором аудит ищет незакрытое лицо">
        <div class="scan-line"></div>
        <div class="target-box"><span class="target-tag">находка</span></div>
      </div>
    </div>
    <div class="audit-metrics">
      <div class="audit-metric">
        <div class="audit-big">1 кадр/с</div>
        <span>независимый проход по готовому файлу</span>
      </div>
      <div class="audit-metric">
        <div class="audit-big">0 / 1</div>
        <span>код возврата: чисто / есть находки</span>
      </div>
      <div class="audit-metric">
        <div class="audit-big coral">audit</div>
        <span>отдельная команда, не встроена в render</span>
      </div>
      <div class="pill teal">отчёт → work/audits/*.json</div>
    </div>
  </div>
</div>

<!--
[5:15–5:45] Автоматика — не гарантия, поэтому есть отдельный контур проверки. Команда audit запускается после рендера и независимо прогоняет тайловый детектор по готовому файлу — по умолчанию раз в секунду. Детекции внутри запланированных масок считаются артефактами, всё вне них — находка. Ещё audit проверяет громкость, пишет отчёт в work/audits и возвращает код 1 при находках. В render, run и batch он не встроен.
-->

---

<!-- ========== 13 · HUMAN REVIEW ========== -->

<div class="kicker">09 · Ревью</div>

# Три момента, где решает человек

<div class="stage">
  <div class="review-stage">
    <div class="review-flow">
      <div class="review-card one">
        <div class="review-num">01</div>
        <div class="review-when">До рендера</div>
        <div class="review-title">Смотрим превью</div>
        <div class="review-desc">Листы «оригинал | маска», правим JSON-план</div>
      </div>
      <div class="review-arrow">→</div>
      <div class="review-card two">
        <div class="review-num">02</div>
        <div class="review-when">После аудита</div>
        <div class="review-title">Разбираем находки</div>
        <div class="review-desc">Правим план → рендерим → проверяем снова</div>
      </div>
      <div class="review-arrow">→</div>
      <div class="review-card three">
        <div class="review-num">03</div>
        <div class="review-when">Перед публикацией</div>
        <div class="review-title">Смотрим видео</div>
        <div class="review-desc">Целиком или выборочно: чаты, документы, мелкие превью</div>
      </div>
    </div>
    <div class="review-callout"><b>Самый дешёвый момент правок — до рендера:</b> меняется только план, а не видео.</div>
  </div>
</div>

<!--
[5:45–6:20] Человек нужен в трёх точках. До рендера смотрим листы «оригинал | маска» и правим план — это самый дешёвый момент: меняется только JSON, а не видео. После аудита разбираем находки: правим план, перерендериваем и проверяем снова. И после чистого аудита смотрим готовое видео: аудит ищет только лица и громкость, он не заменит взгляд на чаты, документы и мелкие превью.
-->

---

<!-- ========== 14 · LIMITS ========== -->

<div class="kicker">09 · Границы</div>

# Честные ограничения

<div class="stage">
  <div class="limits-stage">
    <div class="limits-grid">
      <div class="limit-card">
        <div class="limit-bang">!</div>
        <div><b>Речь и голос</b><span>не анонимизируются: имена и сказанное остаются</span></div>
      </div>
      <div class="limit-card">
        <div class="limit-bang">!</div>
        <div><b>Фон и окружение</b><span>одежда, руки, интерьер остаются видны</span></div>
      </div>
      <div class="limit-card">
        <div class="limit-bang">!</div>
        <div><b>Мозаика слабее заливки</b><span>для максимальной надёжности — mask_style: solid</span></div>
      </div>
      <div class="limit-card">
        <div class="limit-bang">!</div>
        <div><b>Модели могут ошибаться</b><span>сложные ракурсы, мелкий текст, необычные имена</span></div>
      </div>
    </div>
    <div class="limits-final">Финальное ревью обязательно · это не гарантия анонимности</div>
  </div>
</div>

<!--
[6:20–6:50] Важно говорить о границах честно. Речь и голос не анонимизируются. Фон, одежда и руки остаются видны. Мозаика слабее сплошной заливки, особенно для повторяющегося портрета; для максимальной надёжности есть режим solid. Детектор может пропустить сложный ракурс, OCR — мелкое или необычное имя. Аудит использует тот же класс детектора, поэтому финальное ревью обязательно. Это инструмент, а не гарантия анонимности.
-->

---

<!-- ========== 15 · CLI ========== -->

<div class="kicker">10 · Запуск</div>

# Весь цикл — из терминала

<div class="stage">
  <div class="cli-stage">
    <div class="cli-flow">
      <div class="cli-card">
        <div class="cli-top"><span class="cli-num">1</span><span class="cli-out">план</span></div>
        <div class="cli-cmd">analyze</div>
        <div class="cli-desc">видео → work/plans/…json</div>
      </div>
      <div class="cli-arrow">→</div>
      <div class="cli-card">
        <div class="cli-top"><span class="cli-num">2</span><span class="cli-out">превью</span></div>
        <div class="cli-cmd">preview</div>
        <div class="cli-desc">листы «оригинал | маска» и ручные правки</div>
      </div>
      <div class="cli-arrow">→</div>
      <div class="cli-card">
        <div class="cli-top"><span class="cli-num">3</span><span class="cli-out">видео</span></div>
        <div class="cli-cmd">render</div>
        <div class="cli-desc">output/…_anonymized.mp4</div>
      </div>
      <div class="cli-arrow">→</div>
      <div class="cli-card">
        <div class="cli-top"><span class="cli-num">4</span><span class="cli-out">проверка</span></div>
        <div class="cli-cmd">audit</div>
        <div class="cli-desc">отчёт в work/audits/</div>
      </div>
    </div>
    <div class="cli-pills">
      <div class="pill teal"><span class="mono">run</span> = analyze + render</div>
      <div class="pill teal"><span class="mono">batch</span> = вся папка</div>
      <div class="pill muted"><span class="mono">config.yaml</span> → <span class="mono">config.local.yaml</span> → <span class="mono">VO_*</span></div>
      <div class="pill muted">Windows · Linux</div>
    </div>
  </div>
</div>

<!--
[6:50–7:15] Весь цикл запускается из командной строки: analyze строит план, preview показывает листы для ревью, render собирает видео, audit проверяет результат. Для скорости есть run — анализ и рендер одной командой, и batch — обработка всей папки с пропуском готовых файлов. Настройки — в config.yaml, локальные переопределения — в config.local.yaml, переменные VO_* приоритетнее. Проект работает на Windows и Linux.
-->

---

<!-- ========== 16 · FINAL ========== -->

<!-- _class: final -->
<!-- _paginate: false -->
<!-- _footer: "" -->

<div class="kicker">Итог</div>

<div class="final-line">Локально. <span class="t">Точечно.</span><br>С <span class="a">человеком</span> в контуре.</div>

<div class="final-sep"></div>

<div class="final-author">Andrei Punko</div>
<div class="final-repo">github.com/andrei-punko/video-obfuscator</div>

<!--
[7:15–7:50] Итог — три слова. Локально: видео не покидает машину, всё работает на Python, PyTorch, RapidOCR и ffmpeg. Точечно: скрываются только лица, имена, контакты и URL, а код и текст остаются читаемыми; план можно править вручную, рендер идёт одним проходом с готовым звуком под YouTube. С человеком в контуре: автоматика делает рутину, но финальное ревью обязательно. В репозитории 80 тестов pytest и CI в GitHub Actions. Спасибо!
-->
