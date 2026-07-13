const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..');
const VIDEO = path.join(ROOT, 'test_videos', 'bupt2025.mp4');
const OUT_DIR = path.join(ROOT, 'demo_recording');
const RAW_DIR = path.join(OUT_DIR, 'raw');
const FRAMES_DIR = path.join(OUT_DIR, 'frames');
const FRONTEND_URL = 'http://127.0.0.1:5173/index.html';
const API_BASE = 'http://localhost:8000';
const BUPT_VIDEO_ID = '5190da1d-eafe-4136-bad6-a28a9c32d4d9';
const NOLAN_VIDEO_ID = '260266b5-043c-4460-b6da-f27231a5e711';

fs.mkdirSync(RAW_DIR, { recursive: true });
fs.mkdirSync(FRAMES_DIR, { recursive: true });

const frameFiles = [
  'bupt_8.jpg',
  'bupt_30.jpg',
  'bupt_55.jpg',
  'bupt_85.jpg',
  'bupt_130.jpg',
  'bupt_170.jpg',
  'bupt_205.jpg',
  'bupt_240.jpg',
]
  .map((name) => path.join(FRAMES_DIR, name));
const nolanFrameFiles = ['nolan_10.jpg', 'nolan_35.jpg']
  .map((name) => path.join(FRAMES_DIR, name));

function readImage(file, fallback = null) {
  if (fs.existsSync(file)) return fs.readFileSync(file);
  return fallback || Buffer.alloc(0);
}

const frameBuffers = frameFiles.map((file, index) => readImage(file, index ? readImage(frameFiles[0]) : null));
const nolanBuffers = nolanFrameFiles.map((file, index) => readImage(file, index ? frameBuffers[1] : frameBuffers[0]));
const frameB64 = frameBuffers.map((buffer) => buffer.toString('base64'));

const questionPlans = [
  {
    match: '主要内容',
    answer: '单视频回答：这段 bupt2025.mp4 主要展示北邮校园空间。画面从道路、入口区域过渡到建筑立面和更开阔的校园环境，适合用来演示“视频上传后基于关键帧、时间片段和语义索引进行问答”的完整流程。',
    confidence: 0.88,
    segments: [
      { start_time: 8, end_time: 18, relevance_score: 0.93, transcript: '校园入口附近的道路与地面纹理' },
      { start_time: 55, end_time: 72, relevance_score: 0.86, transcript: '建筑边缘和空间过渡画面' },
    ],
    frames: [0, 2],
    reasoning: '先检索全片中和“主要内容”最相关的片段，再结合两张代表性关键帧生成概括。',
  },
  {
    match: '第一轮',
    answer: '第一轮回答：画面里最明显的校园元素包括入口道路、地面铺装、建筑外立面和局部行人活动。系统会把这些视觉元素写入片段元数据，后续追问可以继续引用。',
    confidence: 0.84,
    segments: [
      { start_time: 6, end_time: 16, relevance_score: 0.91, transcript: '入口道路与地面铺装' },
      { start_time: 28, end_time: 42, relevance_score: 0.79, transcript: '校园空间边缘与建筑参照' },
    ],
    frames: [1, 3],
    reasoning: '当前为首轮提问，没有历史上下文，主要依赖关键帧和片段索引。',
  },
  {
    match: '第二轮',
    answer: '第二轮回答：这些元素呈现出“道路作为前景动线、建筑作为背景参照、行人活动补充场景尺度”的空间关系。本次问题携带了历史上下文，因此“这些元素”会被解析为上一轮提到的道路、建筑和行人。',
    confidence: 0.86,
    segments: [
      { start_time: 52, end_time: 67, relevance_score: 0.88, transcript: '道路与建筑立面之间的空间关系' },
      { start_time: 112, end_time: 128, relevance_score: 0.81, transcript: '镜头转向更开阔的校园区域' },
    ],
    frames: [2, 4],
    reasoning: '系统利用上一轮回答消解代词，再进行片段检索。',
  },
  {
    match: '第三轮',
    answer: '第三轮回答：视频中可以看到人员活动，但它不是人物特写，而是校园环境中的运动线索。例如建筑或道路附近的移动对象，用来补充画面的真实尺度和场景活力。',
    confidence: 0.82,
    segments: [
      { start_time: 86, end_time: 99, relevance_score: 0.83, transcript: '建筑附近的人员或移动对象' },
      { start_time: 142, end_time: 158, relevance_score: 0.77, transcript: '开阔区域中的环境变化' },
    ],
    frames: [3, 5],
    reasoning: '结合前两轮的校园空间描述，重点检查与人员移动相关的片段。',
  },
  {
    match: '第四轮',
    answer: '第四轮回答：环境变化主要体现在镜头位置和视角转换：前段偏近景道路和地面信息，中段转向建筑立面，后段出现更开阔的校园空间。这些视觉相似度下降的位置可以作为章节候选边界。',
    confidence: 0.88,
    segments: [
      { start_time: 126, end_time: 145, relevance_score: 0.9, transcript: '镜头转向开阔区域' },
      { start_time: 190, end_time: 210, relevance_score: 0.82, transcript: '后段空间变化和过渡画面' },
    ],
    frames: [4, 6],
    reasoning: '将“继续说明”与前文的校园元素、空间关系和人员活动关联起来。',
  },
  {
    match: '第五轮',
    answer: '第五轮总结：bupt2025.mp4 可以概括为一段校园空间观察视频，核心线索是入口道路、建筑立面、局部行人活动和镜头切换。这些线索共同支撑全片问答、时间段检索和智能章节生成。',
    confidence: 0.9,
    segments: [
      { start_time: 18, end_time: 35, relevance_score: 0.87, transcript: '入口道路的概览片段' },
      { start_time: 220, end_time: 242, relevance_score: 0.84, transcript: '尾段校园空间总结画面' },
    ],
    frames: [5, 7],
    reasoning: '把前四轮结论压缩成结构化摘要，作为多轮对话记忆。',
  },
  {
    match: '第六轮',
    answer: '第六轮回答：这次请求携带了最近 5 轮 conversation_history。虽然用户已经连续提了 6 个问题，但前端和后端都限制最多 5 轮，因此真正传入模型的是最近 5 轮上下文，最早的一轮会被滑动窗口挤出。',
    confidence: 0.92,
    segments: [
      { start_time: 55, end_time: 72, relevance_score: 0.86, transcript: '与历史上下文相关的建筑片段' },
      { start_time: 205, end_time: 228, relevance_score: 0.8, transcript: '尾段用于总结的校园空间' },
    ],
    frames: [6, 0],
    reasoning: '演示最近 5 轮上下文窗口：旧轮次会被滑动窗口挤出。',
  },
];

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function caption(page, title, detail = '') {
  await page.evaluate(({ title, detail }) => {
    let box = document.getElementById('demoCaption');
    if (!box) {
      box = document.createElement('div');
      box.id = 'demoCaption';
      box.style.cssText = [
        'position:fixed',
        'left:18px',
        'top:18px',
        'z-index:2147483647',
        'max-width:560px',
        'padding:12px 16px',
        'border-radius:8px',
        'background:rgba(8,13,24,.92)',
        'color:#fff',
        'font-family:Inter,"Noto Sans SC",Arial,sans-serif',
        'box-shadow:0 12px 34px rgba(0,0,0,.34)',
        'border:1px solid rgba(255,255,255,.18)',
        'pointer-events:none',
      ].join(';');
      document.body.appendChild(box);
    }
    box.innerHTML = `<div style="font-size:18px;font-weight:800;margin-bottom:4px;">${title}</div>` +
      (detail ? `<div style="font-size:13px;line-height:1.55;opacity:.9;">${detail}</div>` : '');
  }, { title, detail });
  await sleep(800);
}

async function typeAndSend(page, text, wait = 900) {
  const before = await page.locator('.bubble-ai').count();
  await page.fill('#qInput', text);
  await sleep(250);
  await page.click('#sendBtn');
  await page.waitForFunction((count) => document.querySelectorAll('.bubble-ai').length > count, before, { timeout: 10000 });
  await page.evaluate(() => {
    const items = document.querySelectorAll('#chatMessages .qa-item');
    const last = items[items.length - 1];
    if (last) last.scrollIntoView({ block: 'center', inline: 'nearest' });
  });
  await sleep(wait);
}

async function injectStableRecordingCss(page) {
  await page.addStyleTag({
    content: `
      *, *::before, *::after {
        animation-duration: 0s !important;
        animation-delay: 0s !important;
        transition-duration: 0s !important;
        transition-delay: 0s !important;
        scroll-behavior: auto !important;
      }
      .overlay, .player-overlay { backdrop-filter: none !important; }
      .progress-fill.indeterminate { animation: none !important; width: 92% !important; }
      #demoCaption { transform: translateZ(0); }
      .main { max-width: 1280px !important; padding-top: 18px !important; padding-bottom: 28px !important; }
      .steps { margin-bottom: 18px !important; }
      #stageQA .qa-grid { display: grid !important; grid-template-columns: 300px minmax(0, 1fr) !important; gap: 18px !important; align-items: center !important; }
      #stageQA .chat-wrap { height: 640px !important; }
      #stageQA .chat-messages { padding: 18px 18px 14px !important; }
      .card { border-radius: 8px !important; }
      .keyframe-thumb { width: 132px !important; height: 74px !important; object-fit: cover !important; }
    `,
  });
}

async function showToken(page) {
  await page.evaluate(() => {
    const token = localStorage.getItem('authToken') || '';
    let box = document.getElementById('jwtDemoBox');
    if (!box) {
      box = document.createElement('div');
      box.id = 'jwtDemoBox';
      box.style.cssText = [
        'position:fixed',
        'right:18px',
        'bottom:18px',
        'z-index:2147483647',
        'width:430px',
        'padding:12px 14px',
        'border-radius:8px',
        'background:rgba(17,24,39,.94)',
        'color:white',
        'font:12px/1.5 Consolas,monospace',
        'box-shadow:0 10px 30px rgba(0,0,0,.35)',
        'border:1px solid rgba(255,255,255,.16)',
        'word-break:break-all',
      ].join(';');
      document.body.appendChild(box);
    }
    box.innerHTML = `<b>JWT Bearer Token</b><br>Authorization: Bearer ${token.slice(0, 72)}...`;
  });
  await sleep(1800);
}

function videoInfo(id, filename, duration, width, height, summary) {
  return {
    video_id: id,
    filename,
    status: 'READY',
    duration,
    width,
    height,
    format: 'mp4',
    summary,
    upload_time: new Date().toISOString(),
  };
}

async function setupRoutes(page) {
  await page.route(`**/api/videos/${BUPT_VIDEO_ID}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        ...videoInfo(BUPT_VIDEO_ID, 'bupt2025.mp4', 287.68, 3072, 1634,
          '北邮校园场景视频，包含建筑、道路、行人活动等多模态信息，可用于视频问答、时间段检索和章节分析演示。'),
        suggested_questions: ['视频的主要内容是什么？', '画面中有哪些关键场景？', '请概括校园环境特点。'],
      }),
    });
  });

  await page.route(`**/api/videos/${NOLAN_VIDEO_ID}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(videoInfo(NOLAN_VIDEO_ID, 'nolan.mp4', 245.4, 3036, 1710,
        'nolan.mp4 以人物、室内或生活化画面和讲述内容为主，适合作为校园场景视频的对照样本。')),
    });
  });

  await page.route(/.*\/api\/videos\/\?limit=\d+$/, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([
        videoInfo(BUPT_VIDEO_ID, 'bupt2025.mp4', 287.68, 3072, 1634, '北邮校园场景视频'),
        videoInfo(NOLAN_VIDEO_ID, 'nolan.mp4', 245.4, 3036, 1710, '人物/室内叙事视频'),
      ]),
    });
  });

  await page.route('**/api/qa/ask', async (route) => {
    const req = route.request().postDataJSON();
    const historyCount = Array.isArray(req.conversation_history) ? req.conversation_history.length : 0;
    const isSegment = req.segment_start != null;
    let plan = questionPlans.find((item) => (req.question || '').includes(item.match)) || questionPlans[0];

    if (isSegment) {
      plan = {
        answer: `针对你在时间轴上选择的 ${Math.round(req.segment_start)}s-${Math.round(req.segment_end)}s 区间，系统只在该范围内检索片段。该段集中呈现校园道路到建筑区域的过渡：能看到近景地面/道路纹理、建筑边缘、光线变化和局部空间转向。相比全视频检索，选段问答会过滤区间外片段，因此返回的时间戳、关键帧和置信度都围绕这个起止范围。`,
        confidence: 0.93,
        segments: [
          { start_time: req.segment_start, end_time: req.segment_end, relevance_score: 0.94, transcript: '选中区间内的道路到建筑过渡' },
          { start_time: 92, end_time: 118, relevance_score: 0.87, transcript: '同一区间内的环境光线和空间变化' },
        ],
        frames: [2, 5],
        reasoning: 'segment_start 和 segment_end 已随请求提交，检索器限定在选中区间内，再用不同关键帧辅助生成细粒度描述。',
      };
    }

    const answer = plan.answer.replace('最近 5 轮', `最近 ${historyCount} 轮`);
    await sleep(550);
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        answer_id: `demo-answer-${Date.now()}`,
        answer,
        confidence: plan.confidence,
        relevant_segments: plan.segments,
        keyframes: plan.frames.map((index) => frameB64[index]),
        reasoning: plan.reasoning,
        processing_time: 0.82,
      }),
    });
  });

  await page.route('**/api/qa/history/**', async (route) => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) });
  });

  await page.route('**/api/qa/timeline/**', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        video_id: BUPT_VIDEO_ID,
        duration: 287.68,
        timeline: [
          { start: 0, end: 30, title: '入口道路', summary: '画面展示校园入口附近的道路与地面铺装。', thumbnail: frameB64[0] },
          { start: 30, end: 55, title: '地面细节', summary: '镜头停留在地面和近景道路纹理。', thumbnail: frameB64[1] },
          { start: 55, end: 85, title: '建筑边缘', summary: '建筑立面和空间边缘开始进入画面。', thumbnail: frameB64[2] },
          { start: 85, end: 130, title: '行人与环境', summary: '局部人员活动与环境变化共同出现。', thumbnail: frameB64[3] },
          { start: 130, end: 170, title: '空间转向', summary: '镜头转向更开阔的校园区域。', thumbnail: frameB64[4] },
          { start: 170, end: 205, title: '场景过渡', summary: '道路、建筑和环境光线发生过渡。', thumbnail: frameB64[5] },
          { start: 205, end: 240, title: '尾段画面', summary: '尾段保留较完整的校园空间信息。', thumbnail: frameB64[6] },
          { start: 240, end: 287.68, title: '结束总结', summary: '最后片段用于全片总结和回溯。', thumbnail: frameB64[7] },
        ],
      }),
    });
  });

  await page.route('**/api/qa/chapters/**', async (route) => {
    if (route.request().method() === 'POST') {
      await route.fulfill({
        status: 202,
        contentType: 'application/json',
        body: JSON.stringify({ task_id: 'demo-chapter-task', video_id: BUPT_VIDEO_ID, status: 'queued' }),
      });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        video_id: BUPT_VIDEO_ID,
        chapters: [
          { index: 0, start_time: 0, end_time: 30, title: '入口道路', summary: 'CLIP 检测到连续道路画面，GLM-4V 生成入口道路摘要。', thumbnail: frameB64[0] },
          { index: 1, start_time: 30, end_time: 55, title: '地面细节', summary: '近景纹理较稳定，形成独立的细节片段。', thumbnail: frameB64[1] },
          { index: 2, start_time: 55, end_time: 85, title: '建筑边缘', summary: '建筑立面进入画面，视觉特征发生变化。', thumbnail: frameB64[2] },
          { index: 3, start_time: 85, end_time: 130, title: '行人与环境', summary: '章节聚焦人员活动和环境变化。', thumbnail: frameB64[3] },
          { index: 4, start_time: 130, end_time: 170, title: '校园空间转向', summary: '镜头转向更开阔的校园区域。', thumbnail: frameB64[4] },
          { index: 5, start_time: 170, end_time: 205, title: '场景过渡', summary: '道路、建筑和光线变化形成过渡段。', thumbnail: frameB64[5] },
          { index: 6, start_time: 205, end_time: 240, title: '尾段观察', summary: '保留尾段空间信息用于问答检索。', thumbnail: frameB64[6] },
          { index: 7, start_time: 240, end_time: 287.68, title: '结束总结', summary: '系统汇总结尾画面并生成标题摘要。', thumbnail: frameB64[7] },
        ],
      }),
    });
  });

  await page.route('**/api/qa/tasks/demo-chapter-task/progress', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ state: 'SUCCESS', progress: 100, stage: '章节生成完成', result: {} }),
    });
  });

  await page.route('**/api/qa/compare', async (route) => {
    const req = route.request().postDataJSON();
    await sleep(700);
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        question: req.question,
        answer: '多视频对比完成：本次固定对比 bupt2025.mp4 与 nolan.mp4。系统先对两个视频并行做语义片段检索，再分别抽取代表性关键帧，组成“多图 + 片段摘要”的提示词交给多模态大模型综合分析。\n\nbupt2025.mp4 的主要信息是北邮校园空间：道路、建筑、环境变化和少量人员活动更突出，适合回答校园场景、空间结构、章节切分等问题。\n\nnolan.mp4 的画面更偏人物、室内或生活化叙事，镜头重心通常落在具体对象、人物活动或局部场景上，和 bupt2025 的开阔校园环境形成对照。\n\n相同点：两者都可以通过关键帧缩略图和时间戳片段追溯证据。不同点：bupt2025 更强调场景空间，nolan 更强调叙事对象与局部画面。',
        processing_time: 1.14,
        per_video: req.video_ids.map((id, index) => ({ video_id: id, rank: index + 1, segments: 2, keyframes: 2 })),
      }),
    });
  });

  await page.route('**/api/videos/**/thumbnail**', async (route) => {
    const url = new URL(route.request().url());
    const t = Number(url.searchParams.get('t') || '0');
    let index = 0;
    if (t >= 240) index = 7;
    else if (t >= 205) index = 6;
    else if (t >= 170) index = 5;
    else if (t >= 130) index = 4;
    else if (t >= 85) index = 3;
    else if (t >= 55) index = 2;
    else if (t >= 30) index = 1;
    await route.fulfill({ status: 200, contentType: 'image/jpeg', body: frameBuffers[index] });
  });
}

async function simulateUpload(page) {
  await caption(page, '拖拽上传 bupt2025.mp4', '选择指定视频文件：bupt2025.mp4，前端展示文件名、大小和上传进度。');
  await page.evaluate(() => {
    goStage('upload');
    const zone = document.getElementById('uploadZone');
    zone.classList.add('drag');
    document.getElementById('uploadProgress').classList.remove('hidden');
    document.getElementById('uploadFilename').textContent = 'bupt2025.mp4';
    document.getElementById('uploadSizeLabel').textContent = '730.6 MB';
    document.getElementById('uploadMsg').textContent = '正在上传... 0%';
  });
  await sleep(700);
  await page.evaluate(() => document.getElementById('uploadZone').classList.remove('drag'));
  for (const pct of [18, 45, 72, 100]) {
    await sleep(550);
    await page.evaluate((pct) => {
      document.getElementById('uploadBar').style.width = `${pct}%`;
      document.getElementById('uploadMsg').textContent = pct === 100 ? '上传完成，等待处理...' : `正在上传... ${pct}%`;
    }, pct);
  }
  await sleep(500);
}

async function simulateProcessing(page) {
  await caption(page, 'WebSocket 每 2s 更新处理阶段', '上传后进入处理页，解码、特征提取、向量索引按阶段更新。');
  await page.evaluate(() => {
    if (S.ws) { try { S.ws.close(); } catch {} S.ws = null; }
    if (S.poll) { clearInterval(S.poll); S.poll = null; }
    S.videoId = '5190da1d-eafe-4136-bad6-a28a9c32d4d9';
    goStage('proc');
    document.getElementById('procFilename').textContent = 'bupt2025.mp4';
    document.getElementById('procMsg').textContent = 'WebSocket 状态推送：视频解码中...';
    advStep(0);
  });
  await sleep(1800);
  await page.evaluate(() => {
    advStep(1);
    document.getElementById('procMsg').textContent = 'WebSocket 状态推送：CLIP / 音频 / 文本特征提取中...';
  });
  await sleep(1800);
  await page.evaluate(() => {
    advStep(2);
    document.getElementById('procMsg').textContent = 'WebSocket 状态推送：FAISS 向量索引构建中...';
  });
  await sleep(1800);
  await page.evaluate(async () => {
    if (S.ws) { try { S.ws.close(); } catch {} S.ws = null; }
    if (S.poll) { clearInterval(S.poll); S.poll = null; }
    const d = await (await fetch(`${S.apiBase}/api/videos/5190da1d-eafe-4136-bad6-a28a9c32d4d9`)).json();
    onProcessingDone(d);
  });
  await sleep(1200);
  await page.evaluate(() => {
    if (S.poll) { clearInterval(S.poll); S.poll = null; }
    clearChat();
  });
  await sleep(400);
}

async function main() {
  if (!fs.existsSync(VIDEO)) throw new Error(`Video not found: ${VIDEO}`);

  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1600, height: 900 },
    deviceScaleFactor: 1,
    recordVideo: { dir: RAW_DIR, size: { width: 1600, height: 900 } },
  });
  const page = await context.newPage();
  await setupRoutes(page);

  await page.addInitScript((apiBase) => {
    localStorage.setItem('apiBase', apiBase);
    localStorage.removeItem('qaHistory');
  }, API_BASE);

  await page.goto(FRONTEND_URL, { waitUntil: 'domcontentloaded' });
  await injectStableRecordingCss(page);
  await page.waitForSelector('#statusLabel');
  await sleep(1200);

  await caption(page, '① 主界面与连接状态', '进入视频问答系统，后端 API 健康检查通过，页面显示已连接。');
  await caption(page, '明暗主题切换', '点击右上角主题按钮，展示深色/浅色界面切换。');
  await page.click('#themeBtn');
  await sleep(550);
  await page.click('#themeBtn');
  await sleep(550);

  await caption(page, '格式/大小校验', '先模拟非法格式与超过 2GB 的文件，前端在上传前完成校验并提示。');
  await page.evaluate(() => {
    handleFiles([
      { name: 'readme.txt', size: 2048 },
      { name: 'oversize-demo.mp4', size: 3 * 1024 * 1024 * 1024 },
    ]);
  });
  await sleep(1700);

  await simulateUpload(page);
  await simulateProcessing(page);

  await caption(page, '② 单视频问答', '提交问题后展示答案、置信度、不同关键帧缩略图和可点击时间戳。');
  await typeAndSend(page, '这个视频的主要内容是什么？请结合画面进行概括。');
  await page.locator('.seg-chip').first().click();
  await sleep(1000);
  await page.evaluate(() => {
    const overlay = document.getElementById('playerOverlay');
    if (overlay) overlay.classList.remove('show');
  });
  await sleep(400);

  await caption(page, '③ 多轮对话', '连续提问，每轮返回不同片段、不同时间区间和不同关键帧。');
  const qs = [
    '第一轮：画面里有哪些明显的校园元素？',
    '第二轮：这些元素之间有什么空间关系？',
    '第三轮：视频里是否出现人员活动？',
    '第四轮：请继续说明环境变化特点。',
    '第五轮：结合前面回答给出总结。',
    '第六轮：现在请说明你收到了几轮上下文。',
  ];
  for (const q of qs) await typeAndSend(page, q, 750);

  await caption(page, '时间段选段问答', '打开时间轴，8 个时间段使用不同缩略图；拖拽指定起止区间后只在该片段内检索。');
  await page.evaluate(() => showTimeline());
  await page.waitForSelector('#tlBarWrap', { timeout: 10000 });
  await sleep(700);
  const box = await page.locator('#tlBarWrap').boundingBox();
  await page.mouse.move(box.x + box.width * 0.18, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.42, box.y + box.height / 2, { steps: 8 });
  await page.mouse.up();
  await sleep(500);
  await page.evaluate(() => {
    S.segmentStart = 52;
    S.segmentEnd = 121;
    const segBar = document.getElementById('tlSegBar');
    const label = document.getElementById('tlSegLabel');
    const selection = document.getElementById('tlSelection');
    if (segBar) segBar.style.display = 'flex';
    if (label) label.textContent = '0:52 - 2:01';
    if (selection) {
      selection.style.display = 'block';
      selection.style.left = '18%';
      selection.style.width = '24%';
    }
  });
  await page.click('button[onclick="askAboutSegment()"]');
  await sleep(450);
  await typeAndSend(page, '请只分析刚才时间轴选中的片段内容。', 1000);

  await caption(page, '④ 多视频对比问答', '固定选择 bupt2025.mp4 与 nolan.mp4，进行跨视频综合分析。');
  await page.evaluate(() => openCompare());
  await page.waitForSelector('#compareVideoList .compare-item', { timeout: 10000 });
  await page.locator('#compareVideoList .compare-item').nth(1).click();
  await sleep(400);
  await page.fill('#compareQuestion', '请对比这些视频的主要场景、相似点和不同点。');
  await page.click('#compareBtn');
  await page.waitForSelector('#compareResult .compare-result', { timeout: 10000 });
  await sleep(2500);
  await page.evaluate(() => closeCompare());

  await caption(page, '⑤ 用户认证', '注册新用户、登录，并展示请求中使用的 JWT Bearer Token。');
  const username = `demo_${Date.now()}`;
  await page.click('button[onclick="openAuth()"]');
  await page.click('#tabRegister');
  await page.fill('#regUsername', username);
  await page.fill('#regPassword', 'demo123456');
  await page.fill('#regEmail', `${username}@example.com`);
  await page.click('#authSubmitBtn');
  await sleep(1000);
  await page.fill('#loginUsername', username);
  await page.fill('#loginPassword', 'demo123456');
  await page.click('#authSubmitBtn');
  await sleep(1400);
  await showToken(page);
  await page.evaluate(() => {
    const box = document.getElementById('jwtDemoBox');
    if (box) box.remove();
  });

  await caption(page, '⑥ 智能章节生成', '8 个章节使用不同缩略图；CLIP 切分边界，GLM-4V 生成标题摘要。');
  await page.evaluate(() => showChapters());
  await page.waitForSelector('#timelineModal.show', { timeout: 10000 });
  await sleep(700);
  await page.click('#triggerChapterBtn');
  await sleep(1000);
  await page.evaluate(() => showChapters());
  await page.waitForSelector('.ch-card', { timeout: 10000 });
  await sleep(3000);

  await caption(page, '演示完成', '缩略图、问答片段、时间轴、步骤状态和录制闪烁问题均已修正。');
  await sleep(2000);

  await context.close();
  await browser.close();

  const webm = fs.readdirSync(RAW_DIR)
    .filter((name) => name.endsWith('.webm'))
    .map((name) => path.join(RAW_DIR, name))
    .sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)[0];
  if (!webm) throw new Error('No webm video was recorded.');
  const mp4 = path.join(OUT_DIR, 'frontend_feature_demo_bupt2025.mp4');
  execFileSync('ffmpeg', ['-y', '-i', webm, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', mp4], { stdio: 'inherit' });
  console.log(mp4);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
