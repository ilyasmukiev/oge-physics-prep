import data from '../data/content.json';
import type { Corpus, Task, TopicMeta } from '../types';

const corpus = data as Corpus;

export const topics: TopicMeta[] = corpus.topics;
export const tasks: Task[] = corpus.tasks;
export const builtAt: string = corpus.builtAt;

const topicById = new Map(topics.map(t => [t.id, t]));
const topicByNum = new Map(topics.map(t => [t.num, t]));
const tasksByTopic = new Map<string, Task[]>();
for (const t of tasks) {
  const arr = tasksByTopic.get(t.topicId) ?? [];
  arr.push(t);
  tasksByTopic.set(t.topicId, arr);
}

export function getTopic(id: string): TopicMeta | undefined {
  return topicById.get(id) ?? topicByNum.get(id);
}

export function getTasksForTopic(topicId: string): Task[] {
  return tasksByTopic.get(topicId) ?? [];
}

export function getTaskById(id: string): Task | undefined {
  return tasks.find(t => t.id === id);
}
