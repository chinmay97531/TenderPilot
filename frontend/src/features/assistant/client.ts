import { z } from 'zod';
import { accountRequest } from '@/features/account/client';

const findings = z.array(z.object({ text: z.string(), source: z.string() }));
export const answerSchema = z.object({
  answer: z.string(),
  status: z.enum([
    'answered',
    'partially_answered',
    'insufficient_evidence',
    'conflicting_evidence',
    'documents_not_ready',
  ]),
  findings,
  requirements: findings,
  financial: findings,
  deadlines: findings,
  opportunities: z
    .array(
      z.object({
        id: z.uuid(),
        title: z.string(),
        reference_number: z.string(),
        closes_at: z.string().nullable(),
      }),
    )
    .optional(),
  citations: z.array(
    z.object({
      id: z.string(),
      document_id: z.uuid(),
      version_id: z.uuid(),
      tender_id: z.uuid().optional(),
      tender_title: z.string().nullish(),
      tender_reference: z.string().nullish(),
      version_number: z.number().int().nullish(),
      section: z.string().nullish(),
      passage: z.string().optional(),
      outdated: z.boolean().optional(),
      document_name: z.string(),
      document_type: z.string(),
      page_start: z.number().int().positive(),
      page_end: z.number().int().positive(),
    }),
  ),
  missing: z.array(z.string()),
  conflicts: z.array(z.string()),
  next_actions: z.array(z.string()),
  follow_up: z.array(z.string()),
  assessment_status: z.string().nullable().optional(),
  preparation_status: z.string().nullable().optional(),
  preparation_sources: z
    .array(z.object({ url: z.string(), title: z.string(), page: z.number() }))
    .optional(),
  assessment_sources: z
    .array(z.object({ url: z.string(), title: z.string(), page: z.number() }))
    .optional(),
});
export const conversationSchema = z.object({ id: z.uuid(), title: z.string() });
export const messageSchema = z.object({
  id: z.uuid(),
  question: z.string(),
  status: z.string(),
  answer: answerSchema.nullable(),
});
export const statusSchema = z.object({
  enabled: z.boolean(),
  mode: z.string(),
  documents_ready: z.boolean(),
});
export type Conversation = z.output<typeof conversationSchema>;
export type Message = z.output<typeof messageSchema>;
export type Answer = z.output<typeof answerSchema>;

export class AssistantError extends Error {
  constructor(
    readonly status: number,
    readonly reason?: string,
  ) {
    super(
      reason === 'disabled'
        ? 'The tender assistant is disabled in this environment.'
        : reason === 'provider_not_configured'
          ? 'The tender assistant is enabled, but its AI provider setup is incomplete.'
          : reason === 'provider_rate_limited'
            ? 'The AI provider quota has been reached. Try again after it resets.'
            : status === 429
              ? 'The request limit was reached. Try again later.'
              : status === 409
                ? 'This conversation is busy or has reached its limit.'
                : status === 503
                  ? 'The AI provider is currently unavailable.'
                  : 'The assistant could not complete the request.',
    );
  }
}

export async function assistantRequest(base: string, path: string, init?: RequestInit) {
  const request = { ...init, cache: 'no-store' as const };
  let response = await fetch(base + path, request);
  if (response.status === 401) {
    await accountRequest('auth/me').catch(() => {
      throw new AssistantError(401);
    });
    response = await fetch(base + path, request);
  }
  if (!response.ok)
    throw new AssistantError(
      response.status,
      response.headers.get('X-TenderPilot-Assistant-State') ?? undefined,
    );
  return response;
}

export function jsonRequest(method: string, payload?: object): RequestInit {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: payload ? JSON.stringify(payload) : undefined,
  };
}

export async function streamAnswer(response: Response, onProgress: () => void): Promise<Answer> {
  if (!response.body || !response.headers.get('Content-Type')?.startsWith('text/event-stream')) {
    throw new AssistantError(502);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      if (buffer.length > 150_000) throw new AssistantError(502);
      let end = buffer.indexOf('\n\n');
      while (end >= 0) {
        const frame = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        if (frame.startsWith('event: progress\n')) onProgress();
        if (frame.startsWith('event: answer\ndata: ')) {
          return answerSchema.parse(JSON.parse(frame.slice('event: answer\ndata: '.length)).answer);
        }
        const failureEvent = 'event: failure\ndata: ';
        if (frame.startsWith(failureEvent)) {
          const failure = z
            .object({ code: z.string() })
            .safeParse(JSON.parse(frame.slice(failureEvent.length)));
          if (failure.success && failure.data.code === 'provider_rate_limited')
            throw new AssistantError(429, 'provider_rate_limited');
          throw new AssistantError(502);
        }
        end = buffer.indexOf('\n\n');
      }
    }
    throw new AssistantError(502);
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
