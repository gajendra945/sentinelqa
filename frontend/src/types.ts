export type User = { id: string; organization_id: string; email: string; full_name: string; role: string }
export type Dashboard = { total_conversations: number; evaluated_conversations: number; pending_reviews: number; average_quality_score: number; potential_policy_violations: number; human_reviewed_evaluations: number; ai_accuracy: number; total_tokens: number; estimated_ai_cost: number; average_latency_ms: number }
export type Conversation = { id: string; external_id: string; subject: string; channel: string; status: string; started_at: string }
export type Evaluation = { id:string; conversation_id:string; status:string; model_id:string; overall_score:number|null; potential_violation:boolean; latency_ms:number|null; estimated_cost:number; result?:{criteria?:Array<{criterion:string;score:number;evidence_status:string;explanation:string}>} }
export type KnowledgeDocument = { id:string; title:string; document_type:string; created_at:string }
export type Dataset = { id:string; name:string; description:string; case_count:number }
export type Regression = { id:string; model_id:string; promotion_allowed:boolean; metrics:{accuracy:number;precision:number;recall:number;f1:number;mean_score_deviation:number;average_latency_ms:number;estimated_cost:number;cases:number}; created_at:string }
export type Prompt = { id:string; name:string; version:number; status:string; content:string }

