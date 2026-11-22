这份文档将您上传的《前端设计方案》与《DaisyUI 技术实现方案》进行了逻辑整合。它不仅包含了完整的产品功能定义，还直接给出了基于 DaisyUI 的落地代码路径。

---

# 音视频智能听写前端完整方案 (DaisyUI 版)

## 一、 产品形态与布局设计

基于“左音右文”的高效协同理念，打造媲美飞书妙记的专业体验。

### 1. 整体布局 (Layout)

采用 **双栏布局 (Two-Column Layout)**，核心围绕“视听同步”与“高效编辑”展开。

- **左侧 (固定/悬浮)：多媒体与概览**
- **播放器**：支持倍速播放、波形图 (Waveform) 展示。
- **智能摘要**：展示 Meta 信息与 AI 总结。

- **右侧 (滚动)：交互式逐字稿**
- **核心工作区**：展示经过视觉合并后的对话流。
- **功能**：点击跳转、高亮跟随、编辑修正。

### 2. 核心功能定义

1. **视听同步**：点击文字跳转播放；播放时文字高亮跟随 (Karaoke Mode)。
2. **说话人管理**：批量重命名角色 (如将 "Speaker 1" 改为 "特朗普")。
3. **智能编辑**：支持“原文/修正文”一键切换；支持手动修订。
4. **多格式导出**：支持导出 PDF (文档模式)、Word、SRT 字幕。

---

## 二、 技术选型 (DaisyUI 驱动)

为了实现高性能渲染长列表（上千条对话）与现代化的 UI 风格，推荐以下“轻量级”黄金技术栈。

### 1. 核心栈

- **框架**：**Vite + React 18 + TypeScript** (极速启动，类型安全)。
- **样式**：**Tailwind CSS + DaisyUI** (语义化组件，轻量现代)。
- **状态管理**：**Zustand** (处理高频播放进度更新的最佳选择)。

### 2. 特种功能库

- **长列表渲染**：`react-virtuoso` (虚拟滚动，解决 2000+ DOM 卡顿问题)。
- **波形图**：`wavesurfer.js` (专业级声波渲染)。
- **PDF 导出**：`html2pdf.js` (DOM 截图转 PDF)。

---

## 三、 组件映射与实现 (DaisyUI Mapping)

将产品设计直接映射为 DaisyUI 组件，大幅减少 CSS 编写工作量。

| 功能模块     | 前端设计需求             | DaisyUI 组件选型                                |
| ------------ | ------------------------ | ----------------------------------------------- |
| **整体框架** | 左侧固定 + 右侧滚动      | **Drawer** (侧边栏布局完美适配)                 |
| **逐字稿**   | 对话流气泡，区分左右角色 | **Chat Bubble** (自带 chat-start/chat-end 样式) |
| **播放进度** | 可拖拽进度条             | **Range** (range-primary)                       |
| **播放开关** | 播放/暂停图标切换        | **Swap** (纯 CSS 图标切换)                      |
| **头像**     | 说话人圆形头像           | **Avatar + Mask** (mask-squircle)               |

---

## 四、 核心逻辑与代码实现

### 1. 前端数据预处理 (视觉合并算法)

后端返回的 JSON 粒度很细（2-3秒），前端需在渲染前进行“视觉合并”，避免刷屏。

```javascript
// utils/processTranscript.js
export function processTranscriptForView(rawList) {
  const viewList = [];
  let currentBlock = null;

  rawList.forEach((item) => {
    // 逻辑：同一个人且间隔小于30秒，合并为一个段落
    if (
      currentBlock &&
      currentBlock.speaker === item.speaker &&
      item.timestamp_ms - currentBlock.last_ms < 30000
    ) {
      currentBlock.sentences.push(item); // 保持句子独立以便点击跳转
      currentBlock.last_ms = item.timestamp_ms;
    } else {
      if (currentBlock) viewList.push(currentBlock);
      currentBlock = {
        speaker: item.speaker,
        start: item.timestamp_ms, // 记录段落开始时间用于高亮判断
        end: item.timestamp_ms, // 初始结束时间
        sentences: [item],
        last_ms: item.timestamp_ms,
      };
    }
  });
  if (currentBlock) viewList.push(currentBlock);
  return viewList;
}
```

### 2. 高性能渲染组件 (React + Zustand)

结合 DaisyUI 的 `Chat` 组件与 Zustand 状态管理，实现高亮跟随。

```tsx
// store.ts
import { create } from "zustand";

interface PlayerStore {
  currentTime: number;
  setCurrentTime: (time: number) => void;
}

export const usePlayerStore = create<PlayerStore>((set) => ({
  currentTime: 0,
  setCurrentTime: (time) => set({ currentTime: time }),
}));

// TranscriptItem.tsx
import { usePlayerStore } from "./store";
import classNames from "classnames";

export const TranscriptItem = ({ block }) => {
  const currentTime = usePlayerStore((s) => s.currentTime);
  const setCurrentTime = usePlayerStore((s) => s.setCurrentTime);

  // 简单判断：当前时间是否在段落范围内 (用于段落级高亮)
  const isBlockActive =
    currentTime >= block.start && currentTime <= block.last_ms;

  return (
    <div className={classNames("chat", block.isMe ? "chat-end" : "chat-start")}>
      <div className="chat-header mb-1">
        {block.speaker}
        <time className="text-xs opacity-50 ml-2">
          {formatTime(block.start)}
        </time>
      </div>

      {/* 气泡容器 */}
      <div
        className={classNames(
          "chat-bubble transition-all duration-300",
          isBlockActive ? "chat-bubble-primary" : "chat-bubble-neutral",
        )}
      >
        {/* 渲染内部句子，实现精确的点击跳转 */}
        {block.sentences.map((sent, idx) => {
          const isWordActive =
            currentTime >= sent.start && currentTime <= sent.end;
          return (
            <span
              key={idx}
              className={classNames(
                "cursor-pointer hover:underline mr-1",
                isWordActive && "font-bold text-white",
              )}
              onClick={(e) => {
                e.stopPropagation();
                setCurrentTime(sent.start); // 点击跳转播放
              }}
            >
              {sent.text}
            </span>
          );
        })}
      </div>
    </div>
  );
};
```

---

## 五、 项目快速启动

直接使用以下命令初始化包含 Tailwind 和 DaisyUI 的项目：

```bash
# 1. 创建项目
npm create vite@latest audio-note-app -- --template react-ts
cd audio-note-app

# 2. 安装核心依赖
npm install -D tailwindcss postcss autoprefixer daisyui
npx tailwindcss init -p

# 3. 安装功能库
npm install zustand react-router-dom react-virtuoso lucide-react classnames

```

**配置 `tailwind.config.js`：**

```javascript
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  plugins: [require("daisyui")],
  daisyui: {
    themes: ["corporate", "dark"], // 推荐主题
  },
};
```
