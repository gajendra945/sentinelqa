export type User = { id: string; organization_id: string; email: string; full_name: string; role: string }
export type Dashboard = { total_conversations: number; evaluated_conversations: number; pending_reviews: number; average_quality_score: number; potential_policy_violations: number; human_reviewed_evaluations: number; ai_accuracy: number; total_tokens: number; estimated_ai_cost: number; average_latency_ms: number }
export type Conversation = { id: string; external_id: string; subject: string; channel: string; status: string; started_at: string }

