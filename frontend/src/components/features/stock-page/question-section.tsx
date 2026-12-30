import { UnfitFigures } from "@/components/features/stocks/agent-panels/variants"
import { Ltr, Original } from "@/components/ui/bidi"
import type { ReactNode } from "react"

import { formatConfidence } from "@/lib/format"
import { he } from "@/lib/i18n/he"
import { BaseAgentResultSchema, type AgentInfo, type AgentResult, type Question } from "@/types/api"

import { AgentDisclosure, byWeight, FUND_AGENTS, META, QUESTION_AGENTS, weightOf, WeightText } from "./agent-disclosure"
import { asIs, type Drawn } from "./arrange"
import { QuestionFigures } from "./question-figures"
import { ToneSentence } from "./tone-sentence"

interface Props {
  question: Question
  results: Map<string, AgentResult>
  /** false while the stored results load, or when they failed: nothing is claimed about them */
  resultsKnown: boolean
  agents: AgentInfo[] | undefined
  /** outcome_review's newest lesson; only "what would change our mind" shows it */
  lesson?: string | null
  fund?: boolean
  /** What the saved layout leaves of the question (arrange.ts); absent: all of it */
  drawn?: Drawn
  /** The added cards, drawn under the question */
  cards?: ReactNode
  /** The arranging list; present while arranging is on */
  list?: ReactNode
}

export function QuestionSection({
  question,
  results,
  resultsKnown,
  agents,
  lesson,
  fund = false,
  drawn = asIs(question),
  cards,
  list,
}: Props) {
  const { id } = question
  const { sentences } = drawn
  const heading = `question-${id}`
  // Nothing to say and no lesson: no empty section. Judged before the layout, which keeps titles
  if (id === "change_mind" && question.sentences.length === 0 && !lesson && !cards && !list) return null
  // A fund runs only some of the agents. A company agent's row on one is an old one: leave it out
  const names = rowNames(id, results, resultsKnown, fund).filter(drawn.view)

  return (
    <section
      aria-labelledby={heading}
      className="grid min-w-0 gap-4 border-t border-rule py-6 lg:grid-cols-[minmax(0,1fr)_300px] lg:gap-x-12 lg:gap-y-1"
    >
      <div className="min-w-0 space-y-3">
        {/* Focusable while arranging: where focus goes when a question's last line goes */}
        <h2 id={heading} tabIndex={list ? -1 : undefined} className="text-xl">
          {he.stockPage.questions[id]}
        </h2>
        {list}
        {sentences.length > 0 && (
          <ul className="space-y-2">
            {sentences.map((sentence) => (
              <ToneSentence key={sentence.id} sentence={sentence} />
            ))}
          </ul>
        )}
        {id === "company" && resultsKnown && drawn.description && <Description row={results.get("broad_analysis")} />}
        {id === "price" && <UnfitFigures result={results.get("valuation")?.result} />}
        {id === "risk" && resultsKnown && <Bearish results={results} agents={agents} />}
        {id === "change_mind" && lesson && drawn.lesson && (
          <div className="space-y-2">
            <h3 className="text-sm">{he.stockPage.lesson}</h3>
            <Original by="model">
              {lesson}
            </Original>
          </div>
        )}
      </div>
      <QuestionFigures question={question} onlyKnown={fund} has={drawn.has} />
      <AgentDisclosure names={names} results={results} agents={agents} />
      {cards}
    </section>
  )
}

/** The agents with a row under a question, before the layout. */
export function rowNames(id: Question["id"], results: Map<string, AgentResult>, resultsKnown: boolean, fund: boolean) {
  // A fund runs only some of the agents. A company agent's row on one is an old one: leave it out
  return QUESTION_AGENTS[id].filter((name) => (fund ? FUND_AGENTS.has(name) && results.has(name) : resultsKnown))
}

/** The provider's own words about the company: untrusted, so a text node, marked as English. */
function Description({ row }: { row: AgentResult | undefined }) {
  const evidence = row?.result.evidence
  // A result stored before evidence was collected: the next run will ask for the description
  const collected = typeof evidence === "object" && evidence !== null
  const text = collected && "description" in evidence ? evidence.description : null
  return typeof text === "string" && text.trim() ? (
    <Original by="provider">
      {text}
    </Original>
  ) : (
    <p className="text-sm text-muted">{collected ? he.stockPage.noDescription : he.stockPage.description}</p>
  )
}

/** Every agent with a bearish signal, the heaviest first. */
function Bearish({ results, agents }: { results: Map<string, AgentResult>; agents: AgentInfo[] | undefined }) {
  const bearish = [...results.values()]
    .flatMap((row) => {
      const parsed = BaseAgentResultSchema.safeParse(row.result)
      // The recommendation is the call itself, not one more warning
      return parsed.success && parsed.data.signal === "bearish" && row.agent_type !== "recommendation"
        ? [{ name: row.agent_type, confidence: parsed.data.confidence }]
        : []
    })
    .sort((a, b) => byWeight(agents)(a.name, b.name))
  if (bearish.length === 0) return <p className="text-sm text-ink-2">{he.stockPage.noBearish}</p>
  return (
    <div className="space-y-1">
      <h3 id="bearish-agents" className="text-sm">
        {he.stockPage.bearish}
      </h3>
      <ul aria-labelledby="bearish-agents">
        {bearish.map(({ name, confidence }) => (
          <li key={name} className={META}>
            <strong className="text-sm font-medium text-ink">
              {he.names.agent(name)}
            </strong>
            <span>
              {he.stockPage.confidence} <Ltr className="font-mono">{formatConfidence(confidence)}</Ltr>
            </span>
            <WeightText name={name} weight={weightOf(agents, name)} />
          </li>
        ))}
      </ul>
    </div>
  )
}
