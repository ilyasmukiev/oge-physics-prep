export type Difficulty = 'easy' | 'medium' | 'hard';
export type PartTwoType = 'calc' | 'qualitative' | 'experimental' | null;

export interface VideoSubtopic {
  title: string;
  approx_time: string;
  kes_codes_guess: string[];
}

export interface Task {
  id: string;
  topicId: string;
  topicNum: string;
  num: number;
  level: Difficulty;
  subtopic: string;
  /** KEC codes parsed from header (e.g. ["1.10", "1.16"]). */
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
  /** OGE-2026 primary exam number (1..22). */
  examNumber: number;
  /** Candidate numbers — useful for "any of 2..15" short-answer tasks. */
  examNumberCandidates: number[];
  examPart: 1 | 2;
  /** Sub-classification of Part 2 tasks. */
  partTwoType: PartTwoType;
  /** Indices into the parent topic's videoSubtopics that intersect this task's KEC codes. */
  videoSubtopicIndexes: number[];
}

export interface TopicMeta {
  id: string;
  num: string;
  title: string;
  section: string;
  youtube: string;
  /** Bullet list from README (legacy). */
  subtopics: string[];
  /** Structured subtopics from _analysis/video_NN.json. */
  videoSubtopics: VideoSubtopic[];
  formulas: string[];
  concepts: string[];
  counts: { easy: number; medium: number; hard: number; total: number };
}

export interface Corpus {
  topics: TopicMeta[];
  tasks: Task[];
  builtAt: string;
}

export type ProgressStatus = 'solved' | 'failed';
export interface ProgressRecord {
  status: ProgressStatus;
  ts: number;
}
export type ProgressMap = Record<string, ProgressRecord>;
