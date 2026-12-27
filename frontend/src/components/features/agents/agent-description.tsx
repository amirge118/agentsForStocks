import { English } from "@/components/ui/bidi"
import { he } from "@/lib/i18n/he"
import { cn } from "@/lib/utils"

/** What an agent looks at: the Hebrew line, else the backend's own English. */
export function AgentDescription({ agent, english, className }: { agent: string; english?: string; className?: string }) {
  const text = he.names.agentDescription(agent) ?? (english ? <English>{english}</English> : null)
  return text ? <p className={cn(className)}>{text}</p> : null
}
