/**
 * Build content pipeline.
 * Reads ../topics/NN_xxx/{README.md, tasks.md, _analysis/video_NN.json},
 * parses tasks, copies images, writes src/data/content.json.
 *
 * v2 additions:
 *   • Video subtopics (with kes_codes_guess) loaded from _analysis/video_NN.json
 *   • Per-task `videoSubtopicIndexes` — indices into topic.videoSubtopics
 *   • Per-task `examNumber` (OGE-2026 task number, 1..22) and `examPart` (1|2)
 *   • Per-task `partTwoType` for Part 2 ('calc' | 'qualitative' | 'experimental' | null)
 */
import * as fs from 'node:fs';
import * as path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const TOPICS_DIR = path.resolve(ROOT, '..', 'topics');
const ANALYSIS_DIR = path.join(TOPICS_DIR, '_analysis');
const PUBLIC_IMG_DIR = path.join(ROOT, 'public', 'topic-images');
const OUT_FILE = path.join(ROOT, 'src', 'data', 'content.json');

type Difficulty = 'easy' | 'medium' | 'hard';
type PartTwoType = 'calc' | 'qualitative' | 'experimental' | null;

interface VideoSubtopic {
  title: string;
  approx_time: string;
  kes_codes_guess: string[];
}

interface Task {
  id: string;
  topicId: string;
  topicNum: string;
  num: number;
  level: Difficulty;
  subtopic: string;
  /** Array of KEC codes extracted from the `подтема:` header (e.g. "1.10, 1.16"). */
  kesCodes: string[];
  text: string;
  image: string | null;
  options: string[];
  solution: {
    approach: string;
    steps: string;
    answer: string;
    hint: string;
  } | null;
  /** OGE-2026 task number, 1..22. For Part 1 multiple candidates are possible; pick the most representative. */
  examNumber: number;
  /** When multiple OGE numbers fit (e.g. 2..16 for short answers), expose the candidate list. */
  examNumberCandidates: number[];
  /** 1 = first part, 2 = second part (extended answer). */
  examPart: 1 | 2;
  /** For Part 2 only: kind of the extended-answer task. */
  partTwoType: PartTwoType;
  /** Indices into topic.videoSubtopics that overlap with this task's KEC codes. */
  videoSubtopicIndexes: number[];
}

interface TopicMeta {
  id: string;
  num: string;
  title: string;
  section: string;
  youtube: string;
  /** Bullet list extracted from README.md (kept for compatibility). */
  subtopics: string[];
  /** Rich subtopics from _analysis/video_NN.json. */
  videoSubtopics: VideoSubtopic[];
  formulas: string[];
  concepts: string[];
  counts: { easy: number; medium: number; hard: number; total: number };
}

interface Corpus {
  topics: TopicMeta[];
  tasks: Task[];
  builtAt: string;
}

// ─────────────────────────────────────────────────────────────────────────────
// Helpers
// ─────────────────────────────────────────────────────────────────────────────

function levelFromRu(s: string): Difficulty {
  const t = s.toLowerCase();
  if (t.startsWith('лёг') || t.startsWith('лег')) return 'easy';
  if (t.startsWith('сред')) return 'medium';
  return 'hard';
}

/**
 * Parse `подтема: 1.10, 1.16, 2.8` → ['1.10', '1.16', '2.8'].
 * Also accepts a single code or codes separated by spaces / `;`.
 */
function parseKesCodes(s: string): string[] {
  return s
    .split(/[,;\s]+/)
    .map(x => x.trim())
    .filter(x => /^\d+(\.\d+)?$/.test(x));
}

/**
 * Heuristic detection of OGE-2026 exam-number for Part 1 tasks based on text content.
 *
 * Rules (from research/oge_part2_formatting.md and FIPI demo structure):
 *   №1   — Установление соответствия
 *   №2-16 — Краткий ответ / выбор одного (general short)
 *   №16  — множественный выбор (выбрать ДВА правильных)
 *   №17  — Экспериментальная (Part 2)
 *   №18  — текст с пропусками — выбор слов из списка (базовый)
 *   №19  — текст с пропусками (повышенный)
 *   №20  — Качественная (Part 2)
 *   №21-22 — Расчётные (Part 2)
 */
function detectPart1Number(text: string): { number: number; candidates: number[] } {
  const t = text.toLowerCase();

  // №1 — установление соответствия (а), б)…)
  if (/установите\s+соответствие/.test(t) || /к каждой позиции первого столбца/.test(t)) {
    return { number: 1, candidates: [1] };
  }

  // №18-19 — текст с пропусками (СПИСОК СЛОВ)
  if (
    /вставьте на места пропусков/.test(t) ||
    /список слов/.test(t) ||
    /\(а\)_+|\(б\)_+|на места пропусков/.test(t)
  ) {
    return { number: 18, candidates: [18, 19] };
  }

  // №16 — выбор нескольких (выберите два / два правильных)
  if (
    /выберите\s+(два|три)/.test(t) ||
    /два\s+(правильных|верных)/.test(t) ||
    /укажите\s+(два|три)/.test(t)
  ) {
    return { number: 16, candidates: [16] };
  }

  // Default: short-answer / single-choice, distributed across №2..15
  return { number: 0, candidates: [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15] };
}

/**
 * Parse Part-2 `**Тип задания:** ... (№NN)` marker.
 */
function detectPart2(body: string): {
  partTwoType: PartTwoType;
  examNumber: number;
  examNumberCandidates: number[];
} {
  const m = body.match(/\*\*Тип задания:?\*\*\s*([^\n]+)/i);
  if (!m) return { partTwoType: null, examNumber: 0, examNumberCandidates: [] };

  const raw = m[1].toLowerCase();

  // Capture explicit number(s): "(№17)", "(№21)", "(№21–22)"
  const numMatch = raw.match(/№\s*(\d+)(?:\s*[—\-–]\s*(\d+))?/);
  const candidates: number[] = [];
  let primary = 0;
  if (numMatch) {
    primary = parseInt(numMatch[1], 10);
    if (numMatch[2]) {
      const end = parseInt(numMatch[2], 10);
      for (let i = primary; i <= end; i++) candidates.push(i);
    } else {
      candidates.push(primary);
    }
  }

  let partTwoType: PartTwoType = null;
  if (/экспериментал/.test(raw)) partTwoType = 'experimental';
  else if (/качественн/.test(raw)) partTwoType = 'qualitative';
  else if (/расчётн|расчетн|комбинированн/.test(raw)) partTwoType = 'calc';

  // Fallback: derive number from type when missing
  if (!primary) {
    if (partTwoType === 'experimental') {
      primary = 17;
      candidates.push(17);
    } else if (partTwoType === 'qualitative') {
      primary = 20;
      candidates.push(20);
    } else if (partTwoType === 'calc') {
      primary = 21;
      candidates.push(21, 22);
    }
  }

  return { partTwoType, examNumber: primary, examNumberCandidates: candidates };
}

/**
 * Compute which video-subtopics overlap with the task's KEC codes.
 * If task has no codes, return [].
 */
function indexesForCodes(codes: string[], subtopics: VideoSubtopic[]): number[] {
  if (!codes.length || !subtopics.length) return [];
  const out: number[] = [];
  for (let i = 0; i < subtopics.length; i++) {
    const sub = subtopics[i];
    if (!sub.kes_codes_guess?.length) continue;
    const intersects = codes.some(c => sub.kes_codes_guess.includes(c));
    if (intersects) out.push(i);
  }
  return out;
}

function parseReadme(md: string): {
  title: string;
  section: string;
  youtube: string;
  subtopics: string[];
  formulas: string[];
  concepts: string[];
} {
  const lines = md.split('\n');
  const titleLine = lines.find(l => l.startsWith('# ')) ?? '# (no title)';
  const title = titleLine.replace(/^#\s*\d*\s*[—-]?\s*/, '').trim();

  const sectionMatch = md.match(/\*\*Раздел КЭС:\*\*\s*(.+)/);
  const youtubeMatch = md.match(/\*\*Видео:\*\*\s*(\S+)/);

  const subtopics: string[] = [];
  const subRegex = /^- \*\*(.+?)\*\*/gm;
  let m: RegExpExecArray | null;
  while ((m = subRegex.exec(md))) {
    const name = m[1].trim();
    if (name && !subtopics.includes(name)) subtopics.push(name);
  }

  const formulas: string[] = [];
  const formulasSection = md.split(/##\s*Ключевые формулы/)[1]?.split(/^##\s/m)[0] ?? '';
  formulasSection.split('\n').forEach(l => {
    const t = l.match(/^- `(.+?)`/);
    if (t) formulas.push(t[1]);
  });

  const concepts: string[] = [];
  const conceptsSection = md.split(/##\s*Ключевые понятия/)[1]?.split(/^##\s/m)[0] ?? '';
  conceptsSection.split('\n').forEach(l => {
    const t = l.match(/^- (.+)/);
    if (t) concepts.push(t[1].trim());
  });

  return {
    title,
    section: sectionMatch?.[1].trim() ?? '',
    youtube: youtubeMatch?.[1].trim() ?? '',
    subtopics,
    formulas,
    concepts,
  };
}

function loadVideoSubtopics(num: string): VideoSubtopic[] {
  const file = path.join(ANALYSIS_DIR, `video_${num}.json`);
  if (!fs.existsSync(file)) return [];
  try {
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    if (!Array.isArray(data.subtopics)) return [];
    return data.subtopics
      .filter((s: VideoSubtopic) => s && s.title)
      .map((s: VideoSubtopic) => ({
        title: String(s.title).trim(),
        approx_time: String(s.approx_time ?? '').trim(),
        kes_codes_guess: Array.isArray(s.kes_codes_guess)
          ? s.kes_codes_guess.map(String)
          : [],
      }));
  } catch (e) {
    console.warn(`Failed to parse video_${num}.json:`, e);
    return [];
  }
}

/**
 * Parse one tasks.md file.
 */
function parseTasks(
  md: string,
  topicId: string,
  topicNum: string,
  videoSubtopics: VideoSubtopic[],
): Task[] {
  const tasks: Task[] = [];
  const sections = md.split(/^### Задача\s+/m).slice(1);

  for (const section of sections) {
    const headerEnd = section.indexOf('\n');
    if (headerEnd < 0) continue;
    const headerLine = section.slice(0, headerEnd);
    const body = section.slice(headerEnd + 1);

    const headerMatch = headerLine.match(/^(\d+)\s*\((.+?)\)/);
    if (!headerMatch) continue;

    const num = parseInt(headerMatch[1], 10);
    const meta = headerMatch[2];

    let level: Difficulty = 'medium';
    let subtopic = '';
    let kesCodes: string[] = [];
    const levelMatch = meta.match(/уровень:\s*([^|]+)/);
    if (levelMatch) level = levelFromRu(levelMatch[1].trim());
    const subMatch = meta.match(/подтема:\s*([^|)]+)/);
    if (subMatch) {
      subtopic = subMatch[1].trim();
      kesCodes = parseKesCodes(subtopic);
    }

    // Detect Part 2 from header `(2-я часть)` AND from explicit `**Тип задания:**`
    const part2InHeader = /2-я часть/.test(meta);
    const part2Meta = detectPart2(body);
    const examPart: 1 | 2 = part2InHeader || part2Meta.partTwoType ? 2 : 1;

    // Split body at <details>
    const detailsIdx = body.indexOf('<details>');
    const horizontalIdx = body.indexOf('\n---');
    const condEnd =
      detailsIdx >= 0
        ? detailsIdx
        : horizontalIdx >= 0
          ? horizontalIdx
          : body.length;
    const conditionRaw = body.slice(0, condEnd).trim();

    // Extract first image from condition
    let image: string | null = null;
    const imgMatch = conditionRaw.match(/!\[[^\]]*\]\(images\/([^)]+)\)/);
    if (imgMatch) image = `/topic-images/${topicNum}/${imgMatch[1]}`;

    let text = conditionRaw
      .replace(/!\[[^\]]*\]\([^)]+\)/g, '')
      .replace(/\[IMG\]/g, '')
      .replace(/\[FORMULA\]/g, '')
      .replace(/\n{3,}/g, '\n\n')
      .trim();

    const options: string[] = [];
    const optMatches = [...text.matchAll(/(?:^|\s)(\d)\)\s+([^\n]+?)(?=(?:\s\d\)|\n|$))/g)];
    if (optMatches.length >= 2 && optMatches.length <= 6) {
      for (const m of optMatches) options.push(`${m[1]}) ${m[2].trim()}`);
      const firstOptIdx = text.search(/(?:^|\s)1\)\s+/);
      if (firstOptIdx > 20) text = text.slice(0, firstOptIdx).trim();
    }

    // Solution
    let solution: Task['solution'] = null;
    if (detailsIdx >= 0) {
      const closeIdx = body.indexOf('</details>', detailsIdx);
      const detailsBody = body.slice(detailsIdx, closeIdx >= 0 ? closeIdx : undefined);
      const inner = detailsBody
        .replace(/<details>[^\n]*\n?/, '')
        .replace(/<summary>.*?<\/summary>/s, '')
        .trim();

      const field = (key: string): string => {
        const re = new RegExp(`\\*\\*${key}:\\*\\*\\s*([\\s\\S]*?)(?=\\n\\*\\*[А-Яа-яA-Z]|$)`, 'i');
        const m = inner.match(re);
        return m ? m[1].trim() : '';
      };

      solution = {
        approach: field('Подход'),
        steps: field('Решение'),
        answer: field('Ответ'),
        hint: field('Подсказка по теме'),
      };
    }

    // Compute exam number
    let examNumber: number;
    let examNumberCandidates: number[];
    let partTwoType: PartTwoType = null;
    if (examPart === 2) {
      partTwoType = part2Meta.partTwoType;
      examNumber = part2Meta.examNumber || 21;
      examNumberCandidates = part2Meta.examNumberCandidates.length
        ? part2Meta.examNumberCandidates
        : [examNumber];
    } else {
      const p1 = detectPart1Number(conditionRaw);
      examNumber = p1.number || p1.candidates[0] || 2;
      examNumberCandidates = p1.candidates;
    }

    const videoSubtopicIndexes = indexesForCodes(kesCodes, videoSubtopics);

    tasks.push({
      id: `${topicNum}-${num}`,
      topicId,
      topicNum,
      num,
      level,
      subtopic,
      kesCodes,
      text,
      image,
      options,
      solution,
      examNumber,
      examNumberCandidates,
      examPart,
      partTwoType,
      videoSubtopicIndexes,
    });
  }

  return tasks;
}

function copyImages(srcDir: string, destDir: string): number {
  if (!fs.existsSync(srcDir)) return 0;
  fs.mkdirSync(destDir, { recursive: true });
  const files = fs.readdirSync(srcDir);
  let count = 0;
  for (const f of files) {
    const src = path.join(srcDir, f);
    const dest = path.join(destDir, f);
    if (fs.statSync(src).isFile()) {
      fs.copyFileSync(src, dest);
      count++;
    }
  }
  return count;
}

function main() {
  console.log(`Reading topics from: ${TOPICS_DIR}`);
  if (!fs.existsSync(TOPICS_DIR)) {
    throw new Error(`Topics dir not found: ${TOPICS_DIR}`);
  }

  fs.mkdirSync(PUBLIC_IMG_DIR, { recursive: true });
  fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });

  const topics: TopicMeta[] = [];
  const tasks: Task[] = [];

  const dirs = fs
    .readdirSync(TOPICS_DIR)
    .filter(d => /^\d{2}_/.test(d))
    .sort();

  for (const dir of dirs) {
    const num = dir.slice(0, 2);
    const readmePath = path.join(TOPICS_DIR, dir, 'README.md');
    const tasksPath = path.join(TOPICS_DIR, dir, 'tasks.md');
    const imagesPath = path.join(TOPICS_DIR, dir, 'images');

    if (!fs.existsSync(readmePath) || !fs.existsSync(tasksPath)) {
      console.warn(`Skipping ${dir}: missing README or tasks`);
      continue;
    }

    const readme = parseReadme(fs.readFileSync(readmePath, 'utf8'));
    const videoSubtopics = loadVideoSubtopics(num);
    const tasksMd = fs.readFileSync(tasksPath, 'utf8');
    const topicTasks = parseTasks(tasksMd, dir, num, videoSubtopics);

    const imgCount = copyImages(imagesPath, path.join(PUBLIC_IMG_DIR, num));

    const counts = topicTasks.reduce(
      (acc, t) => {
        acc[t.level]++;
        acc.total++;
        return acc;
      },
      { easy: 0, medium: 0, hard: 0, total: 0 },
    );

    topics.push({
      id: dir,
      num,
      title: readme.title,
      section: readme.section,
      youtube: readme.youtube,
      subtopics: readme.subtopics,
      videoSubtopics,
      formulas: readme.formulas,
      concepts: readme.concepts,
      counts,
    });

    tasks.push(...topicTasks);
    const part2Count = topicTasks.filter(t => t.examPart === 2).length;
    console.log(
      `  ${dir}: ${topicTasks.length} tasks (${part2Count} part-2), ${videoSubtopics.length} video-subtopics, ${imgCount} images`,
    );
  }

  const corpus: Corpus = { topics, tasks, builtAt: new Date().toISOString() };
  fs.writeFileSync(OUT_FILE, JSON.stringify(corpus));
  console.log(`\nWrote ${OUT_FILE}`);
  console.log(`Total: ${topics.length} topics, ${tasks.length} tasks`);

  // Diagnostics: exam-number distribution
  const byNumber = new Map<number, number>();
  for (const t of tasks) {
    byNumber.set(t.examNumber, (byNumber.get(t.examNumber) ?? 0) + 1);
  }
  const sorted = [...byNumber.entries()].sort((a, b) => a[0] - b[0]);
  console.log(
    `Exam-number distribution: ${sorted.map(([n, c]) => `№${n}:${c}`).join(', ')}`,
  );
}

main();
