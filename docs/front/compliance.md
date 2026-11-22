为了适应 **“合规检测与人工二审”** 的新场景，你的前端页面需要从一个简单的“播放器+逐字稿”工具，升级为一个 **“智能审计工作台 (Intelligent Audit Workbench)”**。

核心变化在于：用户的关注点不再是“全看一遍”，而是 **“只看红灯（违规点）”** 和 **“快速判决（通过/驳回）”**。

以下是基于 **DaisyUI** 的深度改造方案：

---

### 一、 页面布局重构 (Layout Redesign)

推荐采用 **“左视右审”** 的布局，并引入 **“风险时间轴”**。

#### 1. 左侧：增强型播放器 (Enhanced Player)

- **视频区**：常规播放器。
- **风险时间轴 (Risk Timeline)**：在进度条上方，用 **红色/黄色竖线** 标记出所有 AI 检出的疑似违规点。
- _交互_：鼠标悬停显示“疑似夸大收益”，点击直接跳转。

- **规则浮层 (Rule Overlay)**：视频画面角落显示当前画面命中的 OCR 关键词（如框出“年化 10%”）。

#### 2. 右侧：审计面板 (Audit Panel) - **改造核心**

放弃单一的“逐字稿”视图，改为 **Tab 切换** 模式：

- **Tab 1: 智能审计 (Audit)** —— _默认视图，只显示风险项_。
- **Tab 2: 全文实录 (Transcript)** —— _辅助视图，查看上下文_。
- **Tab 3: 检查标准 (Rules)** —— _参考视图，展示你的 CSV 原始条款_。

---

### 二、 核心组件设计 (DaisyUI 实现)

#### 1. 风险时间轴 (Risk Timeline Bar)

这是合规审核员最依赖的导航条。

```jsx
// 进度条容器
<div className="relative w-full h-4 bg-base-300 rounded cursor-pointer group">
  {/* 1. 正常进度条 (DaisyUI Range) */}
  <input
    type="range"
    min="0"
    max={duration}
    value={currentTime}
    className="range range-xs range-primary z-10"
  />

  {/* 2. 风险标记点 (Risk Markers) */}
  {violations.map((v) => (
    <div
      key={v.id}
      className={`absolute top-0 w-1 h-4 z-20 hover:scale-150 transition-transform
        ${v.level === "high" ? "bg-error" : "bg-warning"}`}
      style={{ left: `${(v.timestamp / duration) * 100}%` }}
      title={v.reason} // 鼠标悬停提示
      onClick={() => jumpTo(v.timestamp)}
    />
  ))}
</div>
```

#### 2. 审计卡片 (Audit Card)

这是右侧列表的核心单元，替代原来的气泡对话框。

```jsx
<div className="card bg-base-100 shadow-md border-l-4 border-error mb-4">
  <div className="card-body p-4">
    {/* 头部：规则引用 + 时间 */}
    <div className="flex justify-between items-center mb-2">
      <div className="badge badge-error gap-2">
        🚫 规则 #8
        <span className="text-xs">虚假陈述</span>
      </div>
      <button
        className="btn btn-ghost btn-xs text-info"
        onClick={() => jumpTo(timestamp)}
      >
        {formatTime(timestamp)} ▶
      </button>
    </div>

    {/* 内容：违规证据 (ASR文本 或 OCR截图) */}
    <p className="text-sm text-base-content font-bold bg-base-200 p-2 rounded">
      “咱们这个产品啊，其实就相当于一个高息存单，利息肯定比银行高。”
    </p>

    {/* AI 分析理由 */}
    <div className="text-xs text-base-content/70 mt-1">
      <span className="font-bold">AI 判定：</span>
      检测到将保险产品与银行存款进行片面对比，违反“不得与其他金融产品不实对比”条款。
    </div>

    {/* 底部：人工二审操作区 */}
    <div className="card-actions justify-end mt-3 border-t pt-2">
      <div className="join">
        <button
          className="btn btn-sm btn-success join-item text-white"
          onClick={confirmViolation}
        >
          ✅ 确认违规
        </button>
        <button
          className="btn btn-sm btn-ghost join-item"
          onClick={markFalsePositive}
        >
          ❌ 误报忽略
        </button>
      </div>
    </div>
  </div>
</div>
```

#### 3. 统计仪表盘 (Stat Dashboard)

放在右侧面板顶部，让审核员一眼看到工作量。

```jsx
<div className="stats shadow w-full mb-4 bg-base-200">
  <div className="stat place-items-center py-2">
    <div className="stat-title text-xs">高风险</div>
    <div className="stat-value text-error text-xl">3</div>
  </div>
  <div className="stat place-items-center py-2">
    <div className="stat-title text-xs">疑似</div>
    <div className="stat-value text-warning text-xl">5</div>
  </div>
  <div className="stat place-items-center py-2">
    <div className="stat-title text-xs">合规度</div>
    <div className="stat-value text-success text-xl">85%</div>
  </div>
</div>
```

---

### 三、 交互逻辑优化 (Interaction Logic)

为了提高二审效率，需要增加以下快捷交互：

1. **自动跳转与循环播放**：

- 当用户点击右侧“审计卡片”时，视频跳转到 `timestamp - 5秒` 的位置，并开始播放。
- **Loop Mode**：可以设置一个选项，让视频只在违规片段前后 10 秒内循环播放，方便审核员反复确认。

2. **快捷键操作 (Power User)**：

- 审核员每天要看几百个视频，鼠标点击太慢。
- `Space`：播放/暂停。
- `Enter`：确认当前选中的违规项（确认为真）。
- `Delete` / `Backspace`：标记为误报。
- `↓` / `↑`：切换下一个/上一个违规点。

3. **规则关联高亮**：

- 当你导入 CSV 后，可以将规则 ID 化。
- 鼠标悬停在“规则 #8”上时，弹出一个 Tooltip 显示完整条款内容（“课件内容不得虚假陈述...”），这样审核员不需要背诵规则。

---

### 四、 数据结构对接

你需要让后端 API 返回的数据包含以下 `violations` 字段：

```json
{
  "meta": { "total_score": 85, "status": "review_needed" },
  "violations": [
    {
      "id": "v001",
      "timestamp": 62400, // ms
      "rule_id": 8, // 对应 CSV 第一列的序号
      "rule_name": "虚假陈述",
      "severity": "high", // high, medium, low
      "source": "audio", // 来源：audio (ASR) 或 visual (OCR/检测)
      "evidence": "其实就相当于一个高息存单", // 违规的原文
      "reason": "使用了'相当于'一词强行关联银行存款",
      "status": "pending" // pending, confirmed, rejected
    }
  ],
  "transcript": [...] // 原有的全文
}

```

### 五、 总结建议

将页面改造为 **“工作流导向”**：

1. **Dashboard** 先行：看一眼有几个红灯。
2. **Timeline** 导航：只点红点，跳过垃圾时间。
3. **Card** 决策：AI 给证据，人给判决。

这样，原本 1 小时的视频，审核员只需要关注那 5-10 个风险点，审核时间可以压缩到 **3-5 分钟**。这才是 AI 赋能合规的真正价值。
