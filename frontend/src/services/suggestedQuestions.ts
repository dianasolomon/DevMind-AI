import { CodeEntity } from '@/types';

/**
 * Builds chat suggestions from a project's real classes and methods, so every
 * suggestion names code that exists and the search can find it.
 */
export function buildProjectQuestions(entities: CodeEntity[], max = 4): string[] {
  const code = entities.filter((e) => !e.is_test);
  const methodsOf = (cls: string) =>
    code.filter((e) => e.kind === 'method' && e.class_name === cls && e.name !== cls && !e.name.startsWith('__'));

  // Classes with the most methods are usually the central ones.
  const classes = code
    .filter((e) => e.kind === 'class')
    .sort((a, b) => methodsOf(b.name).length - methodsOf(a.name).length);

  const questions: string[] = [];
  // Phrasings checked against the search: naming the kind ("the X class", "m in X")
  // matches far more reliably than a bare name.
  for (const cls of classes.slice(0, 2)) questions.push(`What does the ${cls.name} class do?`);

  const methods = classes.flatMap((c) => methodsOf(c.name));
  const functions = code.filter((e) => e.kind === 'function' && e.name !== 'main');
  const explain = methods[0] ?? functions[0];
  if (explain) {
    questions.push(explain.class_name ? `How does ${explain.name} in ${explain.class_name} work?` : `How does the ${explain.name} function work?`);
  }

  const changed = methods.find((m) => m !== explain) ?? functions.find((f) => f !== explain);
  if (changed) questions.push(`What could be affected if I change ${changed.name}?`);

  return [...new Set(questions)].slice(0, max);
}
