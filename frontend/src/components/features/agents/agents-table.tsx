"use client"

import { LoadError, Loading } from "@/components/features/common/query-states"
import { AgentDescription } from "@/components/features/agents/agent-description"
import { Badge } from "@/components/ui/badge"
import { English } from "@/components/ui/bidi"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import type { AgentInfo } from "@/types/api"
import { useAgents } from "@/lib/hooks/queries"
import { he } from "@/lib/i18n/he"

function describeRefresh({ max_age_days, on_new_report }: AgentInfo["refresh"]): string {
  if (max_age_days <= 0) return he.agents.everyDay
  return `${he.agents.every(max_age_days)}${on_new_report ? he.agents.orReport : ""}`
}

/** Every agent in execution order, with its weight and how it calls the model. */
export function AgentsTable() {
  const { data, isPending, isError, error } = useAgents()

  if (isPending) {
    return <Loading label={he.agents.loading} />
  }
  if (isError) {
    return <LoadError what={he.agents.what} error={error} />
  }
  return (
    <Table aria-label={he.agents.title}>
      <TableHeader>
        <TableRow>
          <TableHead>{he.common.agent}</TableHead>
          <TableHead className="hidden md:table-cell">{he.agents.analyses}</TableHead>
          <TableHead className="text-end">{he.common.weight}</TableHead>
          <TableHead>{he.agents.runs}</TableHead>
          <TableHead>{he.common.model}</TableHead>
          <TableHead>{he.agents.skills}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {data.map((agent) => (
          <TableRow key={agent.name}>
            <TableCell>
              {he.names.agent(agent.name)}
              {/* The id is what AGENT_PROFILES and the logs use */}
              <English className="block text-end font-mono text-xs text-muted">{agent.name}</English>
            </TableCell>
            <TableCell className="hidden text-muted md:table-cell">
              <AgentDescription agent={agent.name} english={agent.description} />
            </TableCell>
            <TableCell className="text-end tabular-nums">
              {agent.recommendation_weight || he.agents.info}
            </TableCell>
            <TableCell className="text-xs">{describeRefresh(agent.refresh)}</TableCell>
            <TableCell>
              {agent.profile.use_llm ? (
                <English className="font-mono text-xs">
                  {agent.profile.provider}
                  {agent.profile.model ? ` · ${agent.profile.model}` : ""}
                </English>
              ) : (
                <Badge variant="outline">{he.agents.ruleBased}</Badge>
              )}
            </TableCell>
            <TableCell className="space-x-1">
              {agent.profile.skills.length === 0 ? (
                <span className="text-muted">{he.common.none}</span>
              ) : (
                agent.profile.skills.map((skill) => (
                  <Badge key={skill} variant="outline">
                    <English>{skill.replaceAll("_", " ")}</English>
                  </Badge>
                ))
              )}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
